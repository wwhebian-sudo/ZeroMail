"""Temporary LAN Web setup server v2.0 (multi-account, AI API, polling, encrypted secrets)."""

from __future__ import annotations

import html
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Optional
from urllib.parse import parse_qs, urlparse

from .config import MailConfig, PRESETS, save_config
from .mail_client import test_connection


def get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


_WEB_TEXT = {
    "zh": {
        "title": "ZeroMail 邮零 v2.0 · 配置中心",
        "sub": "支持多账号、授权码本地加密、自动轮询提示音与 AI 摘要 API。",
        "accts_title": "已保存账号（点击切换，最多同时管理多个）",
        "lang_lbl": "界面语言 / Language",
        "preset_lbl": "邮箱服务商预设",
        "email_lbl": "邮箱地址（保存新地址会自动加入多账号列表）",
        "pw_lbl": "授权码 / 应用专用密码（本地 Fernet 加密保存）",
        "pw_ph": "留空则保持不变",
        "imap_lbl": "IMAP 服务器",
        "smtp_lbl": "SMTP 服务器",
        "port_lbl": "端口",
        "ssl_lbl": "SMTP 使用 SSL (465端口勾选，587不勾选)",
        "demo_lbl": "使用演示模式（不连接真实邮箱）",
        "poll_lbl": "启用后台低频轮询 (每5分钟检查新邮件)",
        "chime_lbl": "来新邮件时播放轻柔提示音",
        "ai_title": "AI 一键摘要（可选，留空则使用内置离线摘要）",
        "ai_url": "API Base URL (OpenAI 兼容，如 https://api.deepseek.com/v1)",
        "ai_key": "API Key（本地加密保存，留空保持不变）",
        "ai_model": "模型名 (如 deepseek-chat / gpt-4o-mini)",
        "btn_test": "测试连接",
        "btn_save": "保存并应用",
        "btn_del": "删除",
        "saved": "已保存（授权码已加密）！回到 CardputerZero 按 R 增量同步。",
        "deleted": "已删除该账号。",
        "switched": "已切换当前账号，保存或回到设备按 R 同步。",
        "tip": "配置保存在 ~/.config/zeromail/config.json（0600），密钥位于同目录 .key（0600）。",
    },
    "en": {
        "title": "ZeroMail v2.0 · Setup Center",
        "sub": "Multi-account, local Fernet encryption, auto-poll chime & optional AI summary API.",
        "accts_title": "Saved Accounts (click to switch)",
        "lang_lbl": "Language / 界面语言",
        "preset_lbl": "Email Provider Preset",
        "email_lbl": "Email Address (new address is appended to accounts)",
        "pw_lbl": "App Password / Auth Code (encrypted locally)",
        "pw_ph": "Leave blank to keep current",
        "imap_lbl": "IMAP Server",
        "smtp_lbl": "SMTP Server",
        "port_lbl": "Port",
        "ssl_lbl": "Use SSL for SMTP (check for 465, uncheck for 587)",
        "demo_lbl": "Use Demo Mode (offline sample inbox)",
        "poll_lbl": "Enable background auto-poll (every 5 min)",
        "chime_lbl": "Play gentle chime on new email",
        "ai_title": "AI Summary (Optional; leave blank for offline summary)",
        "ai_url": "API Base URL (OpenAI-compatible)",
        "ai_key": "API Key (encrypted locally; blank keeps current)",
        "ai_model": "Model (e.g. gpt-4o-mini / deepseek-chat)",
        "btn_test": "Test Conn",
        "btn_save": "Save & Apply",
        "btn_del": "Del",
        "saved": "Saved (secrets encrypted)! Press R on CardputerZero to sync.",
        "deleted": "Account removed.",
        "switched": "Switched active account. Press R on device to sync.",
        "tip": "Stored at ~/.config/zeromail/config.json (0600) with key at .key (0600).",
    },
}


