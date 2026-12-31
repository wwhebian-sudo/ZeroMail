#!/usr/bin/env python3
"""ZeroMail (邮零) v2.0 - Full-featured lightweight email client for CardputerZero."""

from __future__ import annotations

import argparse
import os
import signal
import threading
import time
from typing import List, Optional

from zeromail.ai_summary import summarize_email
from zeromail.audio import play_new_mail_chime
from zeromail.config import MailConfig, load_config, save_config
from zeromail.fb import Framebuffer
from zeromail.i18n import quick_replies, tr
from zeromail.input_evdev import EvdevReader
from zeromail.mail_client import (
    delete_remote_message,
    download_attachments,
    fetch_inbox,
    send_email,
    set_remote_seen,
)
from zeromail.store import MailItem, MailStore
from zeromail.views import render_compose, render_inbox, render_read, render_settings
from zeromail.web_setup import WebSetupServer


class ZeroMailApp:
    def __init__(self, use_fb: bool = True) -> None:
        self.cfg: MailConfig = load_config()
        self.store = MailStore()
        self.store.ensure_demo_seed()
        self.fb: Optional[Framebuffer] = Framebuffer() if use_fb else None
        self.reader: Optional[EvdevReader] = EvdevReader() if use_fb else None

        self.view = "inbox"  # inbox | read | compose | settings
        self.all_messages: List[MailItem] = self.store.list_messages(self.cfg.demo_mode, self.cfg.account_key())
        self.unread_only = False
        self.search_query = ""
        self.searching = False
        self.messages: List[MailItem] = list(self.all_messages)
        self.selected = 0
        self.read_scroll = 0
        self.read_max_scroll = 0
        self.read_visible = 7
        self.show_quick = False
        self.quick_idx = 0
        self.show_summary = False
        self.summary_text = ""
        self.summary_title = ""
        self.confirm_del = False

        # Compose state (0=To, 1=Subj, 2=Body, 3=Send button)
        self.c_to = ""
        self.c_subject = ""
        self.c_body = ""
        self.c_field = 0

        self.status = ""
        self.status_until = 0.0
        self.dirty = True
        self.running = True
        self._syncing = False
        self._last_poll = time.time()

        self.web = WebSetupServer(
            get_cfg=lambda: self.cfg,
            on_save=self._on_web_save,
        )

    def _set_status(self, msg: str, duration: float = 3.0) -> None:
        self.status = msg
        self.status_until = time.time() + duration
        self.dirty = True

    def _current_status(self) -> str:
        if self.status and time.time() < self.status_until:
            return self.status
        return ""

    def _apply_filter(self) -> None:
        items = self.all_messages
        if self.unread_only:
            items = [m for m in items if m.unread]
        q = self.search_query.strip().lower()
        if q:
            items = [
                m for m in items
                if q in m.sender.lower() or q in m.sender_addr.lower() or q in m.subject.lower() or q in m.body.lower()
            ]
        self.messages = list(items)
        if self.messages:
            self.selected = max(0, min(self.selected, len(self.messages) - 1))
        else:
            self.selected = 0
        self.dirty = True

    def _on_web_save(self, cfg: MailConfig) -> None:
        self.cfg = cfg
        self.all_messages = self.store.list_messages(self.cfg.demo_mode, self.cfg.account_key())
        self.selected = 0
        self._apply_filter()
        self._set_status(tr(self.cfg.lang, "st_cfg_updated"), 4.0)

    def _reload_local(self) -> None:
        self.all_messages = self.store.list_messages(self.cfg.demo_mode, self.cfg.account_key())
        self._apply_filter()

    def _switch_account(self) -> None:
        if len(self.cfg.accounts) < 2:
            self._set_status(tr(self.cfg.lang, "st_acct_single"), 1.6)
            return
        self.cfg.apply_account(self.cfg.active_account + 1)
        self.cfg.demo_mode = False
        save_config(self.cfg)
        self.search_query = ""
        self.unread_only = False
        self.selected = 0
        self._reload_local()
        label = self.cfg.account_label()
        self._set_status(tr(self.cfg.lang, "st_acct_switched", name=label), 2.2)
        # Auto-sync immediately when switching to an account with no cached messages yet
        if not self.all_messages and self.cfg.is_configured():
            self._sync_async(silent=False)

    def _sync_async(self, silent: bool = False) -> None:
        if self._syncing:
            return
        if self.cfg.demo_mode:
            if not silent:
                self.store.ensure_demo_seed()
                self._reload_local()
                self._set_status(tr(self.cfg.lang, "st_demo_refresh"), 1.8)
            return
        if not self.cfg.is_configured():
            if not silent:
                self._set_status(tr(self.cfg.lang, "st_setup_first"), 3.5)
            return
        self._syncing = True
        self._last_poll = time.time()
        if not silent:
            self._set_status(tr(self.cfg.lang, "st_syncing"), 15.0)

        acct_key = self.cfg.account_key()
        existing = self.store.map_by_uid(acct_key)
        sync_cfg = MailConfig(**{k: getattr(self.cfg, k) for k in MailConfig.__dataclass_fields__})
        sync_cfg.accounts = [dict(a) for a in self.cfg.accounts]

        def worker() -> None:
            try:
                items, new_cnt = fetch_inbox(sync_cfg, existing=existing)
                self.store.replace_messages(items, is_demo=False, account=acct_key)
                # Guard: only update visible list if user is still on the same account
                if self.cfg.account_key() == acct_key:
                    self.all_messages = items
                    if not silent:
                        self.selected = 0
                    self._apply_filter()
                if new_cnt > 0 and self.cfg.chime_enabled:
                    play_new_mail_chime()
                if self.cfg.account_key() == acct_key:
                    if silent and new_cnt > 0:
                        self._set_status(tr(self.cfg.lang, "st_new_mail", n=new_cnt), 4.0)
                    elif not silent:
                        self._set_status(tr(self.cfg.lang, "st_synced", new=new_cnt), 2.5)
                elif new_cnt > 0:
                    self._set_status(tr(self.cfg.lang, "st_new_mail", n=new_cnt), 3.0)
            except Exception as e:
                if not silent and self.cfg.account_key() == acct_key:
                    self._set_status(tr(self.cfg.lang, "st_sync_fail", err=str(e)[:12]), 4.0)
            finally:
                self._syncing = False
                self.dirty = True

        threading.Thread(target=worker, daemon=True).start()

    def _send_async(self, to_addr: str, subject: str, body: str, return_view: str = "inbox") -> None:
        if self.cfg.demo_mode:
            self.view = return_view
            self._set_status(tr(self.cfg.lang, "st_demo_sent"), 2.5)
            return
        if not to_addr.strip():
            self._set_status(tr(self.cfg.lang, "st_no_to"), 2.5)
            return
        self._set_status(tr(self.cfg.lang, "st_sending"), 15.0)

        def worker() -> None:
            try:
                send_email(self.cfg, to_addr, subject, body)
                self.view = return_view
                self._set_status(tr(self.cfg.lang, "st_sent"), 3.0)
            except Exception as e:
                self._set_status(tr(self.cfg.lang, "st_send_fail", err=str(e)[:14]), 4.0)
            finally:
                self.dirty = True

        threading.Thread(target=worker, daemon=True).start()

    def _open_summary_async(self, item: MailItem) -> None:
        self.show_summary = True
        self.summary_title = "AI"
        self.summary_text = tr(self.cfg.lang, "summary_loading")
        self.dirty = True

        def worker() -> None:
            txt, lbl = summarize_email(
                item.subject,
                item.body,
                api_url=self.cfg.ai_api_url,
                api_key=self.cfg.ai_api_key,
                model=self.cfg.ai_model,
                lang=self.cfg.lang,
            )
            self.summary_title = lbl
            self.summary_text = txt
            self.dirty = True

        threading.Thread(target=worker, daemon=True).start()

    def _render(self):
        st = self._current_status()
        if self.view == "inbox":
            return render_inbox(
                self.messages,
                self.selected,
                self.cfg,
                status=st,
                confirm_del=self.confirm_del,
                unread_only=self.unread_only,
                search_query=self.search_query,
                searching=self.searching,
            )
        if self.view == "read" and self.messages:
            img, max_sc, vis = render_read(
                self.messages[self.selected],
                self.read_scroll,
                status=st,
                show_quick=self.show_quick,
                quick_idx=self.quick_idx,
                lang=self.cfg.lang,
                show_summary=self.show_summary,
                summary_text=self.summary_text,
                summary_title=self.summary_title,
            )
            self.read_max_scroll = max_sc
            self.read_visible = vis
            return img
        if self.view == "compose":
            return render_compose(self.c_to, self.c_subject, self.c_body, self.c_field, status=st, lang=self.cfg.lang)
        return render_settings(self.cfg, self.web.running, self.web.url, status=st)

    def _open_compose(self, to_addr: str = "", subject: str = "", body: str = "") -> None:
        self.c_to = to_addr
        self.c_subject = subject
        self.c_body = body
        self.c_field = 2 if to_addr else 0
        self.view = "compose"
        self.dirty = True

    def _handle_key(self, code_name: str, nav: str) -> None:
        if self.view == "compose":
            ctrl = bool(self.reader and self.reader.ctrl)
            if code_name == "KEY_ESC":
                self.view = "inbox"
                self.dirty = True
                return
            if code_name == "KEY_TAB":
                self.c_field = (self.c_field + 1) % 4
                self.dirty = True
                return
            if code_name in ("KEY_ENTER", "KEY_KPENTER"):
                # Anti-mis-send: send only on button OR Ctrl+Enter; Enter adds newline in body
                if ctrl or self.c_field == 3:
                    self._send_async(self.c_to, self.c_subject, self.c_body, return_view="inbox")
                elif self.c_field == 2:
                    self.c_body += "\n"
                    self.dirty = True
                else:
                    self.c_field += 1
                    self.dirty = True
                return
            if code_name == "KEY_BACKSPACE":
                if self.c_field == 0:
                    self.c_to = self.c_to[:-1]
                elif self.c_field == 1:
                    self.c_subject = self.c_subject[:-1]
                elif self.c_field == 2:
                    self.c_body = self.c_body[:-1]
                self.dirty = True
                return
            if self.c_field < 3:
                ch = self.reader.code_to_char(code_name) if self.reader else ""
                if ch:
                    if self.c_field == 0:
                        self.c_to += ch
                    elif self.c_field == 1:
                        self.c_subject += ch
                    else:
                        self.c_body += ch
                    self.dirty = True
            return

        if self.view == "read" and self.show_summary:
            if nav in ("ESC", "q", "i", "ENTER"):
                self.show_summary = False
                self.dirty = True
            return

        if self.view == "read" and self.show_quick:
            replies = quick_replies(self.cfg.lang)
            if nav in ("UP", "LEFT"):
                self.quick_idx = (self.quick_idx - 1) % len(replies)
                self.dirty = True
            elif nav in ("DOWN", "RIGHT"):
                self.quick_idx = (self.quick_idx + 1) % len(replies)
                self.dirty = True
            elif nav == "ENTER":
                m = self.messages[self.selected]
                subj = m.subject if m.subject.lower().startswith("re:") else f"Re: {m.subject}"
                self.show_quick = False
                self._send_async(m.sender_addr or m.sender, subj, replies[self.quick_idx], return_view="read")
            elif nav in ("ESC", "q", "t"):
                self.show_quick = False
                self.dirty = True
            return

        if self.view == "inbox" and self.searching:
            if code_name == "KEY_ESC":
                self.search_query = ""
                self.searching = False
                self._apply_filter()
                return
            if code_name in ("KEY_ENTER", "KEY_KPENTER"):
                self.searching = False
                self.dirty = True
                return
            if code_name == "KEY_BACKSPACE":
                self.search_query = self.search_query[:-1]
                self._apply_filter()
                return
            ch = self.reader.code_to_char(code_name) if self.reader else ""
            if ch:
                self.search_query += ch
                self._apply_filter()
            return

        if self.view == "inbox":
            if nav != "d":
                self.confirm_del = False
            if nav == "UP":
                if self.messages:
                    self.selected = (self.selected - 1) % len(self.messages)
                    self.dirty = True
            elif nav == "DOWN":
                if self.messages:
                    self.selected = (self.selected + 1) % len(self.messages)
                    self.dirty = True
            elif nav == "TAB":
                self._switch_account()
            elif nav == "ENTER":
                if self.messages:
                    m = self.messages[self.selected]
                    if m.unread:
                        m.unread = False
                        self.store.set_unread(m.uid, False, account=self.cfg.account_key())
                        if not m.is_demo:
                            threading.Thread(target=set_remote_seen, args=(self.cfg, m.uid, True), daemon=True).start()
                    self.read_scroll = 0
                    self.show_quick = False
                    self.show_summary = False
                    self.view = "read"
                    self.dirty = True
            elif nav == "g":
                self.searching = True
                self.dirty = True
            elif nav == "1":
                self.unread_only = False
                self._apply_filter()
                self._set_status(tr(self.cfg.lang, "st_all"), 1.2)
            elif nav == "2":
                self.unread_only = True
                self._apply_filter()
                self._set_status(tr(self.cfg.lang, "st_unread_only"), 1.2)
            elif nav == "r":
                self._sync_async(silent=False)
            elif nav == "a":
                self._open_compose()
            elif nav == "m":
                if self.messages:
                    m = self.messages[self.selected]
                    m.unread = not m.unread
                    self.store.set_unread(m.uid, m.unread, account=self.cfg.account_key())
                    if not m.is_demo:
                        threading.Thread(target=set_remote_seen, args=(self.cfg, m.uid, not m.unread), daemon=True).start()
                    self._set_status(tr(self.cfg.lang, "st_mark_unread" if m.unread else "st_mark_read"), 1.5)
            elif nav == "d":
                if not self.messages:
                    return
                if not self.confirm_del:
                    self.confirm_del = True
                    self.dirty = True
                else:
                    m = self.messages.pop(self.selected)
                    self.all_messages = [x for x in self.all_messages if x.uid != m.uid]
                    self.store.delete_message(m.uid, account=self.cfg.account_key())
                    if not m.is_demo:
                        threading.Thread(target=delete_remote_message, args=(self.cfg, m.uid), daemon=True).start()
                    self.selected = max(0, min(self.selected, len(self.messages) - 1))
                    self.confirm_del = False
                    self._set_status(tr(self.cfg.lang, "st_deleted"), 1.8)
            elif nav == "s":
                self.view = "settings"
                self.dirty = True
            elif nav in ("q", "ESC"):
                if self.search_query:
                    self.search_query = ""
                    self._apply_filter()
                    self._set_status(tr(self.cfg.lang, "st_clear_search"), 1.2)
                else:
                    self.running = False
            return

        if self.view == "read":
            step = max(1, self.read_visible - 1)
            if nav == "UP":
                self.read_scroll = max(0, self.read_scroll - 2)
                self.dirty = True
            elif nav == "DOWN":
                self.read_scroll = min(self.read_max_scroll, self.read_scroll + 2)
                self.dirty = True
            elif nav == "SPACE":
                self.read_scroll = min(self.read_max_scroll, self.read_scroll + step)
                self.dirty = True
            elif nav == "b":
                self.read_scroll = max(0, self.read_scroll - step)
                self.dirty = True
            elif nav == "i":
                self._open_summary_async(self.messages[self.selected])
            elif nav == "t":
                self.show_quick = True
                self.quick_idx = 0
                self.dirty = True
            elif nav == "a":
                m = self.messages[self.selected]
                subj = m.subject if m.subject.lower().startswith("re:") else f"Re: {m.subject}"
                self._open_compose(m.sender_addr or m.sender, subj, "")
            elif nav == "e":
                m = self.messages[self.selected]
                if not m.attachments:
                    self._set_status(tr(self.cfg.lang, "st_no_att"), 1.5)
                elif m.is_demo:
                    self._set_status(tr(self.cfg.lang, "st_demo_dl"), 2.2)
                else:
                    self._set_status(tr(self.cfg.lang, "st_dl_ing"), 10.0)

                    def _dl(uid=m.uid):
                        cnt, info = download_attachments(self.cfg, uid)
                        if cnt > 0:
                            self._set_status(tr(self.cfg.lang, "st_dl_ok", n=cnt), 3.0)
                        else:
                            self._set_status(tr(self.cfg.lang, "st_dl_fail", err=info[:10]), 3.0)

                    threading.Thread(target=_dl, daemon=True).start()
            elif nav == "m":
                m = self.messages[self.selected]
                m.unread = not m.unread
                self.store.set_unread(m.uid, m.unread, account=self.cfg.account_key())
                if not m.is_demo:
                    threading.Thread(target=set_remote_seen, args=(self.cfg, m.uid, not m.unread), daemon=True).start()
                self._set_status(tr(self.cfg.lang, "st_mark_unread" if m.unread else "st_mark_read"), 1.5)
            elif nav in ("ESC", "q", "LEFT"):
                self.view = "inbox"
                self.dirty = True
            return

        if self.view == "settings":
            if code_name == "KEY_L":
                self.cfg.lang = "en" if self.cfg.lang != "en" else "zh"
                save_config(self.cfg)
                self._set_status(tr(self.cfg.lang, "st_lang_switched"), 2.0)
            elif nav == "n":
                self._switch_account()
            elif nav == "p":
                self.cfg.auto_poll = not self.cfg.auto_poll
                save_config(self.cfg)
                self._set_status(tr(self.cfg.lang, "st_poll_on" if self.cfg.auto_poll else "st_poll_off"), 2.0)
            elif nav == "w":
                if self.web.running:
                    self.web.stop()
                    self._set_status(tr(self.cfg.lang, "st_web_off"), 2.0)
                else:
                    try:
                        self.web.start(self.cfg.web_port)
                        self._set_status(tr(self.cfg.lang, "st_web_on"), 2.5)
                    except Exception as e:
                        self._set_status(tr(self.cfg.lang, "st_web_fail", err=str(e)[:10]), 3.0)
                self.dirty = True
            elif nav == "r":
                self._sync_async(silent=False)
            elif nav in ("ESC", "q", "LEFT"):
                if self.web.running:
                    self.web.stop()
                self.view = "inbox"
                self.dirty = True

    def run(self) -> None:
        def _stop(_sig, _frame):
            self.running = False

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)

        try:
            while self.running:
                now = time.time()
                if self.status and now >= self.status_until:
                    self.status = ""
                    self.dirty = True
                # Low-frequency background silent sync
                if (
                    self.cfg.auto_poll
                    and not self.cfg.demo_mode
                    and self.cfg.is_configured()
                    and not self._syncing
                    and now - self._last_poll >= max(60, int(self.cfg.poll_interval_sec))
                ):
                    self._sync_async(silent=True)
                if self.dirty:
                    img = self._render()
                    if self.fb:
                        self.fb.blit(img)
                    self.dirty = False
                if self.reader:
                    evs = self.reader.poll_events(timeout=0.12)
                    for code_name, nav, val in evs:
                        if val in (1, 2):
                            self._handle_key(code_name, nav)
                else:
                    time.sleep(0.12)
        finally:
            self.web.stop()
            if self.reader:
                self.reader.close()
            if self.fb:
                self.fb.close()
            self.store.close()


