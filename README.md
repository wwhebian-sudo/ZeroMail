# ZeroMail (邮零)

<p align="center">
  <img src="icon.png" width="96" alt="ZeroMail icon">
</p>

Bilingual (ZH/EN) lightweight pocket IMAP/SMTP email triage client for **M5Stack CardputerZero** (`320×170` `/dev/fb0` RGB565 + `tca8418c` evdev keyboard).

专为 **M5Stack CardputerZero**（`320×170` 小屏 + 46 键物理键盘）打造的中英双语轻量口袋邮箱终端。

## Features / 核心功能

- **Multi-account strict isolation / 多账号严格隔离**: SQLite `PRIMARY KEY (account, uid)` composite cache with instant `Tab` / `N` switching.
- **Incremental IMAP sync / 增量同步**: Batch `FLAGS` refresh + fetch new message bodies only; async guard prevents cross-account overwrite.
- **Local encrypted secrets / 本地加密存储**: Auth codes & API keys encrypted on disk with `cryptography.fernet` (`~/.config/zeromail/.key`, `0600`).
- **Phone / PC Web Setup / 手机网页配对**: Built-in temporary LAN setup server (`:8765`, auto-stops on exit) with **Test Connection**, **+ Add Account**, domain auto-matching, and `25/50/100` sync limit.
- **Smart OTP highlight / 验证码高亮与角标**: Auto-detects 4–8 digit OTP codes with `[OTP]`/`[码]` inbox badges and a prominent read-view banner.
- **Smart text cleanup & word wrap / 文本清洗与英文单词折行**: Strips `[image: ...]`, zero-width chars, folds long URLs to `[link]`/`[链接]`, and wraps English on word boundaries.
- **Anti-mis-send compose / 防误触写信**: `Enter` inserts newline in body; send via `Tab` → `Send Email` button or `Ctrl+Enter`.
- **Attachments / 附件支持**: List view `[A]`/`[附]` indicator, read view amber bar, one-key download (`E`) to `~/Downloads`.
- **AI / Offline Summary / 一键摘要**: Press `I` for a 3-bullet summary (supports OpenAI-compatible APIs or built-in offline extraction).
- **Quick Reply / 快捷回复模板**: Press `T` in read view for instant bilingual quick replies.
- **Background poll & chime / 低频轮询与提示音**: Optional 5-min silent check with gentle speaker chime on new mail.
- **Built-in presets / 内置邮箱预设**: QQ, 163, 126, Sina (`sina.com`/`sina.cn`), Sina VIP, Gmail, Outlook, iCloud, Custom.

## Screenshots / 界面预览

<p align="center">
  <img src="screenshots/01_inbox.png" width="240" alt="Inbox">
  <img src="screenshots/02_read_otp.png" width="240" alt="OTP Reader">
  <img src="screenshots/03_summary.png" width="240" alt="AI Summary">
  <img src="screenshots/04_compose.png" width="240" alt="Compose">
  <img src="screenshots/05_settings.png" width="240" alt="Settings">
</p>

## Controls / 按键速查

| View | Key | Action |
| :--- | :--- | :--- |
| Inbox | `J`/`K` or `Fn+F/X` | Move selection |
| Inbox | `Enter` | Open email |
| Inbox | `Tab` | Switch account |
| Inbox | `G` / `/` | Live keyword search |
| Inbox | `1` / `2` | All / Unread only |
| Inbox | `R` | Incremental sync |
| Inbox | `A` | Compose new email |
| Inbox | `M` | Toggle read/unread |
| Inbox | `D` ×2 | Safe delete (`UID EXPUNGE`) |
| Inbox | `S` | Settings & Web Setup |
| Read | `J`/`K` · `Space`/`B` | Scroll 2 lines · full page |
| Read | `I` | AI / Offline 3-line summary |
| Read | `T` | Quick reply templates |
| Read | `A` | Reply |
| Read | `E` | Download attachments to `~/Downloads` |
| Compose | `Tab` | Cycle To / Subject / Body / Send button |
| Compose | `Enter` / `Ctrl+Enter` | Newline (in Body) / Send |
| Settings | `W` · `N` · `P` · `L` | Web Setup · Next Acct · Auto-poll · 中/EN |

## Install / 安装

```bash
sudo dpkg -i zeromail_2.2.0_arm64.deb
```

All package files are installed under `/opt/zeromail/`. User configuration and cache stay in `~/.config/zeromail/`.

## License

MIT License © 2026 [wwhebian-sudo](https://github.com/wwhebian-sudo)

---

## More CardputerZero Apps by Hebian / 更多作品

- [ZeroXiaoZhi](https://github.com/wwhebian-sudo/ZeroXiaoZhi) · [ZeroStock](https://github.com/wwhebian-sudo/ZeroStock) · [ZeroCal](https://github.com/wwhebian-sudo/ZeroCal) · [ZeroNet](https://github.com/wwhebian-sudo/ZeroNet) · [ZeroConsole](https://github.com/wwhebian-sudo/ZeroConsole) · [ZeroReview](https://github.com/wwhebian-sudo/ZeroReview)
- Full index / 全部项目索引：https://github.com/wwhebian-sudo