def _render_page(
    cfg: MailConfig,
    notice: str = "",
    ok: bool = True,
    lang_override: str = "",
    new_mode: bool = False,
) -> str:
    lang = lang_override or cfg.lang or "zh"
    t = _WEB_TEXT["en"] if lang == "en" else _WEB_TEXT["zh"]
    view_preset = "qq" if new_mode else cfg.preset
    view_email = "" if new_mode else cfg.email
    view_imap = "imap.qq.com" if new_mode else cfg.imap_host
    view_imap_port = 993 if new_mode else cfg.imap_port
    view_smtp = "smtp.qq.com" if new_mode else cfg.smtp_host
    view_smtp_port = 465 if new_mode else cfg.smtp_port
    opts = []
    for key, p in PRESETS.items():
        sel = " selected" if view_preset == key else ""
        opts.append(f'<option value="{key}"{sel}>{html.escape(p["label"])}</option>')
    presets_js = json.dumps(PRESETS, ensure_ascii=False)
    cls = "notice" if ok else "notice err"
    notice_html = f'<div class="{cls}">{html.escape(notice)}</div>' if notice else ""
    ssl_checked = " checked" if (True if new_mode else cfg.smtp_ssl) else ""
    poll_checked = " checked" if cfg.auto_poll else ""
    chime_checked = " checked" if cfg.chime_enabled else ""
    sel_zh = " selected" if lang != "en" else ""
    sel_en = " selected" if lang == "en" else ""
    html_lang = "en" if lang == "en" else "zh-CN"

    acct_pills = []
    for i, acc in enumerate(cfg.accounts):
        em = html.escape(str(acc.get("email", "")))
        act_cls = "pill active" if (not new_mode and i == cfg.active_account) else "pill"
        acct_pills.append(
            f'<span class="{act_cls}"><a href="/switch?idx={i}">{em}</a>'
            f'<a class="del" href="/del?idx={i}" title="{html.escape(t["btn_del"])}">×</a></span>'
        )
    add_lbl = "+ Add Account" if lang == "en" else "+ 新增账号"
    add_cls = "pill active" if new_mode else "pill"
    acct_pills.append(f'<span class="{add_cls}"><a href="/new">{add_lbl}</a></span>')
    accts_html = f'<div class="sec">{html.escape(t["accts_title"])}</div><div class="pills">{"".join(acct_pills)}</div>'

    fl_lbl = "Sync Limit (latest emails)" if lang == "en" else "每个邮箱同步封数"
    fl_opts = "".join(
        f'<option value="{n}"{" selected" if int(cfg.fetch_limit) == n else ""}>{n}</option>'
        for n in (25, 50, 100)
    )

    return f"""<!doctype html>
<html lang="{html_lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(t['title'])}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background:#0b0e14; color:#eaf0f8; margin:0; padding:16px; }}
  .card {{ max-width:480px; margin:0 auto; background:#121721; border:1px solid #28344a; border-radius:12px; padding:18px; }}
  h1 {{ font-size:18px; margin:0 0 6px; }}
  .sub {{ font-size:12px; color:#808ea5; margin-bottom:14px; }}
  .sec {{ font-size:12px; color:#60a5fa; margin:14px 0 6px; font-weight:600; border-top:1px solid #1f293d; padding-top:10px; }}
  .pills {{ display:flex; flex-wrap:wrap; gap:6px; margin-bottom:8px; }}
  .pill {{ display:inline-flex; align-items:center; background:#1a2232; border:1px solid #28344a; border-radius:16px; font-size:12px; padding:4px 8px; }}
  .pill.active {{ border-color:#3b82f6; background:#1b2c4a; }}
  .pill a {{ color:#eaf0f8; text-decoration:none; }}
  .pill a.del {{ color:#f43f5e; margin-left:7px; font-weight:bold; }}
  label {{ display:block; font-size:12px; color:#bac6d8; margin:9px 0 4px; }}
  input, select {{ width:100%; box-sizing:border-box; padding:8px 10px; border-radius:8px; border:1px solid #28344a; background:#0b0e14; color:#eaf0f8; font-size:14px; }}
  .row {{ display:flex; gap:10px; }}
  .row > div {{ flex:1; }}
  .chk {{ display:flex; align-items:center; gap:8px; margin-top:9px; font-size:13px; }}
  .chk input {{ width:auto; }}
  button {{ width:100%; padding:10px; border:none; border-radius:8px; background:#3b82f6; color:#fff; font-size:14px; font-weight:600; cursor:pointer; }}
  .btns {{ display:flex; gap:10px; margin-top:16px; }}
  .btn-sec {{ background:#1f2937; border:1px solid #374151; }}
  .notice {{ background:#103828; border:1px solid #10b981; color:#d1fae5; padding:8px 10px; border-radius:8px; font-size:13px; margin-bottom:12px; line-height:1.45; }}
  .notice.err {{ background:#3b1520; border-color:#f43f5e; color:#ffe4e6; }}
  .tip {{ margin-top:12px; font-size:11px; color:#808ea5; line-height:1.5; }}
</style>
</head>
<body>
<div class="card">
  <h1>{html.escape(t['title'])}</h1>
  <div class="sub">{html.escape(t['sub'])}</div>
  {notice_html}
  {accts_html}
  <form method="post" action="/save">
    <label>{html.escape(t['lang_lbl'])}</label>
    <select name="lang" onchange="location.href='/?lang='+this.value">
      <option value="zh"{sel_zh}>简体中文</option>
      <option value="en"{sel_en}>English</option>
    </select>
    <label>{html.escape(t['preset_lbl'])}</label>
    <select name="preset" id="preset" onchange="applyPreset(this.value)">
      {''.join(opts)}
    </select>
    <label>{html.escape(t['email_lbl'])}</label>
    <input name="email" type="email" value="{html.escape(view_email)}" placeholder="name@example.com">
    <label>{html.escape(t['pw_lbl'])}</label>
    <input name="password" type="password" value="" placeholder="{html.escape(t['pw_ph'])}">
    <div class="row">
      <div>
        <label>{html.escape(t['imap_lbl'])}</label>
        <input name="imap_host" id="imap_host" value="{html.escape(view_imap)}">
      </div>
      <div style="max-width:90px">
        <label>{html.escape(t['port_lbl'])}</label>
        <input name="imap_port" id="imap_port" type="number" value="{view_imap_port}">
      </div>
    </div>
    <div class="row">
      <div>
        <label>{html.escape(t['smtp_lbl'])}</label>
        <input name="smtp_host" id="smtp_host" value="{html.escape(view_smtp)}">
      </div>
      <div style="max-width:90px">
        <label>{html.escape(t['port_lbl'])}</label>
        <input name="smtp_port" id="smtp_port" type="number" value="{view_smtp_port}">
      </div>
    </div>
    <label>{fl_lbl}</label>
    <select name="fetch_limit">{fl_opts}</select>
    <div class="chk"><input type="checkbox" name="smtp_ssl" value="1"{ssl_checked}> {html.escape(t['ssl_lbl'])}</div>
    <div class="chk"><input type="checkbox" name="auto_poll" value="1"{poll_checked}> {html.escape(t['poll_lbl'])}</div>
    <div class="chk"><input type="checkbox" name="chime_enabled" value="1"{chime_checked}> {html.escape(t['chime_lbl'])}</div>

    <div class="sec">{html.escape(t['ai_title'])}</div>
    <label>{html.escape(t['ai_url'])}</label>
    <input name="ai_api_url" value="{html.escape(cfg.ai_api_url)}" placeholder="https://api.deepseek.com/v1">
    <label>{html.escape(t['ai_key'])}</label>
    <input name="ai_api_key" type="password" value="" placeholder="{html.escape(t['pw_ph'])}">
    <label>{html.escape(t['ai_model'])}</label>
    <input name="ai_model" value="{html.escape(cfg.ai_model)}" placeholder="gpt-4o-mini">

    <div class="btns">
      <button type="submit" name="action" value="test" class="btn-sec">{html.escape(t['btn_test'])}</button>
      <button type="submit" name="action" value="save">{html.escape(t['btn_save'])}</button>
    </div>
  </form>
  <div class="tip">{html.escape(t['tip'])}</div>
</div>
<script>
const PRESETS = {presets_js};
function applyPreset(k) {{
  const p = PRESETS[k];
  if (!p || k === 'custom') return;
  document.getElementById('imap_host').value = p.imap_host;
  document.getElementById('imap_port').value = p.imap_port;
  document.getElementById('smtp_host').value = p.smtp_host;
  document.getElementById('smtp_port').value = p.smtp_port;
  document.querySelector('input[name="smtp_ssl"]').checked = !!p.smtp_ssl;
}}
</script>
</body>
</html>"""


