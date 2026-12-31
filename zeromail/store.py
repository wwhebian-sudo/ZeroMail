"""SQLite local cache with strict per-account isolation (account, uid) composite key."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from dataclasses import dataclass, field
from typing import Dict, List

from .config import CONFIG_DIR, DB_PATH

_OTP_PATTERNS = [
    re.compile(r"(?:验证码|校验码|动态码|安全码|code|OTP|passcode)\s*(?:is|为|是|[:：])?\s*[^0-9A-Za-z]{0,6}(\d{4,8})\b", re.IGNORECASE),
    re.compile(r"\b(\d{4,8})\b[^0-9A-Za-z]{0,8}(?:是您的|为您的|is your)", re.IGNORECASE),
]


def extract_otp(subject: str, body: str) -> str:
    text = f"{subject}\n{body}"
    for pat in _OTP_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group(1)
    return ""


@dataclass
class MailItem:
    uid: str
    sender: str
    sender_addr: str
    subject: str
    date_str: str
    snippet: str
    body: str
    unread: bool = True
    is_demo: bool = False
    attachments: List[str] = field(default_factory=list)
    account: str = ""


class MailStore:
    def __init__(self, db_path: str = DB_PATH) -> None:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        # Check whether existing table uses the old single-column PRIMARY KEY (uid)
        info = self.conn.execute("PRAGMA table_info(messages)").fetchall()
        need_migrate = False
        if info:
            pk_cols = [r[1] for r in info if r[5] > 0]
            if pk_cols != ["account", "uid"] and pk_cols != ["uid", "account"]:
                need_migrate = True

        if not info or need_migrate:
            if need_migrate:
                # Recreate cleanly so two mailboxes with overlapping UIDs never overwrite each other
                self.conn.execute("DROP TABLE IF EXISTS messages")
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    account TEXT NOT NULL,
                    uid TEXT NOT NULL,
                    sender TEXT,
                    sender_addr TEXT,
                    subject TEXT,
                    date_str TEXT,
                    snippet TEXT,
                    body TEXT,
                    unread INTEGER DEFAULT 1,
                    sort_order INTEGER DEFAULT 0,
                    attachments TEXT DEFAULT '[]',
                    PRIMARY KEY (account, uid)
                )
                """
            )
        self.conn.commit()

    def list_messages(self, is_demo: bool = False, account: str = "") -> List[MailItem]:
        acct = (account or "").strip().lower()
        if not acct:
            return []
        cur = self.conn.execute(
            """
            SELECT uid, sender, sender_addr, subject, date_str, snippet, body, unread, attachments, account
            FROM messages
            WHERE account = ?
            ORDER BY sort_order ASC, CAST(uid AS INTEGER) DESC, uid DESC
            """,
            (acct,),
        )
        out: List[MailItem] = []
        for r in cur.fetchall():
            try:
                atts = json.loads(r[8]) if r[8] else []
                if not isinstance(atts, list):
                    atts = []
            except Exception:
                atts = []
            out.append(
                MailItem(
                    uid=r[0],
                    sender=r[1] or "",
                    sender_addr=r[2] or "",
                    subject=r[3] or "(No Subject)",
                    date_str=r[4] or "",
                    snippet=r[5] or "",
                    body=r[6] or "",
                    unread=bool(r[7]),
                    is_demo=False,
                    attachments=atts,
                    account=r[9] or acct,
                )
            )
        return out

    def map_by_uid(self, account: str) -> Dict[str, MailItem]:
        return {m.uid: m for m in self.list_messages(account=account)}

    def ensure_demo_seed(self) -> None:
        # Demo mode removed in v2.1.0
        return

    def replace_messages(self, items: List[MailItem], is_demo: bool = False, account: str = "") -> None:
        acct = (account or "").strip().lower()
        if not acct:
            return
        self.conn.execute("DELETE FROM messages WHERE account = ?", (acct,))
        for idx, m in enumerate(items):
            self.conn.execute(
                """
                INSERT OR REPLACE INTO messages
                (account, uid, sender, sender_addr, subject, date_str, snippet, body, unread, sort_order, attachments)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    acct,
                    m.uid,
                    m.sender,
                    m.sender_addr,
                    m.subject,
                    m.date_str,
                    m.snippet,
                    m.body,
                    1 if m.unread else 0,
                    idx,
                    json.dumps(m.attachments, ensure_ascii=False),
                ),
            )
        self.conn.commit()

    def set_unread(self, uid: str, unread: bool, account: str = "") -> None:
        acct = (account or "").strip().lower()
        if acct:
            self.conn.execute(
                "UPDATE messages SET unread = ? WHERE account = ? AND uid = ?",
                (1 if unread else 0, acct, uid),
            )
        else:
            self.conn.execute("UPDATE messages SET unread = ? WHERE uid = ?", (1 if unread else 0, uid))
        self.conn.commit()

    def delete_message(self, uid: str, account: str = "") -> None:
        acct = (account or "").strip().lower()
        if acct:
            self.conn.execute("DELETE FROM messages WHERE account = ? AND uid = ?", (acct, uid))
        else:
            self.conn.execute("DELETE FROM messages WHERE uid = ?", (uid,))
        self.conn.commit()

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass
