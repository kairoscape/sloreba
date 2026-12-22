"""The colours: three looks, each dark and light."""

from __future__ import annotations


def _a(color: str, percent: float) -> str:
    """"#RRGGBB" at so many percent, the way Qt writes it: "#AARRGGBB"."""
    return f"#{round(percent * 2.55):02x}{color[1:]}"


def _palette(name: str, light: bool, canvas: tuple, glow: tuple, glow_low: tuple, tint: float, solid: tuple,
             side: str, hero: tuple, panel: str, text: str, muted: str, accent: str, accent_far: str, on_accent: str,
             play: str, error: str) -> dict:
    """`glass` colours carry their own transparency; text, muted and accent never do."""
    ink = text if light else "#FFFFFF"
    return {
        "name": f"{name}-{'light' if light else 'dark'}",
        "canvas_top": canvas[0], "canvas_low": canvas[1], "tint": tint, "glow": _a(*glow), "glow_low": _a(*glow_low),
        "bg": solid[0], "menu": solid[1],                       # dialogs and menus: not see-through
        "side": side, "hero_top": hero[0], "hero_low": hero[1], "panel": panel,
        "edge": _a(ink, 8 if light else 9), "rim": _a("#FFFFFF", 95 if light else 17),
        "line": _a(ink, 12 if light else 13), "surface_hi": _a(ink, 5 if light else 7),
        "hover": _a(ink, 8 if light else 11), "wave_rest": _a(ink, 17 if light else 20),
        "groove": _a(ink, 13 if light else 14), "off": _a(ink, 25), "disabled_text": _a(muted, 60),
        "text": text, "muted": muted, "error": error, "ring": text,
        "accent": accent, "accent_far": accent_far, "accent_text": on_accent,
        "chip_on_bg": _a(accent, 13 if light else 17), "chip_on_edge": _a(accent, 45 if light else 55),
        "playing_bg": _a(accent, 10 if light else 12),
        "play": play, "play_ink": "#FFFFFF" if light else canvas[0],
    }


LOOKS = {
    "ice": {
        "dark": _palette("ice", False, ("#0B0D12", "#11151E"), ("#5EEAD4", 13), ("#38BDF8", 8), 0.56,
                         ("#10141C", "#1A202C"), _a("#121620", 55), (_a("#1C2230", 66), _a("#161B26", 70)),
                         _a("#141924", 55), "#F4F7FA", "#A3AEC0", "#6EE7D8", "#38BDF8", "#081416", "#F4F7FA", "#FF9C9C"),
        "light": _palette("ice", True, ("#F1F5F9", "#E2E8F0"), ("#0D9488", 11), ("#0284C7", 8), 0.58,
                          ("#F3F6FA", "#FFFFFF"), _a("#FFFFFF", 50), (_a("#FFFFFF", 82), _a("#FFFFFF", 72)),
                          _a("#FFFFFF", 60), "#0F172A", "#475569", "#0F766E", "#0284C7", "#FFFFFF", "#0F172A", "#B42318"),
    },
    "amber": {
        "dark": _palette("amber", False, ("#0D0B0A", "#181310"), ("#E89B54", 15), ("#9A5B6E", 13), 0.57,
                         ("#15110F", "#231D19"), _a("#161210", 55), (_a("#241D19", 68), _a("#1B1613", 72)),
                         _a("#191512", 57), "#FAF6F0", "#BBAFA3", "#F2A65A", "#E07A5F", "#140E09", "#FAF6F0", "#FF9C8C"),
        "light": _palette("amber", True, ("#F8F4EE", "#ECE4DA"), ("#D97736", 12), ("#C25E3E", 7), 0.57,
                          ("#F8F4EE", "#FFFDFA"), _a("#FFFCF8", 52), (_a("#FFFDFA", 84), _a("#FFFDFA", 74)),
                          _a("#FFFCF8", 62), "#1C1612", "#5C5046", "#A44A07", "#C25E3E", "#FFFFFF", "#261C15", "#B42318"),
    },
    "iris": {
        "dark": _palette("iris", False, ("#090A12", "#10121F"), ("#7C6BFF", 18), ("#3B82F6", 11), 0.56,
                         ("#10121F", "#1C1F33"), _a("#121422", 55), (_a("#1D2036", 66), _a("#151728", 70)),
                         _a("#151728", 55), "#F3F4FA", "#A6ABC4", "#A794FF", "#7B8CFF", "#0B0C16", "#F3F4FA", "#FF9CA6"),
        "light": _palette("iris", True, ("#F4F5FA", "#E6E8F3"), ("#6D5CE7", 13), ("#60A5FA", 9), 0.58,
                          ("#F4F5FA", "#FFFFFF"), _a("#FFFFFF", 50), (_a("#FFFFFF", 84), _a("#FAFBFD", 74)),
                          _a("#FFFFFF", 60), "#121426", "#525775", "#5B46E8", "#7C5CFF", "#FFFFFF", "#121426", "#B42318"),
    },
}
LOOK = "ice"
