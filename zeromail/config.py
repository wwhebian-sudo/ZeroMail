"""Multi-account encrypted configuration & provider presets for ZeroMail."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from .secrets_box import decrypt_secret, encrypt_secret

CONFIG_DIR = os.path.expanduser("~/.config/zeromail")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
DB_PATH = os.path.join(CONFIG_DIR, "cache.db")

PRESETS: Dict[str, Dict[str, Any]] = {
    "qq": {
        "label": "QQ 邮箱",
        "imap_host": "imap.qq.com",
        "imap_port": 993,
        "smtp_host": "smtp.qq.com",
        "smtp_port": 465,
        "smtp_ssl": True,
    },
    "163": {
        "label": "163 邮箱",
        "imap_host": "imap.163.com",
        "imap_port": 993,
        "smtp_host": "smtp.163.com",
        "smtp_port": 465,
        "smtp_ssl": True,
    },
    "126": {
        "label": "126 邮箱",
        "imap_host": "imap.126.com",
        "imap_port": 993,
        "smtp_host": "smtp.126.com",
        "smtp_port": 465,
        "smtp_ssl": True,
    },
    "sina": {
        "label": "新浪邮箱 (sina.com/cn)",
        "imap_host": "imap.sina.com",
        "imap_port": 993,
        "smtp_host": "smtp.sina.com",
        "smtp_port": 465,
        "smtp_ssl": True,
    },
    "sina_vip": {
        "label": "新浪 VIP 邮箱",
        "imap_host": "imap.vip.sina.com",
        "imap_port": 993,
        "smtp_host": "smtp.vip.sina.com",
        "smtp_port": 465,
        "smtp_ssl": True,
    },
    "gmail": {
        "label": "Gmail",
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 465,
        "smtp_ssl": True,
    },
    "outlook": {
        "label": "Outlook",
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
        "smtp_ssl": False,
    },
    "icloud": {
        "label": "iCloud",
        "imap_host": "imap.mail.me.com",
        "imap_port": 993,
        "smtp_host": "smtp.mail.me.com",
        "smtp_port": 587,
        "smtp_ssl": False,
    },
    "custom": {
        "label": "自定义 / Custom",
        "imap_host": "",
        "imap_port": 993,
        "smtp_host": "",
        "smtp_port": 465,
        "smtp_ssl": True,
    },
}


@dataclass
class MailConfig:
    demo_mode: bool = False
    preset: str = "qq"
    email: str = ""
    password: str = ""  # Decrypted in memory; encrypted on disk via Fernet
    sender_name: str = "CardputerZero"
    imap_host: str = "imap.qq.com"
    imap_port: int = 993
    smtp_host: str = "smtp.qq.com"
    smtp_port: int = 465
    smtp_ssl: bool = True
    fetch_limit: int = 25
    web_port: int = 8765
    lang: str = "zh"  # "zh" | "en"
    auto_poll: bool = True
    poll_interval_sec: int = 300
    chime_enabled: bool = True
    # Optional OpenAI-compatible AI summary API
    ai_api_url: str = ""
    ai_api_key: str = ""
    ai_model: str = "gpt-4o-mini"
    # Multi-account storage
    accounts: List[Dict[str, Any]] = field(default_factory=list)
    active_account: int = 0

    def is_configured(self) -> bool:
        return bool(self.email and self.password and self.imap_host and self.smtp_host)

    def account_key(self) -> str:
        return self.email.strip().lower()

    def account_label(self) -> str:
        """Short readable label for the 320x170 header, e.g. 新浪 / QQ / 163."""
        em = self.email.strip().lower()
        if not em:
            return "邮零" if self.lang != "en" else "ZeroMail"
        domain = em.split("@", 1)[1] if "@" in em else em
        if "qq.com" in domain:
            return "QQ邮箱" if self.lang != "en" else "QQ"
        if "sina." in domain:
            return "新浪" if self.lang != "en" else "Sina"
        if "163.com" in domain:
            return "163邮箱" if self.lang != "en" else "163"
        if "126.com" in domain:
            return "126邮箱" if self.lang != "en" else "126"
        if "gmail.com" in domain:
            return "Gmail"
        if "outlook." in domain or "hotmail." in domain or "live." in domain:
            return "Outlook"
        if "icloud.com" in domain or "me.com" in domain:
            return "iCloud"
        return em.split("@", 1)[0][:8]

    def sync_active_to_accounts(self) -> None:
        if not self.email:
            return
        entry = {
            "preset": self.preset,
            "email": self.email.strip(),
            "password": self.password,
            "imap_host": self.imap_host,
            "imap_port": int(self.imap_port),
            "smtp_host": self.smtp_host,
            "smtp_port": int(self.smtp_port),
            "smtp_ssl": bool(self.smtp_ssl),
        }
        for i, acc in enumerate(self.accounts):
            if str(acc.get("email", "")).strip().lower() == entry["email"].lower():
                self.accounts[i] = entry
                self.active_account = i
                return
        self.accounts.append(entry)
        self.active_account = len(self.accounts) - 1

    def apply_account(self, idx: int) -> bool:
        if not self.accounts:
            return False
        idx = idx % len(self.accounts)
        acc = self.accounts[idx]
        self.active_account = idx
        self.preset = acc.get("preset", "custom")
        self.email = acc.get("email", "")
        self.password = acc.get("password", "")
        self.imap_host = acc.get("imap_host", "")
        self.imap_port = int(acc.get("imap_port", 993))
        self.smtp_host = acc.get("smtp_host", "")
        self.smtp_port = int(acc.get("smtp_port", 465))
        self.smtp_ssl = bool(acc.get("smtp_ssl", True))
        return True


def load_config() -> MailConfig:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(CONFIG_PATH):
        cfg = MailConfig()
        save_config(cfg)
        return cfg
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        valid = {k: v for k, v in raw.items() if k in MailConfig.__dataclass_fields__}
        cfg = MailConfig(**valid)
        # Transparently decrypt secrets in memory
        cfg.password = decrypt_secret(cfg.password)
        cfg.ai_api_key = decrypt_secret(cfg.ai_api_key)
        dec_accs = []
        for acc in cfg.accounts:
            if isinstance(acc, dict):
                a = dict(acc)
                a["password"] = decrypt_secret(str(a.get("password", "")))
                dec_accs.append(a)
        cfg.accounts = dec_accs
        # Always force demo_mode off in v2.1+
        cfg.demo_mode = False
        # Migrate legacy single-account config into accounts list
        if cfg.email and not cfg.accounts:
            cfg.sync_active_to_accounts()
            save_config(cfg)
        return cfg
    except Exception:
        return MailConfig()


def save_config(cfg: MailConfig) -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    cfg.sync_active_to_accounts()
    data = asdict(cfg)
    # Encrypt secrets before writing to disk
    data["password"] = encrypt_secret(cfg.password)
    data["ai_api_key"] = encrypt_secret(cfg.ai_api_key)
    enc_accs = []
    for acc in cfg.accounts:
        a = dict(acc)
        a["password"] = encrypt_secret(str(a.get("password", "")))
        enc_accs.append(a)
    data["accounts"] = enc_accs

    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)
    try:
        os.chmod(CONFIG_PATH, 0o600)
    except Exception:
        pass
