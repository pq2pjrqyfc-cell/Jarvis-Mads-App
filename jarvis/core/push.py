"""Web Push (Q12): notifikationer til en låst iPhone/PC, også når Jarvis-appen er lukket.

Bygget direkte på standarderne (RFC 8291 kryptering + RFC 8292 VAPID) med `cryptography`,
så der ikke skal installeres flere pakker. Kræver HTTPS (Tailscale-adressen) og på iPhone at
Jarvis er lagt på hjemmeskærmen (Del -> Føj til hjemmeskærm), iOS 16.4 eller nyere.
Beskederne er krypteret ende-til-ende: Apple/Google kan ikke læse indholdet.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import struct
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

log = logging.getLogger("jarvis.push")
SUB = os.environ.get("JARVIS_PUSH_CONTACT", "mailto:jarvis@example.com")


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _hkdf(salt: bytes, ikm: bytes, info: bytes, n: int) -> bytes:
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()[:n]


def _pub_bytes(k: ec.EllipticCurvePublicKey) -> bytes:
    return k.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def encrypt(payload: bytes, p256dh: str, auth: str, salt: bytes | None = None,
            server_key: ec.EllipticCurvePrivateKey | None = None) -> bytes:
    """RFC 8291 'aes128gcm' kryptering af én besked til én enhed."""
    ua_pub_b = unb64u(p256dh)
    ua_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub_b)
    as_key = server_key or ec.generate_private_key(ec.SECP256R1())
    as_pub_b = _pub_bytes(as_key.public_key())
    shared = as_key.exchange(ec.ECDH(), ua_pub)
    ikm = _hkdf(unb64u(auth), shared, b"WebPush: info\x00" + ua_pub_b + as_pub_b, 32)
    salt = salt or os.urandom(16)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    ct = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + struct.pack("!I", 4096) + bytes([len(as_pub_b)]) + as_pub_b + ct


class PushManager:
    def __init__(self, data_dir: Path) -> None:
        self.dir = Path(data_dir)
        self.key_file, self.subs_file = self.dir / "vapid_private.pem", self.dir / "push_subscriptions.json"
        self._lock = threading.Lock()
        if self.key_file.exists():
            self.key = serialization.load_pem_private_key(self.key_file.read_bytes(), None)
        else:
            self.key = ec.generate_private_key(ec.SECP256R1())
            self.key_file.write_bytes(self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                             serialization.NoEncryption()))

    @property
    def public_key(self) -> str:
        return b64u(_pub_bytes(self.key.public_key()))

    def subs(self) -> list[dict]:
        try:
            return json.loads(self.subs_file.read_text(encoding="utf-8")) if self.subs_file.exists() else []
        except (json.JSONDecodeError, OSError):
            return []

    def _save(self, subs: list[dict]) -> None:
        self.subs_file.write_text(json.dumps(subs[-20:]), encoding="utf-8")

    def subscribe(self, sub: dict, device: str = "") -> int:
        ep = sub.get("endpoint", "")
        host = urlparse(ep).hostname or ""
        if not ep.startswith("https://") or not (host.endswith(("push.apple.com", "googleapis.com", "mozilla.com",
                                                                  "mozaws.net", "windows.com", "notify.windows.com"))):
            raise ValueError("Ukendt push-tjeneste")
        keys = sub.get("keys") or {}
        if not keys.get("p256dh") or not keys.get("auth"):
            raise ValueError("Mangler nøgler")
        with self._lock:
            subs = [s for s in self.subs() if s["endpoint"] != ep]
            subs.append({"endpoint": ep, "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]},
                         "device": device[:60], "added": time.time()})
            self._save(subs)
            return len(subs)

    def vapid_header(self, endpoint: str) -> str:
        u = urlparse(endpoint)
        head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
        claims = b64u(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600,
                                  "sub": SUB}).encode())
        sig_der = self.key.sign(f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))
        r, s = decode_dss_signature(sig_der)
        sig = b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
        return f"vapid t={head}.{claims}.{sig}, k={self.public_key}"

    async def send(self, title: str, body: str, urgent: bool = False) -> dict:
        payload = json.dumps({"title": title, "body": body[:300]}).encode()
        ok, gone = 0, []
        async with httpx.AsyncClient(timeout=15) as c:
            for s in self.subs():
                try:
                    data = encrypt(payload, s["keys"]["p256dh"], s["keys"]["auth"])
                    r = await c.post(s["endpoint"], content=data, headers={
                        "Authorization": self.vapid_header(s["endpoint"]), "Content-Encoding": "aes128gcm",
                        "Content-Type": "application/octet-stream", "TTL": "86400",
                        "Urgency": "high" if urgent else "normal"})
                    if r.status_code in (404, 410):
                        gone.append(s["endpoint"])
                    elif r.status_code < 300:
                        ok += 1
                    else:
                        log.warning("push %s: %s", r.status_code, r.text[:200])
                except Exception as e:
                    log.warning("push fejlede: %s", e)
        if gone:
            with self._lock:
                self._save([s for s in self.subs() if s["endpoint"] not in gone])
        return {"sent": ok, "removed": len(gone)}
