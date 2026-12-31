"""Non-blocking evdev keyboard reader for CardputerZero (tca8418_keypad_m5stack)."""

from __future__ import annotations

import select
from typing import List, Optional, Tuple

try:
    import evdev
    from evdev import ecodes
except ImportError:
    evdev = None  # type: ignore
    ecodes = None  # type: ignore

NAV_KEY_MAP = {
    # Hardware arrows (Fn + F/X/Z/C)
    "KEY_LEFT": "LEFT",
    "KEY_RIGHT": "RIGHT",
    "KEY_UP": "UP",
    "KEY_DOWN": "DOWN",
    # Bare 46-key arrow legends
    "KEY_Z": "LEFT",
    "KEY_C": "RIGHT",
    "KEY_F": "UP",
    "KEY_X": "DOWN",
    # Vim arrows
    "KEY_H": "LEFT",
    "KEY_L": "RIGHT",
    "KEY_K": "UP",
    "KEY_J": "DOWN",
    # Controls
    "KEY_ENTER": "ENTER",
    "KEY_KPENTER": "ENTER",
    "KEY_SPACE": "SPACE",
    "KEY_ESC": "ESC",
    "KEY_BACKSPACE": "BACK",
    "KEY_TAB": "TAB",
    # Single-key shortcuts
    "KEY_R": "r",
    "KEY_A": "a",
    "KEY_D": "d",
    "KEY_M": "m",
    "KEY_T": "t",
    "KEY_E": "e",
    "KEY_I": "i",
    "KEY_B": "b",
    "KEY_N": "n",
    "KEY_P": "p",
    "KEY_G": "g",
    "KEY_SLASH": "g",
    "KEY_S": "s",
    "KEY_W": "w",
    "KEY_Q": "q",
    "KEY_1": "1",
    "KEY_2": "2",
    "KEY_3": "3",
    "KEY_4": "4",
}

CHAR_MAP = {
    "KEY_A": "a", "KEY_B": "b", "KEY_C": "c", "KEY_D": "d", "KEY_E": "e",
    "KEY_F": "f", "KEY_G": "g", "KEY_H": "h", "KEY_I": "i", "KEY_J": "j",
    "KEY_K": "k", "KEY_L": "l", "KEY_M": "m", "KEY_N": "n", "KEY_O": "o",
    "KEY_P": "p", "KEY_Q": "q", "KEY_R": "r", "KEY_S": "s", "KEY_T": "t",
    "KEY_U": "u", "KEY_V": "v", "KEY_W": "w", "KEY_X": "x", "KEY_Y": "y",
    "KEY_Z": "z",
    "KEY_0": "0", "KEY_1": "1", "KEY_2": "2", "KEY_3": "3", "KEY_4": "4",
    "KEY_5": "5", "KEY_6": "6", "KEY_7": "7", "KEY_8": "8", "KEY_9": "9",
    "KEY_DOT": ".", "KEY_KPDOT": ".", "KEY_HIRAGANA": ".",
    "KEY_COMMA": ",", "KEY_SLASH": "/",
    "KEY_MINUS": "-", "KEY_KPMINUS": "-",
    "KEY_KPPLUS": "+", "KEY_KPASTERISK": "*",
    "KEY_SPACE": " ",
}

SHIFT_SPECIAL = {
    "KEY_2": "@",
    "KEY_MINUS": "_",
    "KEY_DOT": ">",
    "KEY_COMMA": "<",
    "KEY_SLASH": "?",
    "KEY_1": "!",
    "KEY_KPPLUS": "=",
}


class EvdevReader:
    def __init__(self, device_path: str = "/dev/input/cardputer-zero-internal", grab: bool = True) -> None:
        self.device_path = device_path
        self.dev: Optional["evdev.InputDevice"] = None
        self._grabbed = False
        self._shift = False
        self.ctrl = False
        if evdev is not None:
            try:
                self.dev = evdev.InputDevice(device_path)
            except Exception:
                for path in evdev.list_devices():
                    try:
                        d = evdev.InputDevice(path)
                        if "tca8418" in d.name.lower():
                            self.dev = d
                            break
                    except Exception:
                        continue
            if self.dev is not None and grab:
                try:
                    self.dev.grab()
                    self._grabbed = True
                except Exception:
                    pass

    def poll_events(self, timeout: float = 0.1) -> List[Tuple[str, str, int]]:
        """Return list of (code_name, mapped_nav_key, value). value: 1=down, 2=repeat, 0=up."""
        if self.dev is None:
            return []
        out: List[Tuple[str, str, int]] = []
        try:
            r, _, _ = select.select([self.dev.fd], [], [], timeout)
            if not r:
                return []
            for ev in self.dev.read():
                if ev.type != ecodes.EV_KEY or ev.value not in (0, 1, 2):
                    continue
                code_name = ecodes.KEY.get(ev.code, "")
                if isinstance(code_name, list):
                    code_name = code_name[0]
                if code_name in ("KEY_LEFTSHIFT", "KEY_RIGHTSHIFT"):
                    self._shift = ev.value != 0
                    continue
                if code_name in ("KEY_LEFTCTRL", "KEY_RIGHTCTRL"):
                    self.ctrl = ev.value != 0
                    continue
                out.append((code_name, NAV_KEY_MAP.get(code_name, ""), ev.value))
        except Exception:
            pass
        return out

    def code_to_char(self, code_name: str) -> str:
        if self._shift and code_name in SHIFT_SPECIAL:
            return SHIFT_SPECIAL[code_name]
        ch = CHAR_MAP.get(code_name, "")
        if self._shift and len(ch) == 1 and ch.isalpha():
            return ch.upper()
        return ch

    def close(self) -> None:
        if self.dev is not None:
            if self._grabbed:
                try:
                    self.dev.ungrab()
                except Exception:
                    pass
                self._grabbed = False
            try:
                self.dev.close()
            except Exception:
                pass