def dump_previews(out_dir: str, lang: str = "zh") -> None:
    os.makedirs(out_dir, exist_ok=True)
    app = ZeroMailApp(use_fb=False)
    app.cfg.lang = lang
    app._render().save(os.path.join(out_dir, f"{lang}_01_inbox.png"))
    app.view = "read"
    app.selected = 2 if len(app.messages) > 2 else 0
    app.read_scroll = 0
    app._render().save(os.path.join(out_dir, f"{lang}_02_read_clean.png"))
    app.show_summary = True
    app.summary_title = "AI Summary" if lang == "en" else "离线要点摘要"
    app.summary_text = "• Google security alert on Windows\n• Backup email linked successfully\n• Ignore if this was you"
    app._render().save(os.path.join(out_dir, f"{lang}_03_summary.png"))
    app.show_summary = False
    app._open_compose("lin@example.org", "Re: Friday", "Line 1\nLine 2")
    app.c_field = 3  # highlight Send button
    app._render().save(os.path.join(out_dir, f"{lang}_04_compose_btn.png"))
    app.view = "settings"
    app.web.running = True
    app.web.url = "http://192.168.1.x:8765"
    app._render().save(os.path.join(out_dir, f"{lang}_05_settings.png"))
    app.web.running = False
    app.store.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="ZeroMail (邮零)")
    parser.add_argument("--fb", action="store_true", help="Run on /dev/fb0 + evdev")
    parser.add_argument("--dump-previews", metavar="DIR", help="Render UI preview PNGs and exit")
    parser.add_argument("--lang", choices=["zh", "en"], default="zh", help="Preview language")
    args = parser.parse_args()
    if args.dump_previews:
        dump_previews(args.dump_previews, lang=args.lang)
        return
    ZeroMailApp(use_fb=args.fb or True).run()


if __name__ == "__main__":
    main()
