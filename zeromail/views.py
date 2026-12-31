"""320x170 PIL views for ZeroMail v2.0 (bilingual, safe wrap, anti-mis-send, AI summary)."""

from __future__ import annotations

from typing import List

from PIL import Image, ImageDraw

from .config import MailConfig
from .gfx import (
    ACCENT,
    ACCENT_SOFT,
    AMBER,
    BG,
    BORDER,
    CYAN,
    DIM,
    DIVIDER,
    GREEN,
    HEIGHT,
    MUTED,
    PANEL,
    RED,
    ROW_ALT,
    ROW_SEL,
    TEXT,
    TEXT_SOFT,
    WIDTH,
    draw_footer,
    draw_header,
    get_font,
    new_canvas,
    text_width,
    truncate,
    wrap_text,
)
from .i18n import quick_replies, tr
from .mail_client import clean_display_text
from .store import MailItem, extract_otp


def render_inbox(
    messages: List[MailItem],
    selected: int,
    cfg: MailConfig,
    status: str = "",
    confirm_del: bool = False,
    unread_only: bool = False,
    search_query: str = "",
    searching: bool = False,
) -> Image.Image:
    lang = cfg.lang
    img, draw = new_canvas()
    unread_cnt = sum(1 for m in messages if m.unread)
    if search_query and not searching:
        badge = tr(lang, "badge_search")
        badge_color = CYAN
    elif unread_only:
        badge = tr(lang, "badge_unread_only")
        badge_color = CYAN
    else:
        badge = tr(lang, "badge_unread_cnt", n=unread_cnt)
        badge_color = ACCENT if unread_cnt > 0 else GREEN

    title = cfg.account_label()
    if len(cfg.accounts) > 1:
        title = f"{title} ({cfg.active_account + 1}/{len(cfg.accounts)})"
    right = status if status else f"{unread_cnt}/{len(messages)}"
    draw_header(draw, title, right=right, badge=badge, badge_color=badge_color)

    top = 20
    if searching or search_query:
        draw.rectangle([0, 20, WIDTH - 1, 36], fill=PANEL)
        draw.line([0, 36, WIDTH - 1, 36], fill=ACCENT if searching else BORDER, width=1)
        f_q = get_font(10)
        cursor = "_" if searching else ""
        lbl = tr(lang, "search_prefix")
        draw.text((6, 22), f"{lbl}: {truncate(draw, search_query + cursor, f_q, WIDTH - 54)}", fill=TEXT, font=f_q)
        top = 37

    bottom = HEIGHT - 16
    row_h = 26
    visible = max(1, (bottom - top) // row_h)

    if not messages:
        f = get_font(11)
        if search_query:
            msg = tr(lang, "empty_search", q=search_query)
            sub = tr(lang, "empty_search_sub")
        elif unread_only:
            msg = tr(lang, "empty_unread")
            sub = tr(lang, "empty_unread_sub")
        else:
            msg = tr(lang, "empty_inbox") if cfg.is_configured() else tr(lang, "acct_none")
            sub = tr(lang, "empty_inbox_sub")
        t_show = truncate(draw, msg, f, WIDTH - 20)
        tw = text_width(draw, t_show, f)
        draw.text(((WIDTH - tw) // 2, 72), t_show, fill=MUTED, font=f)
        f2 = get_font(9)
        sw = text_width(draw, sub, f2)
        draw.text(((WIDTH - sw) // 2, 92), sub, fill=DIM, font=f2)
        draw_footer(draw, tr(lang, "empty_foot_search") if searching else tr(lang, "empty_foot"))
        return img

    selected = max(0, min(selected, len(messages) - 1))
    start = max(0, selected - visible // 2)
    start = min(start, max(0, len(messages) - visible))

    f_sender = get_font(10)
    f_subj = get_font(10)
    f_date = get_font(9)

    for i in range(visible):
        idx = start + i
        if idx >= len(messages):
            break
        m = messages[idx]
        y = top + i * row_h
        is_sel = idx == selected
        bg = ROW_SEL if is_sel else (ROW_ALT if i % 2 == 1 else BG)
        draw.rectangle([0, y, WIDTH - 1, y + row_h - 1], fill=bg)
        if is_sel:
            draw.rectangle([0, y, 2, y + row_h - 1], fill=RED if confirm_del else ACCENT)
        draw.line([0, y + row_h - 1, WIDTH - 1, y + row_h - 1], fill=DIVIDER, width=1)

        dot_x = 8
        dot_y = y + 8
        if m.unread:
            draw.ellipse([dot_x, dot_y, dot_x + 5, dot_y + 5], fill=ACCENT_SOFT)
        else:
            draw.ellipse([dot_x + 1, dot_y + 1, dot_x + 4, dot_y + 4], outline=DIM, width=1)

        dt_w = text_width(draw, m.date_str, f_date)
        draw.text((WIDTH - 6 - dt_w, y + 2), m.date_str, fill=MUTED, font=f_date)

        # Optional OTP badge in list view so verification emails stand out immediately
        otp_val = extract_otp(m.subject, m.body)
        right_reserved = dt_w + 10
        if otp_val:
            otp_tag = "OTP" if lang == "en" else "码"
            otw = text_width(draw, otp_tag, f_date) + 6
            ox = WIDTH - 6 - dt_w - 4 - otw
            draw.rounded_rectangle([ox, y + 2, ox + otw, y + 12], radius=2, fill=(13, 46, 36), outline=GREEN, width=1)
            draw.text((ox + 3, y + 1), otp_tag, fill=(167, 243, 208), font=f_date)
            right_reserved += otw + 5

        att_tag = tr(lang, "att_tag") if m.attachments else ""
        sender_max = WIDTH - 20 - right_reserved
        s_color = TEXT if m.unread else TEXT_SOFT
        draw.text((18, y + 1), truncate(draw, m.sender + att_tag, f_sender, sender_max), fill=s_color, font=f_sender)

        subj_color = TEXT_SOFT if m.unread else MUTED
        draw.text((18, y + 12), truncate(draw, m.subject, f_subj, WIDTH - 28), fill=subj_color, font=f_subj)

    if len(messages) > visible:
        bar_h = bottom - top
        thumb_h = max(14, int(bar_h * visible / len(messages)))
        thumb_y = top + int((bar_h - thumb_h) * start / max(1, len(messages) - visible))
        draw.rectangle([WIDTH - 2, top, WIDTH - 1, bottom], fill=DIVIDER)
        draw.rectangle([WIDTH - 2, thumb_y, WIDTH - 1, thumb_y + thumb_h], fill=MUTED)

    if searching:
        draw_footer(draw, tr(lang, "foot_search"))
    elif confirm_del:
        draw_footer(draw, tr(lang, "foot_confirm_del"))
    else:
        draw_footer(draw, tr(lang, "foot_inbox"))
    return img


def render_read(
    item: MailItem,
    scroll: int,
    status: str = "",
    show_quick: bool = False,
    quick_idx: int = 0,
    lang: str = "zh",
    show_summary: bool = False,
    summary_text: str = "",
    summary_title: str = "",
) -> tuple[Image.Image, int, int]:
    """Returns (image, max_scroll, visible_lines)."""
    img, draw = new_canvas()

    otp = extract_otp(item.subject, item.body)
    has_att = bool(item.attachments)

    top = 60 if otp else 39
    bottom = HEIGHT - (31 if has_att else 16)

    cleaned_body = clean_display_text(item.body or "", lang=lang)
    f_body = get_font(10)
    line_h = 14
    visible = max(1, (bottom - top) // line_h)
    # Tighter right margin (WIDTH - 22) prevents any clipping against scrollbar
    lines = wrap_text(draw, cleaned_body or tr(lang, "empty_body"), f_body, WIDTH - 22)
    max_scroll = max(0, len(lines) - visible)
    scroll = max(0, min(scroll, max_scroll))
    cur_page = (scroll // visible) + 1
    total_pages = max(1, (len(lines) + visible - 1) // visible)
    hdr_right = status or (f"{cur_page}/{total_pages}" if total_pages > 1 else item.date_str)

    draw_header(draw, truncate(draw, item.subject, get_font(11), 232), right=hdr_right)

    draw.rectangle([0, 20, WIDTH - 1, 35], fill=PANEL)
    draw.line([0, 35, WIDTH - 1, 35], fill=BORDER, width=1)
    f_meta = get_font(9)
    s_lbl = tr(lang, "sender_lbl")
    meta = f"{s_lbl}: {item.sender}" + (
        f" <{item.sender_addr}>" if item.sender_addr and item.sender_addr != item.sender else ""
    )
    draw.text((6, 22), truncate(draw, meta, f_meta, WIDTH - 14), fill=CYAN, font=f_meta)

    if otp:
        draw.rounded_rectangle([6, 38, WIDTH - 6, 57], radius=4, fill=(13, 46, 36), outline=GREEN, width=1)
        f_otp_lbl = get_font(9)
        f_otp = get_font(12)
        draw.text((12, 42), tr(lang, "otp_lbl"), fill=(167, 243, 208), font=f_otp_lbl)
        otp_w = text_width(draw, otp, f_otp)
        draw.text((WIDTH - 14 - otp_w, 39), otp, fill=(254, 240, 138), font=f_otp)

    for i in range(visible):
        idx = scroll + i
        if idx >= len(lines):
            break
        draw.text((6, top + i * line_h), lines[idx], fill=TEXT, font=f_body)

    if len(lines) > visible:
        bar_h = bottom - top
        thumb_h = max(12, int(bar_h * visible / len(lines)))
        thumb_y = top + int((bar_h - thumb_h) * scroll / max(1, max_scroll))
        draw.rectangle([WIDTH - 3, top, WIDTH - 2, bottom], fill=DIVIDER)
        draw.rectangle([WIDTH - 3, thumb_y, WIDTH - 2, thumb_y + thumb_h], fill=ACCENT_SOFT)

    if has_att:
        draw.rectangle([0, HEIGHT - 30, WIDTH - 1, HEIGHT - 16], fill=(22, 30, 44))
        draw.line([0, HEIGHT - 30, WIDTH - 1, HEIGHT - 30], fill=BORDER, width=1)
        att_txt = tr(lang, "att_bar", n=len(item.attachments), items=", ".join(item.attachments))
        draw.text((6, HEIGHT - 28), truncate(draw, att_txt, get_font(9), WIDTH - 12), fill=AMBER, font=get_font(9))

    if show_summary:
        _draw_summary_modal(draw, summary_title or "AI", summary_text or tr(lang, "summary_loading"))
        draw_footer(draw, tr(lang, "foot_summary"))
    elif show_quick:
        _draw_quick_reply_modal(draw, quick_idx, lang)
        draw_footer(draw, tr(lang, "foot_quick"))
    else:
        draw_footer(draw, tr(lang, "foot_read_att" if has_att else "foot_read"))
    return img, max_scroll, visible


def _draw_quick_reply_modal(draw: ImageDraw.ImageDraw, quick_idx: int, lang: str = "zh") -> None:
    x0, y0, x1, y1 = 22, 28, WIDTH - 22, HEIGHT - 22
    draw.rounded_rectangle([x0, y0, x1, y1], radius=6, fill=(17, 24, 39), outline=ACCENT, width=1)
    f_t = get_font(10)
    draw.text((x0 + 8, y0 + 5), tr(lang, "quick_title"), fill=ACCENT_SOFT, font=f_t)
    draw.line([x0 + 1, y0 + 20, x1 - 1, y0 + 20], fill=BORDER, width=1)
    f_opt = get_font(10)
    row_h = 18
    replies = quick_replies(lang)
    for i, text in enumerate(replies):
        ry = y0 + 24 + i * row_h
        if ry + row_h > y1 - 2:
            break
        if i == quick_idx:
            draw.rectangle([x0 + 4, ry, x1 - 4, ry + row_h - 2], fill=ROW_SEL)
        draw.text(
            (x0 + 10, ry + 2),
            truncate(draw, text, f_opt, x1 - x0 - 20),
            fill=TEXT if i == quick_idx else TEXT_SOFT,
            font=f_opt,
        )


def _draw_summary_modal(draw: ImageDraw.ImageDraw, title: str, text: str) -> None:
    x0, y0, x1, y1 = 14, 24, WIDTH - 14, HEIGHT - 20
    draw.rounded_rectangle([x0, y0, x1, y1], radius=6, fill=(14, 22, 34), outline=CYAN, width=1)
    f_t = get_font(10)
    draw.text((x0 + 8, y0 + 4), truncate(draw, title, f_t, x1 - x0 - 16), fill=CYAN, font=f_t)
    draw.line([x0 + 1, y0 + 19, x1 - 1, y0 + 19], fill=BORDER, width=1)
    f_b = get_font(10)
    lines = wrap_text(draw, text, f_b, x1 - x0 - 16)
    for i, ln in enumerate(lines[:7]):
        draw.text((x0 + 8, y0 + 24 + i * 14), ln, fill=TEXT, font=f_b)


def render_compose(
    to_addr: str,
    subject: str,
    body: str,
    field_idx: int,
    status: str = "",
    lang: str = "zh",
) -> Image.Image:
    """field_idx: 0=To, 1=Subject, 2=Body (Enter inserts newline), 3=Send button."""
    img, draw = new_canvas()
    draw_header(draw, tr(lang, "compose_title"), right=status or tr(lang, "compose_right"))
    f_lbl = get_font(9)
    f_val = get_font(10)

    def box(y: int, h: int, label: str, val: str, active: bool, multiline: bool = False) -> None:
        draw.text((6, y), label, fill=ACCENT_SOFT if active else MUTED, font=f_lbl)
        bx0, by0, bx1, by1 = 44 if not multiline else 6, y + (0 if not multiline else 14), WIDTH - 6, y + h
        draw.rounded_rectangle([bx0, by0, bx1, by1], radius=3, fill=PANEL, outline=ACCENT if active else BORDER, width=1)
        cursor = "_" if active else ""
        if not multiline:
            draw.text((bx0 + 4, by0 + 2), truncate(draw, val + cursor, f_val, bx1 - bx0 - 8), fill=TEXT, font=f_val)
        else:
            lines = wrap_text(draw, val + cursor, f_val, bx1 - bx0 - 8)
            show = lines[-4:]
            for i, ln in enumerate(show):
                draw.text((bx0 + 4, by0 + 3 + i * 12), ln, fill=TEXT, font=f_val)

    box(24, 16, tr(lang, "compose_to"), to_addr, field_idx == 0)
    box(44, 16, tr(lang, "compose_subj"), subject, field_idx == 1)
    box(63, 66, tr(lang, "compose_body"), body, field_idx == 2, multiline=True)

    # Anti-mis-send explicit Send button (field_idx == 3)
    btn_active = field_idx == 3
    bx0, by0, bx1, by1 = WIDTH - 94, 133, WIDTH - 6, 150
    draw.rounded_rectangle(
        [bx0, by0, bx1, by1],
        radius=4,
        fill=ACCENT if btn_active else PANEL,
        outline=ACCENT_SOFT if btn_active else BORDER,
        width=1,
    )
    bt = tr(lang, "compose_send_btn")
    btw = text_width(draw, bt, f_lbl)
    draw.text((bx0 + (bx1 - bx0 - btw) // 2, by0 + 3), bt, fill=TEXT if btn_active else TEXT_SOFT, font=f_lbl)

    draw_footer(draw, tr(lang, "foot_compose"))
    return img


def render_settings(
    cfg: MailConfig,
    web_running: bool,
    web_url: str,
    status: str = "",
) -> Image.Image:
    lang = cfg.lang
    img, draw = new_canvas()
    badge = tr(lang, "badge_real")
    draw_header(draw, tr(lang, "settings_title"), right=status, badge=badge, badge_color=GREEN)

    f_l = get_font(10)
    f_s = get_font(9)
    y = 26

    draw.rounded_rectangle([6, y, WIDTH - 6, y + 48], radius=5, fill=PANEL, outline=BORDER, width=1)
    acct = cfg.email if cfg.email else tr(lang, "acct_none")
    tot = max(1, len(cfg.accounts))
    idx = (cfg.active_account + 1) if cfg.accounts else 1
    draw.text((12, y + 5), tr(lang, "acct_lbl", idx=idx, tot=tot, acct=truncate(draw, acct, f_l, 178)), fill=TEXT, font=f_l)

    lb = tr(lang, "lang_badge")
    lbw = text_width(draw, lb, f_s) + 8
    draw.rounded_rectangle([WIDTH - 12 - lbw, y + 5, WIDTH - 12, y + 18], radius=3, fill=ROW_SEL, outline=ACCENT, width=1)
    draw.text((WIDTH - 8 - lbw, y + 5), lb, fill=ACCENT_SOFT, font=f_s)

    poll_s = tr(lang, "poll_on" if cfg.auto_poll else "poll_off")
    mode_txt = tr(lang, "mode_real", host=cfg.imap_host, port=cfg.imap_port, poll=poll_s) if cfg.email else tr(lang, "empty_inbox_sub")
    draw.text((12, y + 21), truncate(draw, mode_txt, f_s, WIDTH - 26), fill=MUTED, font=f_s)
    pw_txt = tr(lang, "pw_ok" if cfg.password else "pw_no")
    ai_tag = "  |  AI: API" if (cfg.ai_api_url and cfg.ai_api_key) else "  |  AI: Offline"
    draw.text((12, y + 34), pw_txt + ai_tag, fill=GREEN if cfg.password else AMBER, font=f_s)

    y2 = 81
    draw.rounded_rectangle([6, y2, WIDTH - 6, y2 + 62], radius=5, fill=PANEL, outline=ACCENT if web_running else BORDER, width=1)
    draw.text((12, y2 + 5), tr(lang, "web_title"), fill=ACCENT_SOFT, font=f_l)
    if web_running:
        draw.text((12, y2 + 22), tr(lang, "web_on", url=web_url), fill=GREEN, font=f_l)
        draw.text((12, y2 + 39), truncate(draw, tr(lang, "web_on_sub"), f_s, WIDTH - 26), fill=TEXT_SOFT, font=f_s)
    else:
        draw.text((12, y2 + 22), tr(lang, "web_off"), fill=TEXT_SOFT, font=f_l)
        draw.text((12, y2 + 39), truncate(draw, tr(lang, "web_off_sub", port=cfg.web_port), f_s, WIDTH - 26), fill=MUTED, font=f_s)

    draw_footer(draw, tr(lang, "foot_settings"))
    return img
