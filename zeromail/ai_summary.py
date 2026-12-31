"""AI email summary (OpenAI-compatible API) with smart offline heuristic fallback."""

from __future__ import annotations

import json
import re
import urllib.request
from typing import Tuple

_SENT_SPLIT = re.compile(r"[。！？!?;\n]+")


def _offline_summary(subject: str, body: str, lang: str = "zh") -> str:
    clean = re.sub(r"\s+", " ", body or "").strip()
    if not clean:
        return "（正文为空）" if lang != "en" else "(Empty body)"
    parts = [p.strip() for p in _SENT_SPLIT.split(body or "") if len(p.strip()) >= 6]
    # Deduplicate & skip boilerplate
    seen = set()
    picked = []
    for p in parts:
        pl = p.lower()
        if pl.startswith("http") or pl in seen:
            continue
        if any(skip in pl for skip in ("unsubscribe", "退订", "系统自动发送", "do not reply")):
            continue
        seen.add(pl)
        picked.append(p[:64] + ("…" if len(p) > 64 else ""))
        if len(picked) >= 3:
            break
    if not picked:
        picked = [clean[:90] + ("…" if len(clean) > 90 else "")]
    return "\n".join(f"• {x}" for x in picked)


def summarize_email(
    subject: str,
    body: str,
    api_url: str = "",
    api_key: str = "",
    model: str = "gpt-4o-mini",
    lang: str = "zh",
) -> Tuple[str, str]:
    """Return (summary_text, mode_label)."""
    if not api_url or not api_key:
        label = "Offline Summary" if lang == "en" else "离线要点摘要"
        return _offline_summary(subject, body, lang), label

    url = api_url.rstrip("/")
    if not url.endswith("/chat/completions"):
        url += "/chat/completions"
    prompt = (
        f"Summarize this email in 3 concise bullet points in {'English' if lang == 'en' else 'Simplified Chinese'}:\n"
        f"Subject: {subject}\nBody: {(body or '')[:2500]}"
    )
    payload = {
        "model": model or "gpt-4o-mini",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "max_tokens": 220,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=18) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        txt = data["choices"][0]["message"]["content"].strip()
        label = "AI Summary" if lang == "en" else "AI 摘要"
        return txt, label
    except Exception as e:
        label = "Offline (AI failed)" if lang == "en" else "离线摘要(API失败)"
        return _offline_summary(subject, body, lang) + f"\n\n({str(e)[:40]})", label
