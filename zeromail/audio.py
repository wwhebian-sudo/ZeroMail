"""Lightweight non-blocking notification chime for new emails."""

from __future__ import annotations

import math
import os
import shutil
import struct
import subprocess
import tempfile
import threading
import wave

_CHIME_PATH = os.path.join(tempfile.gettempdir(), "zeromail_chime.wav")


def _ensure_chime_wav() -> str:
    if os.path.exists(_CHIME_PATH) and os.path.getsize(_CHIME_PATH) > 100:
        return _CHIME_PATH
    sr = 16000
    notes = [(880.0, 0.09), (1174.66, 0.14)]  # Soft A5 -> D6 chime
    frames = bytearray()
    for freq, dur in notes:
        n = int(sr * dur)
        for i in range(n):
            t = i / sr
            env = math.sin(math.pi * min(1.0, i / max(1, n))) ** 0.7
            val = int(12000 * env * math.sin(2.0 * math.pi * freq * t))
            frames.extend(struct.pack("<h", val))
    try:
        with wave.open(_CHIME_PATH, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(bytes(frames))
    except Exception:
        return ""
    return _CHIME_PATH


def play_new_mail_chime() -> None:
    def _worker() -> None:
        wav = _ensure_chime_wav()
        aplay = shutil.which("aplay")
        if wav and aplay:
            try:
                subprocess.run(
                    [aplay, "-q", wav],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                )
            except Exception:
                pass

    threading.Thread(target=_worker, daemon=True).start()