class WebSetupServer:
    def __init__(self, get_cfg: Callable[[], MailConfig], on_save: Callable[[MailConfig], None]) -> None:
        self.get_cfg = get_cfg
        self.on_save = on_save
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.running = False
        self.url = ""

    def start(self, port: int = 8765) -> str:
        if self.running:
            return self.url
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _send_html(self, html_str: str):
                body = html_str.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                parsed = urlparse(self.path)
                qs = parse_qs(parsed.query)
                cfg = parent.get_cfg()
                t = _WEB_TEXT["en"] if cfg.lang == "en" else _WEB_TEXT["zh"]

                if parsed.path == "/new":
                    msg = "Fill in the new email address and auth code below." if cfg.lang == "en" else "请填入新邮箱地址与授权码，不会影响已有账号。"
                    self._send_html(_render_page(cfg, msg, ok=True, new_mode=True))
                    return

                if parsed.path == "/switch":
                    try:
                        idx = int(qs.get("idx", ["0"])[0])
                        if cfg.apply_account(idx):
                            save_config(cfg)
                            parent.on_save(cfg)
                    except Exception:
                        pass
                    self._send_html(_render_page(cfg, t["switched"], ok=True))
                    return

                if parsed.path == "/del":
                    try:
                        idx = int(qs.get("idx", ["-1"])[0])
                        if 0 <= idx < len(cfg.accounts):
                            cfg.accounts.pop(idx)
                            if cfg.accounts:
                                cfg.apply_account(min(idx, len(cfg.accounts) - 1))
                            else:
                                cfg.email = ""
                                cfg.password = ""
                                cfg.active_account = 0
                            save_config(cfg)
                            parent.on_save(cfg)
                    except Exception:
                        pass
                    self._send_html(_render_page(cfg, t["deleted"], ok=True))
                    return

                lang_ovr = qs.get("lang", [""])[0]
                if lang_ovr not in ("zh", "en"):
                    lang_ovr = ""
                self._send_html(_render_page(cfg, lang_override=lang_ovr))

            def do_POST(self):
                if self.path != "/save":
                    self.send_response(404)
                    self.end_headers()
                    return
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8", errors="replace")
                form = parse_qs(raw, keep_blank_values=True)
                cfg = parent.get_cfg()
                new_lang = form.get("lang", [cfg.lang])[0]
                if new_lang in ("zh", "en"):
                    cfg.lang = new_lang
                cfg.preset = form.get("preset", [cfg.preset])[0]
                new_email = form.get("email", [cfg.email])[0].strip()
                pw = form.get("password", [""])[0]
                # Remove accidental spaces copied with 16-char auth codes (e.g. QQ Mail "abcd efgh ijkl mnop")
                if pw:
                    pw = "".join(pw.split())
                if new_email.lower() != cfg.email.lower() and not pw:
                    # Keep existing saved password if that email already exists in accounts
                    found = next((a.get("password", "") for a in cfg.accounts if str(a.get("email", "")).lower() == new_email.lower()), "")
                    cfg.password = found
                elif pw:
                    cfg.password = pw
                cfg.email = new_email
                # Auto-detect matching server preset when user changes email domain
                dom = new_email.split("@", 1)[1].lower() if "@" in new_email else ""
                if dom in ("sina.com", "sina.cn"):
                    cfg.preset = "sina"
                    cfg.imap_host, cfg.imap_port = "imap.sina.com", 993
                    cfg.smtp_host, cfg.smtp_port, cfg.smtp_ssl = "smtp.sina.com", 465, True
                elif dom == "vip.sina.com":
                    cfg.preset = "sina_vip"
                    cfg.imap_host, cfg.imap_port = "imap.vip.sina.com", 993
                    cfg.smtp_host, cfg.smtp_port, cfg.smtp_ssl = "smtp.vip.sina.com", 465, True
                elif dom == "qq.com":
                    cfg.preset = "qq"
                    cfg.imap_host, cfg.imap_port = "imap.qq.com", 993
                    cfg.smtp_host, cfg.smtp_port, cfg.smtp_ssl = "smtp.qq.com", 465, True
                elif dom == "163.com":
                    cfg.preset = "163"
                    cfg.imap_host, cfg.imap_port = "imap.163.com", 993
                    cfg.smtp_host, cfg.smtp_port, cfg.smtp_ssl = "smtp.163.com", 465, True
                elif dom == "126.com":
                    cfg.preset = "126"
                    cfg.imap_host, cfg.imap_port = "imap.126.com", 993
                    cfg.smtp_host, cfg.smtp_port, cfg.smtp_ssl = "smtp.126.com", 465, True
                else:
                    cfg.imap_host = form.get("imap_host", [cfg.imap_host])[0].strip()
                    cfg.smtp_host = form.get("smtp_host", [cfg.smtp_host])[0].strip()
                    try:
                        cfg.imap_port = int(form.get("imap_port", [str(cfg.imap_port)])[0])
                        cfg.smtp_port = int(form.get("smtp_port", [str(cfg.smtp_port)])[0])
                    except Exception:
                        pass
                    cfg.smtp_ssl = "smtp_ssl" in form
                cfg.demo_mode = False
                cfg.auto_poll = "auto_poll" in form
                cfg.chime_enabled = "chime_enabled" in form
                try:
                    fl = int(form.get("fetch_limit", [str(cfg.fetch_limit)])[0])
                    if fl in (25, 50, 100):
                        cfg.fetch_limit = fl
                except Exception:
                    pass
                cfg.ai_api_url = form.get("ai_api_url", [cfg.ai_api_url])[0].strip()
                ai_key = form.get("ai_api_key", [""])[0].strip()
                if ai_key:
                    cfg.ai_api_key = ai_key
                cfg.ai_model = form.get("ai_model", [cfg.ai_model])[0].strip() or "gpt-4o-mini"

                action = form.get("action", ["save"])[0]
                t = _WEB_TEXT["en"] if cfg.lang == "en" else _WEB_TEXT["zh"]
                if action == "test":
                    ok, msg = test_connection(cfg)
                    # Only save automatically when test succeeds or user explicitly clicks Save
                    if ok:
                        save_config(cfg)
                        parent.on_save(cfg)
                    self._send_html(_render_page(cfg, msg, ok=ok))
                else:
                    save_config(cfg)
                    parent.on_save(cfg)
                    self._send_html(_render_page(cfg, t["saved"], ok=True))

        self._server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        self.running = True
        self.url = f"http://{get_local_ip()}:{port}"
        return self.url

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        self.running = False
        self.url = ""
