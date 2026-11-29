"""Keycode-Decoder für Vial/QMK.

Versteht Legacy-Namen (``KC_BSPACE``, ``KC_SCOLON`` …), aktuelle QMK-Namen und
Kurzformen (``KC_BSPC``), Vial-Syntax (``LT3(KC_ENTER)``, ``M7``) sowie alle
gängigen Wrapper. Ergebnis ist ein kleiner, unveränderlicher Syntaxbaum
(:class:`Action`). Unbekanntes wird als :class:`Unknown` zurückgegeben, nie verschluckt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

# ---------------------------------------------------------------------------
# Basis-Keycodes (HID-Usage-Page 0x07 + QMK-Erweiterungen bis 0xFF)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BasicDef:
    name: str  # kanonischer, aktueller QMK-Name
    code: int
    category: str  # letter, digit, symbol, whitespace, edit, nav, function, lock, modifier,
    # keypad, media, system, mouse, hid_edit, intl, misc
    label: str  # kurze Anzeige
    xkb: str | None = None  # xkb-Tastenname für die Host-Auflösung (nur druckbare Tasten)
    aliases: tuple[str, ...] = ()


_LETTER_XKB = dict(
    A="AC01",
    B="AB05",
    C="AB03",
    D="AC03",
    E="AD03",
    F="AC04",
    G="AC05",
    H="AC06",
    I="AD08",
    J="AC07",
    K="AC08",
    L="AC09",
    M="AB07",
    N="AB06",
    O="AD09",
    P="AD10",
    Q="AD01",
    R="AD04",
    S="AC02",
    T="AD05",
    U="AD07",
    V="AB04",
    W="AD02",
    X="AB02",
    Y="AD06",
    Z="AB01",
)


def _build_basic() -> list[BasicDef]:
    d: list[BasicDef] = []
    for i, ch in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
        d.append(BasicDef(f"KC_{ch}", 0x04 + i, "letter", ch.lower(), _LETTER_XKB[ch]))
    for i, ch in enumerate("1234567890"):
        d.append(BasicDef(f"KC_{ch}", 0x1E + i, "digit", ch, f"AE{i + 1:02d}"))
    B = BasicDef
    d += [
        B("KC_ENTER", 0x28, "whitespace", "Enter", None, ("KC_ENT",)),
        B("KC_ESCAPE", 0x29, "edit", "Esc", None, ("KC_ESC",)),
        B("KC_BACKSPACE", 0x2A, "edit", "Bksp", None, ("KC_BSPACE", "KC_BSPC")),
        B("KC_TAB", 0x2B, "whitespace", "Tab", None),
        B("KC_SPACE", 0x2C, "whitespace", "Space", "SPCE", ("KC_SPC",)),
        B("KC_MINUS", 0x2D, "symbol", "-", "AE11", ("KC_MINS",)),
        B("KC_EQUAL", 0x2E, "symbol", "=", "AE12", ("KC_EQL",)),
        B("KC_LEFT_BRACKET", 0x2F, "symbol", "[", "AD11", ("KC_LBRACKET", "KC_LBRC")),
        B("KC_RIGHT_BRACKET", 0x30, "symbol", "]", "AD12", ("KC_RBRACKET", "KC_RBRC")),
        B("KC_BACKSLASH", 0x31, "symbol", "\\", "BKSL", ("KC_BSLASH", "KC_BSLS")),
        B("KC_NONUS_HASH", 0x32, "symbol", "#~", "BKSL", ("KC_NUHS",)),
        B("KC_SEMICOLON", 0x33, "symbol", ";", "AC10", ("KC_SCOLON", "KC_SCLN")),
        B("KC_QUOTE", 0x34, "symbol", "'", "AC11", ("KC_QUOT",)),
        B("KC_GRAVE", 0x35, "symbol", "`", "TLDE", ("KC_GRV", "KC_ZKHK")),
        B("KC_COMMA", 0x36, "symbol", ",", "AB08", ("KC_COMM",)),
        B("KC_DOT", 0x37, "symbol", ".", "AB09"),
        B("KC_SLASH", 0x38, "symbol", "/", "AB10", ("KC_SLSH",)),
        B("KC_CAPS_LOCK", 0x39, "lock", "Caps", None, ("KC_CAPSLOCK", "KC_CAPS", "KC_CLCK")),
    ]
    for i in range(12):
        d.append(BasicDef(f"KC_F{i + 1}", 0x3A + i, "function", f"F{i + 1}"))
    d += [
        B("KC_PRINT_SCREEN", 0x46, "system", "PrtSc", None, ("KC_PSCREEN", "KC_PSCR")),
        B("KC_SCROLL_LOCK", 0x47, "lock", "ScrLk", None, ("KC_SCROLLLOCK", "KC_SCRL", "KC_BRMD")),
        B("KC_PAUSE", 0x48, "system", "Pause", None, ("KC_PAUS", "KC_BRK", "KC_BRMU")),
        B("KC_INSERT", 0x49, "edit", "Ins", None, ("KC_INS",)),
        B("KC_HOME", 0x4A, "nav", "Home", None),
        B("KC_PAGE_UP", 0x4B, "nav", "PgUp", None, ("KC_PGUP",)),
        B("KC_DELETE", 0x4C, "edit", "Del", None, ("KC_DEL",)),
        B("KC_END", 0x4D, "nav", "End", None),
        B("KC_PAGE_DOWN", 0x4E, "nav", "PgDn", None, ("KC_PGDOWN", "KC_PGDN")),
        B("KC_RIGHT", 0x4F, "nav", "→", None, ("KC_RGHT",)),
        B("KC_LEFT", 0x50, "nav", "←", None),
        B("KC_DOWN", 0x51, "nav", "↓", None),
        B("KC_UP", 0x52, "nav", "↑", None),
        B("KC_NUM_LOCK", 0x53, "lock", "NumLk", None, ("KC_NUMLOCK", "KC_NUM", "KC_NLCK")),
        B("KC_KP_SLASH", 0x54, "keypad", "KP/", "KPDV", ("KC_PSLS",)),
        B("KC_KP_ASTERISK", 0x55, "keypad", "KP*", "KPMU", ("KC_PAST",)),
        B("KC_KP_MINUS", 0x56, "keypad", "KP-", "KPSU", ("KC_PMNS",)),
        B("KC_KP_PLUS", 0x57, "keypad", "KP+", "KPAD", ("KC_PPLS",)),
        B("KC_KP_ENTER", 0x58, "keypad", "KPEnt", None, ("KC_PENT",)),
    ]
    for i in range(9):
        d.append(
            BasicDef(
                f"KC_KP_{i + 1}", 0x59 + i, "keypad", f"KP{i + 1}", f"KP{i + 1}", (f"KC_P{i + 1}",)
            )
        )
    d += [
        B("KC_KP_0", 0x62, "keypad", "KP0", "KP0", ("KC_P0",)),
        B("KC_KP_DOT", 0x63, "keypad", "KP.", "KPDL", ("KC_PDOT",)),
        B("KC_NONUS_BACKSLASH", 0x64, "symbol", "<>", "LSGT", ("KC_NUBS",)),
        B("KC_APPLICATION", 0x65, "system", "Menu", None, ("KC_APP",)),
        B("KC_KB_POWER", 0x66, "system", "Power", None, ("KC_POWER",)),
        B("KC_KP_EQUAL", 0x67, "keypad", "KP=", "KPEQ", ("KC_PEQL",)),
    ]
    for i in range(12):
        d.append(BasicDef(f"KC_F{i + 13}", 0x68 + i, "function", f"F{i + 13}"))
    d += [
        B("KC_EXECUTE", 0x74, "hid_edit", "Exec", None, ("KC_EXEC",)),
        B("KC_HELP", 0x75, "hid_edit", "Help", None),
        B("KC_MENU", 0x76, "hid_edit", "HIDMenu", None),
        B("KC_SELECT", 0x77, "hid_edit", "Select", None, ("KC_SLCT",)),
        B("KC_STOP", 0x78, "hid_edit", "Stop", None),
        B("KC_AGAIN", 0x79, "hid_edit", "Again", None, ("KC_AGIN",)),
        B("KC_UNDO", 0x7A, "hid_edit", "Undo", None),
        B("KC_CUT", 0x7B, "hid_edit", "Cut", None),
        B("KC_COPY", 0x7C, "hid_edit", "Copy", None),
        B("KC_PASTE", 0x7D, "hid_edit", "Paste", None, ("KC_PSTE",)),
        B("KC_FIND", 0x7E, "hid_edit", "Find", None),
        B("KC_KB_MUTE", 0x7F, "media", "KbMute", None, ("KC__MUTE",)),
        B("KC_KB_VOLUME_UP", 0x80, "media", "KbVol+", None, ("KC__VOLUP",)),
        B("KC_KB_VOLUME_DOWN", 0x81, "media", "KbVol-", None, ("KC__VOLDOWN",)),
        B("KC_LOCKING_CAPS_LOCK", 0x82, "lock", "LCaps", None, ("KC_LCAP",)),
        B("KC_LOCKING_NUM_LOCK", 0x83, "lock", "LNum", None, ("KC_LNUM",)),
        B("KC_LOCKING_SCROLL_LOCK", 0x84, "lock", "LScr", None, ("KC_LSCR",)),
        B("KC_KP_COMMA", 0x85, "keypad", "KP,", None, ("KC_PCMM",)),
        B("KC_KP_EQUAL_AS400", 0x86, "keypad", "KP=", None),
    ]
    for i in range(9):
        d.append(
            BasicDef(
                f"KC_INTERNATIONAL_{i + 1}",
                0x87 + i,
                "intl",
                f"Int{i + 1}",
                None,
                (f"KC_INT{i + 1}", "KC_RO") if i == 0 else (f"KC_INT{i + 1}",),
            )
        )
    for i in range(9):
        d.append(
            BasicDef(
                f"KC_LANGUAGE_{i + 1}",
                0x90 + i,
                "intl",
                f"Lang{i + 1}",
                None,
                (f"KC_LANG{i + 1}", f"KC_LNG{i + 1}"),
            )
        )
    d += [
        B("KC_ALTERNATE_ERASE", 0x99, "misc", "AltErase", None, ("KC_ERAS",)),
        B("KC_SYSTEM_REQUEST", 0x9A, "system", "SysRq", None, ("KC_SYRQ", "KC_SYSREQ")),
        B("KC_CANCEL", 0x9B, "misc", "Cancel", None, ("KC_CNCL",)),
        B("KC_CLEAR", 0x9C, "misc", "Clear", None, ("KC_CLR",)),
        B("KC_PRIOR", 0x9D, "misc", "Prior", None, ("KC_PRIR",)),
        B("KC_RETURN", 0x9E, "misc", "Return", None, ("KC_RETN",)),
        B("KC_SEPARATOR", 0x9F, "misc", "Sep", None, ("KC_SEPR",)),
        B("KC_OUT", 0xA0, "misc", "Out", None),
        B("KC_OPER", 0xA1, "misc", "Oper", None),
        B("KC_CLEAR_AGAIN", 0xA2, "misc", "ClrAgain", None, ("KC_CLAG",)),
        B("KC_CRSEL", 0xA3, "misc", "CrSel", None, ("KC_CRSL",)),
        B("KC_EXSEL", 0xA4, "misc", "ExSel", None, ("KC_EXSL",)),
        B("KC_SYSTEM_POWER", 0xA5, "system", "SysPwr", None, ("KC_PWR",)),
        B("KC_SYSTEM_SLEEP", 0xA6, "system", "Sleep", None, ("KC_SLEP",)),
        B("KC_SYSTEM_WAKE", 0xA7, "system", "Wake", None, ("KC_WAKE",)),
        B("KC_AUDIO_MUTE", 0xA8, "media", "Mute", None, ("KC_MUTE",)),
        B("KC_AUDIO_VOL_UP", 0xA9, "media", "Vol+", None, ("KC_VOLU",)),
        B("KC_AUDIO_VOL_DOWN", 0xAA, "media", "Vol-", None, ("KC_VOLD",)),
        B("KC_MEDIA_NEXT_TRACK", 0xAB, "media", "Next", None, ("KC_MNXT",)),
        B("KC_MEDIA_PREV_TRACK", 0xAC, "media", "Prev", None, ("KC_MPRV",)),
        B("KC_MEDIA_STOP", 0xAD, "media", "Stop", None, ("KC_MSTP",)),
        B("KC_MEDIA_PLAY_PAUSE", 0xAE, "media", "Play", None, ("KC_MPLY",)),
        B("KC_MEDIA_SELECT", 0xAF, "media", "MSel", None, ("KC_MSEL",)),
        B("KC_MEDIA_EJECT", 0xB0, "media", "Eject", None, ("KC_EJCT",)),
        B("KC_MAIL", 0xB1, "media", "Mail", None),
        B("KC_CALCULATOR", 0xB2, "media", "Calc", None, ("KC_CALC",)),
        B("KC_MY_COMPUTER", 0xB3, "media", "MyPC", None, ("KC_MYCM",)),
        B("KC_WWW_SEARCH", 0xB4, "media", "WSearch", None, ("KC_WSCH",)),
        B("KC_WWW_HOME", 0xB5, "media", "WHome", None, ("KC_WHOM",)),
        B("KC_WWW_BACK", 0xB6, "media", "WBack", None, ("KC_WBAK",)),
        B("KC_WWW_FORWARD", 0xB7, "media", "WFwd", None, ("KC_WFWD",)),
        B("KC_WWW_STOP", 0xB8, "media", "WStop", None, ("KC_WSTP",)),
        B("KC_WWW_REFRESH", 0xB9, "media", "WRefr", None, ("KC_WREF",)),
        B("KC_WWW_FAVORITES", 0xBA, "media", "WFav", None, ("KC_WFAV",)),
        B("KC_MEDIA_FAST_FORWARD", 0xBB, "media", "FFwd", None, ("KC_MFFD",)),
        B("KC_MEDIA_REWIND", 0xBC, "media", "Rew", None, ("KC_MRWD",)),
        B("KC_BRIGHTNESS_UP", 0xBD, "media", "Bri+", None, ("KC_BRIU",)),
        B("KC_BRIGHTNESS_DOWN", 0xBE, "media", "Bri-", None, ("KC_BRID",)),
        B("KC_CONTROL_PANEL", 0xBF, "media", "CtlPnl", None, ("KC_CPNL",)),
        B("KC_ASSISTANT", 0xC0, "media", "Assist", None, ("KC_ASST",)),
        B("KC_MISSION_CONTROL", 0xC1, "media", "MCtl", None, ("KC_MCTL",)),
        B("KC_LAUNCHPAD", 0xC2, "media", "LPad", None, ("KC_LPAD",)),
        # Maus (aktuelle QMK-Namen MS_*, ältere KC_MS_* / KC_BTN* / KC_WH_*)
        B("MS_UP", 0xCD, "mouse", "Ms↑", None, ("KC_MS_UP", "KC_MS_U")),
        B("MS_DOWN", 0xCE, "mouse", "Ms↓", None, ("KC_MS_DOWN", "KC_MS_D")),
        B("MS_LEFT", 0xCF, "mouse", "Ms←", None, ("KC_MS_LEFT", "KC_MS_L")),
        B("MS_RGHT", 0xD0, "mouse", "Ms→", None, ("KC_MS_RIGHT", "KC_MS_R", "MS_RIGHT")),
    ]
    for i in range(8):
        d.append(
            BasicDef(
                f"MS_BTN{i + 1}",
                0xD1 + i,
                "mouse",
                f"Btn{i + 1}",
                None,
                (f"KC_MS_BTN{i + 1}", f"KC_BTN{i + 1}"),
            )
        )
    d += [
        B("MS_WHLU", 0xD9, "mouse", "Wh↑", None, ("KC_MS_WH_UP", "KC_WH_U")),
        B("MS_WHLD", 0xDA, "mouse", "Wh↓", None, ("KC_MS_WH_DOWN", "KC_WH_D")),
        B("MS_WHLL", 0xDB, "mouse", "Wh←", None, ("KC_MS_WH_LEFT", "KC_WH_L")),
        B("MS_WHLR", 0xDC, "mouse", "Wh→", None, ("KC_MS_WH_RIGHT", "KC_WH_R")),
        B("MS_ACL0", 0xDD, "mouse", "Acl0", None, ("KC_MS_ACCEL0", "KC_ACL0")),
        B("MS_ACL1", 0xDE, "mouse", "Acl1", None, ("KC_MS_ACCEL1", "KC_ACL1")),
        B("MS_ACL2", 0xDF, "mouse", "Acl2", None, ("KC_MS_ACCEL2", "KC_ACL2")),
        # Modifier
        B("KC_LEFT_CTRL", 0xE0, "modifier", "LCtl", None, ("KC_LCTRL", "KC_LCTL")),
        B("KC_LEFT_SHIFT", 0xE1, "modifier", "LSft", None, ("KC_LSHIFT", "KC_LSFT")),
        B("KC_LEFT_ALT", 0xE2, "modifier", "LAlt", None, ("KC_LALT", "KC_LOPT")),
        B("KC_LEFT_GUI", 0xE3, "modifier", "LGui", None, ("KC_LGUI", "KC_LCMD", "KC_LWIN")),
        B("KC_RIGHT_CTRL", 0xE4, "modifier", "RCtl", None, ("KC_RCTRL", "KC_RCTL")),
        B("KC_RIGHT_SHIFT", 0xE5, "modifier", "RSft", None, ("KC_RSHIFT", "KC_RSFT")),
        B("KC_RIGHT_ALT", 0xE6, "modifier", "RAlt", None, ("KC_RALT", "KC_ROPT", "KC_ALGR")),
        B("KC_RIGHT_GUI", 0xE7, "modifier", "RGui", None, ("KC_RGUI", "KC_RCMD", "KC_RWIN")),
    ]
    return d


BASIC: list[BasicDef] = _build_basic()
BASIC_BY_NAME: dict[str, BasicDef] = {}
BASIC_BY_CODE: dict[int, BasicDef] = {}
for _b in BASIC:
    BASIC_BY_CODE.setdefault(_b.code, _b)
    for _n in (_b.name, *_b.aliases):
        BASIC_BY_NAME[_n] = _b

# Modifier-Tasten-Keycode -> Mod-Kürzel
MOD_KEY: dict[str, str] = {
    "KC_LEFT_CTRL": "LCTL",
    "KC_LEFT_SHIFT": "LSFT",
    "KC_LEFT_ALT": "LALT",
    "KC_LEFT_GUI": "LGUI",
    "KC_RIGHT_CTRL": "RCTL",
    "KC_RIGHT_SHIFT": "RSFT",
    "KC_RIGHT_ALT": "RALT",
    "KC_RIGHT_GUI": "RGUI",
}
MOD_ORDER = ("LCTL", "LSFT", "LALT", "LGUI", "RCTL", "RSFT", "RALT", "RGUI")

# Wrapper-Funktionen, die Modifier zu einem Keycode hinzufügen: NAME(kc)
MOD_WRAPPERS: dict[str, frozenset[str]] = {
    k: frozenset(v)
    for k, v in {
        "LCTL": ["LCTL"],
        "C": ["LCTL"],
        "LSFT": ["LSFT"],
        "S": ["LSFT"],
        "LALT": ["LALT"],
        "A": ["LALT"],
        "LOPT": ["LALT"],
        "LGUI": ["LGUI"],
        "G": ["LGUI"],
        "LCMD": ["LGUI"],
        "LWIN": ["LGUI"],
        "RCTL": ["RCTL"],
        "RSFT": ["RSFT"],
        "RALT": ["RALT"],
        "ALGR": ["RALT"],
        "ROPT": ["RALT"],
        "RGUI": ["RGUI"],
        "RCMD": ["RGUI"],
        "RWIN": ["RGUI"],
        "SGUI": ["LSFT", "LGUI"],
        "SCMD": ["LSFT", "LGUI"],
        "SWIN": ["LSFT", "LGUI"],
        "LSG": ["LSFT", "LGUI"],
        "LCS": ["LCTL", "LSFT"],
        "C_S": ["LCTL", "LSFT"],
        "LCA": ["LCTL", "LALT"],
        "LSA": ["LSFT", "LALT"],
        "LAG": ["LALT", "LGUI"],
        "LCG": ["LCTL", "LGUI"],
        "LSAG": ["LSFT", "LALT", "LGUI"],
        "RCS": ["RCTL", "RSFT"],
        "RCA": ["RCTL", "RALT"],
        "RSA": ["RSFT", "RALT"],
        "SAGR": ["RSFT", "RALT"],
        "RAG": ["RALT", "RGUI"],
        "RCG": ["RCTL", "RGUI"],
        "RSG": ["RSFT", "RGUI"],
        "RSAG": ["RSFT", "RALT", "RGUI"],
        "LCAG": ["LCTL", "LALT", "LGUI"],
        "RCAG": ["RCTL", "RALT", "RGUI"],
        "MEH": ["LCTL", "LSFT", "LALT"],
        "HYPR": ["LCTL", "LSFT", "LALT", "LGUI"],
        "ALL": ["LCTL", "LSFT", "LALT", "LGUI"],
    }.items()
}
# Mod-Tap-Kurzformen: NAME_T(kc)
MOD_TAP_WRAPPERS: dict[str, frozenset[str]] = {f"{k}_T": v for k, v in MOD_WRAPPERS.items()}
MOD_TAP_WRAPPERS.update(
    {
        "CTL_T": frozenset({"LCTL"}),
        "SFT_T": frozenset({"LSFT"}),
        "ALT_T": frozenset({"LALT"}),
        "OPT_T": frozenset({"LALT"}),
        "GUI_T": frozenset({"LGUI"}),
        "CMD_T": frozenset({"LGUI"}),
        "WIN_T": frozenset({"LGUI"}),
    }
)
MOD_BITS: dict[str, frozenset[str]] = {
    "MOD_LCTL": frozenset({"LCTL"}),
    "MOD_LSFT": frozenset({"LSFT"}),
    "MOD_LALT": frozenset({"LALT"}),
    "MOD_LGUI": frozenset({"LGUI"}),
    "MOD_RCTL": frozenset({"RCTL"}),
    "MOD_RSFT": frozenset({"RSFT"}),
    "MOD_RALT": frozenset({"RALT"}),
    "MOD_RGUI": frozenset({"RGUI"}),
    "MOD_MEH": frozenset({"LCTL", "LSFT", "LALT"}),
    "MOD_HYPR": frozenset({"LCTL", "LSFT", "LALT", "LGUI"}),
}

# Geshiftete Aliase wie KC_TILD = LSFT(KC_GRAVE)
SHIFTED_ALIASES: dict[str, str] = {
    "KC_TILD": "KC_GRAVE",
    "KC_TILDE": "KC_GRAVE",
    "KC_EXLM": "KC_1",
    "KC_EXCLAIM": "KC_1",
    "KC_AT": "KC_2",
    "KC_HASH": "KC_3",
    "KC_DLR": "KC_4",
    "KC_DOLLAR": "KC_4",
    "KC_PERC": "KC_5",
    "KC_PERCENT": "KC_5",
    "KC_CIRC": "KC_6",
    "KC_CIRCUMFLEX": "KC_6",
    "KC_AMPR": "KC_7",
    "KC_AMPERSAND": "KC_7",
    "KC_ASTR": "KC_8",
    "KC_ASTERISK": "KC_8",
    "KC_LPRN": "KC_9",
    "KC_LEFT_PAREN": "KC_9",
    "KC_RPRN": "KC_0",
    "KC_RIGHT_PAREN": "KC_0",
    "KC_UNDS": "KC_MINUS",
    "KC_UNDERSCORE": "KC_MINUS",
    "KC_PLUS": "KC_EQUAL",
    "KC_LCBR": "KC_LEFT_BRACKET",
    "KC_LEFT_CURLY_BRACE": "KC_LEFT_BRACKET",
    "KC_RCBR": "KC_RIGHT_BRACKET",
    "KC_RIGHT_CURLY_BRACE": "KC_RIGHT_BRACKET",
    "KC_PIPE": "KC_BACKSLASH",
    "KC_COLN": "KC_SEMICOLON",
    "KC_COLON": "KC_SEMICOLON",
    "KC_DQUO": "KC_QUOTE",
    "KC_DQT": "KC_QUOTE",
    "KC_DOUBLE_QUOTE": "KC_QUOTE",
    "KC_LABK": "KC_COMMA",
    "KC_LT": "KC_COMMA",
    "KC_LEFT_ANGLE_BRACKET": "KC_COMMA",
    "KC_RABK": "KC_DOT",
    "KC_GT": "KC_DOT",
    "KC_RIGHT_ANGLE_BRACKET": "KC_DOT",
    "KC_QUES": "KC_SLASH",
    "KC_QUESTION": "KC_SLASH",
}

# Firmware-/Sonderfunktionen ohne Argument
SPECIAL: dict[str, tuple[str, str, str]] = {}  # name -> (kanonisch, Kategorie, Label)


def _special(canon: str, category: str, label: str, *aliases: str) -> None:
    for n in (canon, *aliases):
        SPECIAL[n] = (canon, category, label)


_special("QK_BOOT", "firmware", "Boot", "RESET", "QK_BOOTLOADER")
_special("QK_REBOOT", "firmware", "Reboot", "QK_RBT")
_special("QK_CLEAR_EEPROM", "firmware", "EEClr", "EE_CLR", "EEP_RST")
_special("QK_DEBUG_TOGGLE", "firmware", "Debug", "DB_TOGG", "DEBUG")
_special("QK_MAKE", "firmware", "Make")
_special("QK_CAPS_WORD_TOGGLE", "lock", "CapsWd", "CW_TOGG", "CAPS_WORD")
_special("QK_GRAVE_ESCAPE", "edit", "GrvEsc", "QK_GESC", "KC_GESC", "GRAVE_ESC")
_special("QK_REPEAT_KEY", "repeat", "Rep", "QK_REP")
_special("QK_ALT_REPEAT_KEY", "repeat", "AltRep", "QK_AREP")
_special("QK_LEADER", "leader", "Leader", "QK_LEAD", "KC_LEAD")
_special("QK_LOCK", "lock", "Lock", "KC_LOCK")
_special("QK_LAYER_LOCK", "layer", "LyrLock", "QK_LLCK")
_special("QK_SPACE_CADET_LEFT_CTRL_PARENTHESIS_OPEN", "spacecadet", "LCtl(", "SC_LCPO", "KC_LCPO")
_special("QK_SPACE_CADET_RIGHT_CTRL_PARENTHESIS_CLOSE", "spacecadet", "RCtl)", "SC_RCPC", "KC_RCPC")
_special("QK_SPACE_CADET_LEFT_SHIFT_PARENTHESIS_OPEN", "spacecadet", "LSft(", "SC_LSPO", "KC_LSPO")
_special(
    "QK_SPACE_CADET_RIGHT_SHIFT_PARENTHESIS_CLOSE", "spacecadet", "RSft)", "SC_RSPC", "KC_RSPC"
)
_special("QK_SPACE_CADET_LEFT_ALT_PARENTHESIS_OPEN", "spacecadet", "LAlt(", "SC_LAPO", "KC_LAPO")
_special("QK_SPACE_CADET_RIGHT_ALT_PARENTHESIS_CLOSE", "spacecadet", "RAlt)", "SC_RAPC", "KC_RAPC")
_special("QK_SPACE_CADET_RIGHT_SHIFT_ENTER", "spacecadet", "SftEnt", "SC_SENT", "KC_SFTENT")
_special("FN_MO13", "layer", "Tri1", "QK_TRI_LAYER_LOWER", "TL_LOWR")
_special("FN_MO23", "layer", "Tri2", "QK_TRI_LAYER_UPPER", "TL_UPPR")
_special("QK_COMBO_ON", "feature", "CmbOn", "CM_ON")
_special("QK_COMBO_OFF", "feature", "CmbOff", "CM_OFF")
_special("QK_COMBO_TOGGLE", "feature", "CmbTog", "CM_TOGG")
_special("QK_AUTO_SHIFT_TOGGLE", "feature", "ASTog", "AS_TOGG")
_special("QK_AUTO_SHIFT_ON", "feature", "ASOn", "AS_ON")
_special("QK_AUTO_SHIFT_OFF", "feature", "ASOff", "AS_OFF")
_special("QK_ONE_SHOT_TOGGLE", "feature", "OSTog", "OS_TOGG")
_special("QK_ONE_SHOT_ON", "feature", "OSOn", "OS_ON")
_special("QK_ONE_SHOT_OFF", "feature", "OSOff", "OS_OFF")
_special("QK_SWAP_HANDS_TOGGLE", "feature", "SHTog", "SH_TOGG")

# Präfixe von QMK-Funktionsfamilien, die erkannt, aber nicht im Detail modelliert werden
KNOWN_FAMILIES: dict[str, str] = {
    "RGB_": "lighting",
    "UG_": "lighting",
    "RM_": "lighting",
    "BL_": "lighting",
    "MAGIC_": "magic",
    "QK_MAGIC_": "magic",
    "CL_": "magic",
    "NK_": "magic",
    "AG_": "magic",
    "AU_": "audio",
    "MU_": "audio",
    "CK_": "audio",
    "MI_": "midi",
    "HF_": "haptic",
    "DT_": "feature",
    "AS_": "feature",
    "CM_": "feature",
    "OS_": "feature",
    "SH_": "feature",
    "PB_": "feature",
    "USER": "user",
    "QK_KB_": "user",
    "QK_USER_": "user",
    "SQ_": "sequencer",
    "JS_": "joystick",
}

# ---------------------------------------------------------------------------
# Syntaxbaum
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Action:
    raw: str = field(compare=False)


@dataclass(frozen=True)
class NoKey(Action):
    """KC_NO – Taste ohne Funktion."""


@dataclass(frozen=True)
class Transparent(Action):
    """KC_TRNS – fällt auf den darunterliegenden Layer durch."""


@dataclass(frozen=True)
class Basic(Action):
    key: BasicDef


@dataclass(frozen=True)
class Modded(Action):
    """Keycode mit fest gedrückten Modifiern, z. B. LSFT(KC_1)."""

    mods: frozenset[str]
    inner: Action


@dataclass(frozen=True)
class ModTap(Action):
    """Tap = inner, Hold = Modifier (MT, *_T)."""

    mods: frozenset[str]
    tap: Action


@dataclass(frozen=True)
class LayerTap(Action):
    """Tap = inner, Hold = MO(layer) (LT, Vial: LT<n>)."""

    layer: int
    tap: Action


@dataclass(frozen=True)
class LayerOp(Action):
    """MO, DF, TG, TO, TT, OSL, PDF."""

    op: str
    layer: int


@dataclass(frozen=True)
class LayerMod(Action):
    """LM(layer, mods) – Layer plus Modifier halten."""

    layer: int
    mods: frozenset[str]


@dataclass(frozen=True)
class OneShotMod(Action):
    mods: frozenset[str]


@dataclass(frozen=True)
class TapDanceRef(Action):
    index: int


@dataclass(frozen=True)
class MacroRef(Action):
    index: int


@dataclass(frozen=True)
class Special(Action):
    name: str
    category: str
    label: str


@dataclass(frozen=True)
class Unknown(Action):
    reason: str


LAYER_OPS = ("MO", "DF", "TG", "TO", "TT", "OSL", "PDF")

_RE_CALL = re.compile(r"^([A-Z][A-Z0-9_]*)\((.*)\)$", re.S)
_RE_VIAL_LT = re.compile(r"^LT(\d+)\((.*)\)$", re.S)
_RE_VIAL_LM = re.compile(r"^LM(\d+)\((.*)\)$", re.S)
_RE_MACRO = re.compile(r"^(?:M|QK_MACRO_|MACRO)(\d+)$")
_RE_MACRO_CALL = re.compile(r"^MACRO\((\d+)\)$")


def _split_args(s: str) -> list[str]:
    """Trennt Argumente an Kommas der obersten Klammerebene."""
    out: list[str] = []
    cur: list[str] = []
    depth = 0
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur).strip())
    return out


def _parse_mods(expr: str) -> frozenset[str] | None:
    mods: set[str] = set()
    for part in expr.split("|"):
        part = part.strip()
        if part not in MOD_BITS:
            return None
        mods |= MOD_BITS[part]
    return frozenset(mods)


def _parse_int(s: str) -> int | None:
    s = s.strip()
    try:
        return int(s, 0)
    except ValueError:
        return None


def _decode_numeric(raw: str, value: int) -> Action:
    """Dekodiert numerische Keycodes (Vial schreibt Unbekanntes als 0x…)."""
    if value == 0:
        return NoKey(raw)
    if value == 1:
        return Transparent(raw)
    if value <= 0xFF:
        b = BASIC_BY_CODE.get(value)
        return Basic(raw, b) if b else Unknown(raw, f"Basis-Code 0x{value:02X} unbekannt")
    if value <= 0x1FFF:
        bits = (value >> 8) & 0x1F
        right = bool(bits & 0x10)
        names = ("CTL", "SFT", "ALT", "GUI")
        mods = frozenset(
            ("R" if right else "L") + n for i, n in enumerate(names) if bits & (1 << i)
        )
        inner = _decode_numeric(raw, value & 0xFF)
        return Modded(raw, mods, inner)
    return Unknown(raw, f"numerischer Keycode 0x{value:04X} wird nicht dekodiert")


@lru_cache(maxsize=4096)
def parse(raw: str | int) -> Action | None:
    """Parst einen Vial-Keycode. ``-1`` (keine Taste an dieser Matrixposition) -> None."""
    if isinstance(raw, int):
        if raw == -1:
            return None
        return _decode_numeric(str(raw), raw)
    s = raw.strip()
    if s in ("KC_NO", "XXXXXXX", "KC_NONE"):
        return NoKey(raw)
    if s in ("KC_TRNS", "KC_TRANSPARENT", "_______"):
        return Transparent(raw)
    if s in BASIC_BY_NAME:
        return Basic(raw, BASIC_BY_NAME[s])
    if s in SHIFTED_ALIASES:
        return Modded(raw, frozenset({"LSFT"}), Basic(raw, BASIC_BY_NAME[SHIFTED_ALIASES[s]]))
    if s in SPECIAL:
        canon, cat, label = SPECIAL[s]
        return Special(raw, canon, cat, label)
    m = _RE_MACRO.match(s) or _RE_MACRO_CALL.match(s)
    if m:
        return MacroRef(raw, int(m.group(1)))
    if s.startswith("0x") and (v := _parse_int(s)) is not None:
        return _decode_numeric(raw, v)

    m = _RE_VIAL_LT.match(s)
    if m:
        inner = parse(m.group(2))
        return LayerTap(raw, int(m.group(1)), inner or NoKey(m.group(2)))
    m = _RE_VIAL_LM.match(s)
    if m:
        mods = _parse_mods(m.group(2))
        if mods is not None:
            return LayerMod(raw, int(m.group(1)), mods)
        return Unknown(raw, f"Modifier in {s} nicht lesbar")

    m = _RE_CALL.match(s)
    if m:
        fn, args = m.group(1), _split_args(m.group(2))
        if fn in LAYER_OPS and len(args) == 1 and (n := _parse_int(args[0])) is not None:
            return LayerOp(raw, fn, n)
        if fn == "TD" and len(args) == 1 and (n := _parse_int(args[0])) is not None:
            return TapDanceRef(raw, n)
        if fn == "LT" and len(args) == 2 and (n := _parse_int(args[0])) is not None:
            return LayerTap(raw, n, parse(args[1]) or NoKey(args[1]))
        if fn == "LM" and len(args) == 2 and (n := _parse_int(args[0])) is not None:
            mods = _parse_mods(args[1])
            if mods is not None:
                return LayerMod(raw, n, mods)
        if fn == "MT" and len(args) == 2:
            mods = _parse_mods(args[0])
            if mods is not None:
                return ModTap(raw, mods, parse(args[1]) or NoKey(args[1]))
        if fn == "OSM" and len(args) == 1:
            mods = _parse_mods(args[0])
            if mods is not None:
                return OneShotMod(raw, mods)
        if fn in MOD_WRAPPERS and len(args) == 1:
            inner = parse(args[0]) or NoKey(args[0])
            if isinstance(inner, Modded):  # verschachtelt: LCTL(LSFT(KC_A))
                return Modded(raw, MOD_WRAPPERS[fn] | inner.mods, inner.inner)
            return Modded(raw, MOD_WRAPPERS[fn], inner)
        if fn in MOD_TAP_WRAPPERS and len(args) == 1:
            return ModTap(raw, MOD_TAP_WRAPPERS[fn], parse(args[0]) or NoKey(args[0]))
        if fn == "MACRO" and len(args) == 1 and (n := _parse_int(args[0])) is not None:
            return MacroRef(raw, n)

    for prefix, cat in KNOWN_FAMILIES.items():
        if s.startswith(prefix):
            return Special(raw, s, cat, s.split("_", 1)[-1][:8])
    return Unknown(raw, "Keycode nicht erkannt")


def iter_unknown(action: Action | None) -> list[Unknown]:
    """Alle Unknown-Knoten in einem Syntaxbaum."""
    if action is None:
        return []
    if isinstance(action, Unknown):
        return [action]
    if isinstance(action, Modded):
        return iter_unknown(action.inner)
    if isinstance(action, ModTap):
        return iter_unknown(action.tap)
    if isinstance(action, LayerTap):
        return iter_unknown(action.tap)
    return []


MOD_LABEL = {
    "LCTL": "Ctl",
    "RCTL": "Ctl",
    "LSFT": "Sft",
    "RSFT": "Sft",
    "LALT": "Alt",
    "RALT": "AltGr",
    "LGUI": "Gui",
    "RGUI": "Gui",
}


def mods_label(mods: frozenset[str], *, side: bool = False) -> str:
    """Modifier in fester Reihenfolge, z. B. 'Ctl+Sft'."""
    order = ("LCTL", "RCTL", "LSFT", "RSFT", "LALT", "RALT", "LGUI", "RGUI")
    out: list[str] = []
    for m in order:
        if m in mods:
            lab = MOD_LABEL[m]
            if side and m != "RALT":
                lab = m[0] + lab
            if lab not in out:
                out.append(lab)
    return "+".join(out)
