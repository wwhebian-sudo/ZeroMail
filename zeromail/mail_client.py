"""IMAP/SMTP engine with incremental sync, NetEase ID, GB18030 & smart text cleanup."""

from __future__ import annotations

import email
import html as html_mod
import imaplib
import os
import re
import smtplib
import ssl
from email.header import decode_header
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from typing import Dict, List, Tuple

from .config import MailConfig
from .store import MailItem

_TAG_RE = re.compile(r"<[^>]+>")
_STYLE_SCRIPT_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_BR_RE = re.compile(r"<(br|p|div|li|tr|h[1-6])[^>]*>", re.IGNORECASE)
_MULTI_NL_RE = re.compile(r"\n{3,}")
_IMG_PLACEHOLDER_RE = re.compile(r"\[(?:image|cid):[^\]]*\]", re.IGNORECASE)
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u00ad]")
_LONG_URL_RE = re.compile(r"<?https?://[^\s>]{36,}>?", re.IGNORECASE)

# Register IMAP ID command (required by 163/126/yeah.net to avoid "Unsafe Login")
if "ID" not in imaplib.Commands:
    imaplib.Commands["ID"] = ("AUTH",)


def _safe_decode_bytes(data: bytes, charset: str | None) -> str:
    candidates = []
    if charset:
        enc = charset.strip().lower()
        if enc in ("gb2312", "gbk", "x-gbk"):
            candidates.append("gb18030")
        else:
            candidates.append(enc)
    candidates.extend(["utf-8", "gb18030", "latin-1"])
    for enc in candidates:
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("utf-8", errors="replace")


def clean_display_text(text: str, lang: str = "zh") -> str:
    """Clean marketing boilerplate, zero-width chars and collapse very long URLs."""
    if not text:
        return ""
    s = _ZERO_WIDTH_RE.sub("", text)
    s = _IMG_PLACEHOLDER_RE.sub("", s)
    link_tag = "[link]" if lang == "en" else "[链接]"
    s = _LONG_URL_RE.sub(link_tag, s)
    lines = [ln.rstrip() for ln in s.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    out = "\n".join(lines)
    out = _MULTI_NL_RE.sub("\n\n", out)
    return out.strip()


def _open_imap(cfg: MailConfig, timeout: int = 15) -> imaplib.IMAP4_SSL:
    ctx = ssl.create_default_context()
    imap = imaplib.IMAP4_SSL(cfg.imap_host, int(cfg.imap_port), ssl_context=ctx, timeout=timeout)
    imap.login(cfg.email.strip(), "".join(cfg.password.split()))
    if any(d in cfg.imap_host.lower() for d in ("163.com", "126.com", "yeah.net")):
        try:
            imap._simple_command(
                "ID",
                '("name" "ZeroMail" "version" "2.0.0" "vendor" "CardputerZero" "contact" "zeromail@local")',
            )
        except Exception:
            pass
    return imap


def _decode_str(value: str) -> str:
    if not value:
        return ""
    parts: List[str] = []
    for chunk, charset in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(_safe_decode_bytes(chunk, charset))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def _html_to_text(raw: str) -> str:
    text = _STYLE_SCRIPT_RE.sub("", raw)
    text = _BR_RE.sub("\n", text)
    text = _TAG_RE.sub("", text)
    text = html_mod.unescape(text)
    lines = [ln.strip() for ln in text.splitlines()]
    text = "\n".join(lines)
    text = _MULTI_NL_RE.sub("\n\n", text)
    return text.strip()


def _extract_body(msg: email.message.Message) -> str:
    plain_parts: List[str] = []
    html_parts: List[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "").lower()
            if "attachment" in disp:
                continue
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            charset = part.get_content_charset() or "utf-8"
            decoded = _safe_decode_bytes(payload, charset)
            if ctype == "text/plain":
                plain_parts.append(decoded)
            elif ctype == "text/html":
                html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            decoded = _safe_decode_bytes(payload, charset)
            if msg.get_content_type() == "text/html":
                html_parts.append(decoded)
            else:
                plain_parts.append(decoded)

    if plain_parts:
        return "\n".join(p.strip() for p in plain_parts if p.strip()).strip()
    if html_parts:
        return _html_to_text("\n".join(html_parts))
    return "(Empty body)"


def _fmt_size(n: int) -> str:
    if n < 1024:
        return f"{n}B"
    if n < 1024 * 1024:
        return f"{max(1, n // 1024)}KB"
    return f"{n / (1024 * 1024):.1f}MB"


def _extract_attachments(msg: email.message.Message) -> List[str]:
    atts: List[str] = []
    if not msg.is_multipart():
        return atts
    for part in msg.walk():
        disp = str(part.get("Content-Disposition") or "").lower()
        fname = part.get_filename()
        if fname or "attachment" in disp:
            name = _decode_str(fname) if fname else "attachment"
            payload = part.get_payload(decode=True) or b""
            atts.append(f"{name} ({_fmt_size(len(payload))})")
    return atts


def _fmt_date(raw: str) -> str:
    if not raw:
        return ""
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.strftime("%m-%d %H:%M")
    except Exception:
        return raw[:11]


def fetch_inbox(cfg: MailConfig, existing: Dict[str, MailItem] | None = None) -> Tuple[List[MailItem], int]:
    """Incremental IMAP sync. Returns (messages, new_count)."""
    if not cfg.is_configured():
        raise ValueError("Account not configured")
    existing = existing or {}
    acct = cfg.account_key()
    items: List[MailItem] = []
    new_count = 0

    imap = _open_imap(cfg, timeout=15)
    try:
        status, _ = imap.select("INBOX", readonly=True)
        if status != "OK":
            raise RuntimeError("Cannot open INBOX")
        status, data = imap.uid("search", None, "ALL")
        if status != "OK" or not data or not data[0]:
            return [], 0
        uids = data[0].split()
        recent = list(reversed(uids[-max(1, int(cfg.fetch_limit)):]))

        # Fast batch FLAGS check for incremental reuse
        uid_flags: Dict[str, bool] = {}
        try:
            seq_set = b",".join(recent)
            st_f, flag_data = imap.uid("fetch", seq_set, "(FLAGS)")
            if st_f == "OK" and flag_data:
                for row in flag_data:
                    raw_line = row.decode("utf-8", errors="ignore") if isinstance(row, bytes) else (row[0].decode("utf-8", errors="ignore") if isinstance(row, tuple) else "")
                    m_uid = re.search(r"UID\s+(\d+)", raw_line)
                    if m_uid:
                        uid_flags[m_uid.group(1)] = "\\Seen" not in raw_line
        except Exception:
            pass

        for uid_b in recent:
            uid_s = uid_b.decode("ascii", errors="ignore")
            if uid_s in existing:
                cached = existing[uid_s]
                if uid_s in uid_flags:
                    cached.unread = uid_flags[uid_s]
                cached.account = acct
                items.append(cached)
                continue

            st, msg_data = imap.uid("fetch", uid_b, "(FLAGS BODY.PEEK[])")
            if st != "OK" or not msg_data:
                continue
            raw_bytes = b""
            flags_str = ""
            for part in msg_data:
                if isinstance(part, tuple):
                    flags_str = part[0].decode("utf-8", errors="ignore")
                    raw_bytes = part[1]
                    break
            if not raw_bytes:
                continue
            msg = email.message_from_bytes(raw_bytes)
            from_raw = _decode_str(msg.get("From", ""))
            name, addr = parseaddr(from_raw)
            sender = _decode_str(name) or addr or from_raw
            subject = _decode_str(msg.get("Subject", "")) or "(No Subject)"
            date_str = _fmt_date(msg.get("Date", ""))
            body = _extract_body(msg)
            atts = _extract_attachments(msg)
            snippet = " ".join(body.split())[:80]
            unread = "\\Seen" not in flags_str
            items.append(
                MailItem(
                    uid=uid_s,
                    sender=sender,
                    sender_addr=addr,
                    subject=subject,
                    date_str=date_str,
                    snippet=snippet,
                    body=body,
                    unread=unread,
                    is_demo=False,
                    attachments=atts,
                    account=acct,
                )
            )
            new_count += 1
    finally:
        try:
            imap.logout()
        except Exception:
            pass
    return items, new_count


def send_email(cfg: MailConfig, to_addr: str, subject: str, body: str) -> None:
    if not cfg.is_configured():
        raise ValueError("Account not configured")
    msg = EmailMessage()
    msg["From"] = f"{cfg.sender_name} <{cfg.email}>" if cfg.sender_name else cfg.email
    msg["To"] = to_addr.strip()
    msg["Subject"] = subject.strip() or "(No Subject)"
    msg.set_content(body)

    ctx = ssl.create_default_context()
    if cfg.smtp_ssl:
        with smtplib.SMTP_SSL(cfg.smtp_host, int(cfg.smtp_port), context=ctx, timeout=15) as s:
            s.login(cfg.email, cfg.password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(cfg.smtp_host, int(cfg.smtp_port), timeout=15) as s:
            s.starttls(context=ctx)
            s.login(cfg.email, cfg.password)
            s.send_message(msg)


def test_connection(cfg: MailConfig) -> Tuple[bool, str]:
    if not cfg.is_configured():
        return False, "请先填写邮箱地址、授权码以及服务器地址。"
    parts: List[str] = []
    ok = True
    try:
        imap = _open_imap(cfg, timeout=10)
        try:
            st, data = imap.select("INBOX", readonly=True)
            if st == "OK" and data and data[0]:
                cnt = data[0].decode("ascii", errors="ignore")
                parts.append(f"IMAP OK ({cnt} msgs)")
            else:
                ok = False
                parts.append("IMAP login OK but INBOX failed")
        finally:
            try:
                imap.logout()
            except Exception:
                pass
    except Exception as e:
        ok = False
        es = str(e)
        if "AUTHENTICATIONFAILED" in es or "Login fail" in es:
            if "qq.com" in cfg.imap_host.lower():
                parts.append("IMAP 登录被拒：请确认 QQ 邮箱网页端已开启「IMAP/SMTP服务」，并使用 16 位授权码（非 QQ 密码）")
            else:
                parts.append(f"IMAP 认证失败（请检查授权码及是否开启 IMAP 服务）：{es}")
        else:
            parts.append(f"IMAP fail: {es}")

    try:
        ctx = ssl.create_default_context()
        if cfg.smtp_ssl:
            with smtplib.SMTP_SSL(cfg.smtp_host, int(cfg.smtp_port), context=ctx, timeout=10) as s:
                s.login(cfg.email, cfg.password)
        else:
            with smtplib.SMTP(cfg.smtp_host, int(cfg.smtp_port), timeout=10) as s:
                s.starttls(context=ctx)
                s.login(cfg.email, cfg.password)
        parts.append("SMTP OK")
    except Exception as e:
        ok = False
        es = str(e)
        if "Connection unexpectedly closed" in es and "qq.com" in cfg.smtp_host.lower():
            parts.append("SMTP 被断开：通常是 QQ 授权码错误或未开启 SMTP 服务（与 IMAP 同一问题）")
        else:
            parts.append(f"SMTP fail: {es}")

    return ok, " | ".join(parts)


def set_remote_seen(cfg: MailConfig, uid: str, seen: bool) -> Tuple[bool, str]:
    if not cfg.is_configured():
        return False, "未配置"
    try:
        imap = _open_imap(cfg, timeout=10)
        try:
            imap.select("INBOX", readonly=False)
            op = "+FLAGS" if seen else "-FLAGS"
            imap.uid("store", uid, op, "(\\Seen)")
            return True, ""
        finally:
            try:
                imap.logout()
            except Exception:
                pass
    except Exception as e:
        return False, str(e)


def delete_remote_message(cfg: MailConfig, uid: str) -> Tuple[bool, str]:
    """Safely delete ONLY the specified UID (prefer UID EXPUNGE / RFC 4315)."""
    if not cfg.is_configured():
        return False, "未配置"
    try:
        imap = _open_imap(cfg, timeout=10)
        try:
            imap.select("INBOX", readonly=False)
            imap.uid("store", uid, "+FLAGS", "(\\Deleted)")
            try:
                # RFC 4315 UIDPLUS: expunge only this single UID without touching other flagged mails
                typ, _ = imap.uid("EXPUNGE", uid)
                if typ == "OK":
                    return True, ""
            except Exception:
                pass
            # Fallback: leave \\Deleted flag only (safer than global expunge)
            return True, ""
        finally:
            try:
                imap.logout()
            except Exception:
                pass
    except Exception as e:
        return False, str(e)


def download_attachments(cfg: MailConfig, uid: str, out_dir: str = "") -> Tuple[int, str]:
    if not cfg.is_configured():
        return 0, "未配置邮箱"
    if not out_dir:
        out_dir = os.path.expanduser("~/Downloads")
    os.makedirs(out_dir, exist_ok=True)
    saved = 0
    try:
        imap = _open_imap(cfg, timeout=15)
        try:
            imap.select("INBOX", readonly=True)
            st, msg_data = imap.uid("fetch", uid, "(BODY.PEEK[])")
            if st != "OK" or not msg_data:
                return 0, "拉取失败"
            raw_bytes = b""
            for part in msg_data:
                if isinstance(part, tuple):
                    raw_bytes = part[1]
                    break
            if not raw_bytes:
                return 0, "邮件为空"
            msg = email.message_from_bytes(raw_bytes)
            for part in msg.walk():
                disp = str(part.get("Content-Disposition") or "").lower()
                fname = part.get_filename()
                if not fname and "attachment" not in disp:
                    continue
                safe_name = os.path.basename(_decode_str(fname) or f"attach_{saved + 1}.bin")
                payload = part.get_payload(decode=True)
                if payload is None:
                    continue
                dst = os.path.join(out_dir, safe_name)
                with open(dst, "wb") as f:
                    f.write(payload)
                saved += 1
            return saved, out_dir
        finally:
            try:
                imap.logout()
            except Exception:
                pass
    except Exception as e:
        return 0, str(e)
