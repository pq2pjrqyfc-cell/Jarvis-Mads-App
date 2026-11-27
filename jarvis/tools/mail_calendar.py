"""E-mail og kalender (Q16 punkt 6 og 7).

Aktiveres kun, når du selv har sat oplysningerne i config/secrets.env:

  E-mail (fx Gmail med en "app-adgangskode"):
    EMAIL_ADDRESS=din@gmail.com
    EMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx
    (valgfrit) EMAIL_IMAP_HOST=imap.gmail.com   EMAIL_SMTP_HOST=smtp.gmail.com

  Kalender (læseadgang via din kalenders hemmelige iCal-adresse):
    CALENDAR_ICS_URL=https://calendar.google.com/calendar/ical/.../basic.ics

Læsning er grøn. At sende en e-mail er gul og kræver altid din godkendelse,
medmindre du har givet stående tilladelse. Indhold fra e-mails behandles som data, aldrig som ordrer.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import email
import email.header
import email.utils
import imaplib
import re
import smtplib
from email.message import EmailMessage

import httpx

from ..config import Config
from .registry import Tool, ToolRegistry


# ---------------- e-mail ----------------
def _dec(v: str | None) -> str:
    if not v:
        return ""
    return "".join(p.decode(c or "utf-8", "replace") if isinstance(p, bytes) else p
                   for p, c in email.header.decode_header(v))


def _body(msg: email.message.Message) -> str:
    parts = msg.walk() if msg.is_multipart() else [msg]
    html_fallback = ""
    for p in parts:
        if p.get_content_maintype() == "multipart" or p.get("Content-Disposition", "").startswith("attachment"):
            continue
        payload = p.get_payload(decode=True) or b""
        text = payload.decode(p.get_content_charset() or "utf-8", "replace")
        if p.get_content_type() == "text/plain":
            return text
        if p.get_content_type() == "text/html" and not html_fallback:
            html_fallback = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))
    return html_fallback


def email_enabled() -> bool:
    return bool(Config.secret("EMAIL_ADDRESS") and Config.secret("EMAIL_APP_PASSWORD"))


class Mail:
    def __init__(self) -> None:
        self.addr = Config.secret("EMAIL_ADDRESS") or ""
        self.pw = (Config.secret("EMAIL_APP_PASSWORD") or "").replace(" ", "")
        domain = self.addr.split("@")[-1].lower()
        guess = {"gmail.com": "gmail.com", "googlemail.com": "gmail.com", "outlook.com": "office365.com",
                 "hotmail.com": "office365.com", "live.com": "office365.com", "icloud.com": "mail.me.com"}.get(domain, domain)
        self.imap_host = Config.secret("EMAIL_IMAP_HOST") or (f"imap.{guess}" if guess != "office365.com" else "outlook.office365.com")
        self.smtp_host = Config.secret("EMAIL_SMTP_HOST") or (f"smtp.{guess}" if guess != "office365.com" else "smtp.office365.com")

    def _inbox(self, n: int, unread: bool, query: str) -> list[dict]:
        with imaplib.IMAP4_SSL(self.imap_host) as m:
            m.login(self.addr, self.pw)
            m.select("INBOX", readonly=True)  # readonly: Jarvis markerer intet som læst
            crit = ["UNSEEN"] if unread else ["ALL"]
            if query:
                crit = crit + ["TEXT", '"' + query.replace('"', "") + '"']
            _, data = m.search(None, *crit)
            ids = data[0].split()[-n:]
            out = []
            for i in reversed(ids):
                _, raw = m.fetch(i, "(RFC822)")
                msg = email.message_from_bytes(raw[0][1])
                out.append({"from": _dec(msg.get("From")), "subject": _dec(msg.get("Subject")),
                            "date": msg.get("Date", ""), "preview": _body(msg).strip()[:600]})
            return out

    async def inbox(self, n: int = 10, unread: bool = False, query: str = "") -> list[dict]:
        return await asyncio.to_thread(self._inbox, max(1, min(30, n)), unread, query)

    def _send(self, to: str, subject: str, body: str) -> dict:
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", to or ""):
            raise ValueError("Ugyldig modtageradresse")
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.addr, to, subject or "(intet emne)"
        msg["Date"] = email.utils.formatdate(localtime=True)
        msg.set_content(body or "")
        with smtplib.SMTP_SSL(self.smtp_host, 465) as s:
            s.login(self.addr, self.pw)
            s.send_message(msg)
        return {"ok": True, "to": to, "subject": subject}

    async def send(self, to: str, subject: str, body: str) -> dict:
        return await asyncio.to_thread(self._send, to, subject, body)


# ---------------- kalender (iCal) ----------------
def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _ics_time(prop: str, value: str) -> tuple[dt.datetime, bool]:
    if "VALUE=DATE" in prop or re.fullmatch(r"\d{8}", value):
        return dt.datetime.strptime(value[:8], "%Y%m%d"), True
    if value.endswith("Z"):
        t = dt.datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
        return t.astimezone().replace(tzinfo=None), False
    return dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S"), False  # TZID behandles som lokal tid


_WD = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _expand(start: dt.datetime, rrule: str, frm: dt.datetime, to: dt.datetime, exdates: set) -> list[dt.datetime]:
    r = dict(p.split("=", 1) for p in rrule.split(";") if "=" in p)
    freq, interval = r.get("FREQ"), int(r.get("INTERVAL", 1))
    count = int(r["COUNT"]) if "COUNT" in r else None
    until = _ics_time("", r["UNTIL"])[0] if "UNTIL" in r else None
    days = [_WD[d[-2:]] for d in r.get("BYDAY", "").split(",") if d[-2:] in _WD] if freq == "WEEKLY" else []
    out, n, cur = [], 0, start
    for _ in range(3000):
        cands = [cur]
        if days:
            week0 = cur - dt.timedelta(days=cur.weekday())
            cands = sorted(week0 + dt.timedelta(days=d) for d in days)
            cands = [c for c in cands if c >= start]
        for c in cands:
            if (until and c > until) or (count is not None and n >= count) or c > to:
                return out
            n += 1
            if c >= frm and c not in exdates:
                out.append(c)
        if freq == "DAILY":
            cur += dt.timedelta(days=interval)
        elif freq == "WEEKLY":
            cur += dt.timedelta(weeks=interval)
        elif freq == "MONTHLY":
            y, mo = divmod(cur.month - 1 + interval, 12)
            try:
                cur = cur.replace(year=cur.year + y, month=mo + 1)
            except ValueError:
                cur = cur.replace(year=cur.year + y, month=mo + 1, day=28)
        elif freq == "YEARLY":
            cur = cur.replace(year=cur.year + interval)
        else:
            return out
    return out


def parse_ics(text: str, frm: dt.datetime, to: dt.datetime) -> list[dict]:
    events, cur = [], None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            cur = {"ex": set()}
        elif line == "END:VEVENT" and cur is not None:
            if "start" in cur:
                dur = (cur["end"] - cur["start"]) if "end" in cur else dt.timedelta(hours=1)
                starts = _expand(cur["start"], cur["rrule"], frm, to, cur["ex"]) if "rrule" in cur \
                    else ([cur["start"]] if frm <= cur["start"] + dur and cur["start"] <= to else [])
                for s in starts:
                    events.append({"title": cur.get("summary", "(uden titel)"), "start": s, "end": s + dur,
                                   "all_day": cur.get("all_day", False), "location": cur.get("location", "")})
            cur = None
        elif cur is not None and ":" in line:
            prop, val = line.split(":", 1)
            name = prop.split(";")[0]
            if name == "SUMMARY":
                cur["summary"] = val.replace("\\,", ",").replace("\\n", " ")
            elif name == "LOCATION":
                cur["location"] = val.replace("\\,", ",")
            elif name == "DTSTART":
                cur["start"], cur["all_day"] = _ics_time(prop, val)
            elif name == "DTEND":
                cur["end"] = _ics_time(prop, val)[0]
            elif name == "RRULE":
                cur["rrule"] = val
            elif name == "EXDATE":
                for v in val.split(","):
                    cur["ex"].add(_ics_time(prop, v)[0])
    events.sort(key=lambda e: e["start"])
    return [{**e, "start": e["start"].strftime("%a %d-%m %H:%M" if not e["all_day"] else "%a %d-%m (hele dagen)"),
             "end": e["end"].strftime("%H:%M")} for e in events]


def calendar_enabled() -> bool:
    return bool(Config.secret("CALENDAR_ICS_URL"))


async def calendar_events(days: int = 7, transport=None) -> list[dict]:
    url = Config.secret("CALENDAR_ICS_URL") or ""
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, transport=transport) as c:
        r = await c.get(url)
        r.raise_for_status()
    now = dt.datetime.now()
    frm = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return parse_ics(r.text, frm, frm + dt.timedelta(days=max(1, min(60, days))))[:60]


def register(reg: ToolRegistry) -> None:
    if email_enabled():
        mail = Mail()

        async def inbox(a):
            return await mail.inbox(int(a.get("count") or 10), bool(a.get("unread_only")), a.get("search") or "")

        async def send(a):
            return await mail.send(a.get("to", ""), a.get("subject", ""), a.get("body", ""))

        reg.register(Tool("email_inbox", "Læs de nyeste e-mails i din indbakke (kan søge og vise kun ulæste)",
                          "email_read", inbox, integration="email",
                          params={"count": "int?", "unread_only": "bool?", "search": "str?"}))
        reg.register(Tool("email_send", "Send en e-mail fra din konto (kræver godkendelse)", "send_email", send,
                          integration="email",
                          params={"to": "str", "subject": "str", "body": "str"}))
    if calendar_enabled():
        async def cal(a):
            return await calendar_events(int(a.get("days") or 7))

        reg.register(Tool("calendar_events", "Vis kalenderaftaler for de næste dage", "calendar_read", cal,
                          integration="calendar", params={"days": "int?"}))
