"""
dropyod_theme.py — the look of DropYod (the Likit palette: cream paper, navy ink, soft tinted cards, pill buttons)

Likit brand palette v2 (Software/2026-Likit/Likit-Palette-20260907.md): navy carries the page, burgundy only for what
needs a decision now, gold is jewellery, cream is the ground. Each method owns a tint, as the Likit modes do:
contact angle = sky, surface tension = lemon, sliding angle = mint.

Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropYod).
"""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import customtkinter as ctk

INK = "#1B2A4A"           # Likit navy: text, primary buttons
INK_SOFT = "#5C6370"      # secondary text
BURGUNDY = "#8A1C2B"      # the one thing to do now / errors
GOLD = "#C9A227"          # accents, waiting state
GOLD_INK = "#8C6D0F"      # gold as text on cream
CREAM = "#FAF6EC"         # ground
WHITE = "#FFFFFF"         # cards
PARCHMENT = "#F2ECDD"     # inputs, alternate surface
SAND = "#E5DCC8"          # hairlines
SAGE = "#5B8C5A"          # success
BLUE = "#1E88E5"          # links, outline buttons (Likit's action blue)
BLUE_INK = "#185FA5"

# mode tints (card background, icon tile, text on the tint)
MODES = {
    "CA": dict(name="Contact angle", tint="#E3F0FB", tile="#1E88E5", ink="#0C447C", icon="◔"),
    "ST": dict(name="Surface tension", tint="#FFF6D6", tile="#E0A100", ink="#633806", icon="💧"),
    "SA": dict(name="Sliding angle", tint="#E4F4EA", tile="#2E9D5B", ink="#173404", icon="⟋"),
}
VIDEO_TINT = "#EEF3F8"

FONT = "Noto Sans"        # Likit's font; Noto Sans Thai is NOT used: it has no ³ (kg/m³ showed as kg/m≥)
MONO = "Consolas"


def font_family(root=None):
    try:
        fams = set(tkfont.families(root))
    except Exception:
        return "Segoe UI"
    for f in (FONT, "Segoe UI"):
        if f in fams:
            return f
    return "TkDefaultFont"


def F(size=11, weight="normal"):
    return ctk.CTkFont(family=_FAMILY[0], size=size, weight=weight)


_FAMILY = ["Segoe UI"]

# the colours that the inner panels (sliding angle, every frame, batch) take for their own backgrounds
PANEL_THEME = {
    "bg_main": CREAM, "bg_panel": WHITE, "bg_vid": VIDEO_TINT, "bg_tool": PARCHMENT, "bg_info": PARCHMENT,
    "bg_calib": PARCHMENT, "bg_st": MODES["ST"]["tint"], "bg_ca": MODES["CA"]["tint"], "bg_sa": MODES["SA"]["tint"],
    "accent": BLUE, "text_res": INK,
}


def setup(root):
    """Fonts, CustomTkinter appearance, and a ttk style in the same palette for the tables and inner panels."""
    _FAMILY[0] = font_family(root)
    ctk.set_appearance_mode("light")
    root.configure(bg=CREAM)
    fam = _FAMILY[0]
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            tkfont.nametofont(name).configure(family=fam, size=10)
        except tk.TclError:
            pass
    root.option_add("*Font", (fam, 10))
    s = ttk.Style(root)
    try:
        s.theme_use("clam")
    except tk.TclError:
        pass
    s.configure(".", background=CREAM, foreground=INK, font=(fam, 10), bordercolor=SAND, lightcolor=CREAM,
                darkcolor=SAND, troughcolor=PARCHMENT, focuscolor=BLUE)
    s.configure("TFrame", background=CREAM)
    s.configure("TLabel", background=CREAM, foreground=INK)
    s.configure("TButton", background=WHITE, foreground=INK, bordercolor=SAND, padding=(10, 5), relief="flat")
    s.map("TButton", background=[("active", PARCHMENT), ("disabled", CREAM)], foreground=[("disabled", "#A8A39A")])
    for st in ("Accent.TButton", "Primary.TButton", "Big.TButton"):
        s.configure(st, background=INK, foreground=WHITE, bordercolor=INK)
        s.map(st, background=[("active", "#2B3D63")])
    s.configure("PastelRed.TButton", background=WHITE, foreground=INK)
    s.configure("Outline.TButton", background=WHITE, foreground=BLUE_INK)
    s.configure("Waiting.TButton", background=GOLD, foreground=INK)
    s.map("Waiting.TButton", background=[("active", "#B38E1E")])
    s.configure("TEntry", fieldbackground=WHITE, bordercolor=SAND, padding=4)
    s.configure("TCombobox", fieldbackground=WHITE, background=WHITE, bordercolor=SAND, arrowcolor=INK, padding=3)
    s.map("TCombobox", fieldbackground=[("readonly", WHITE)])
    s.configure("Treeview", background=WHITE, fieldbackground=WHITE, foreground=INK, rowheight=24, bordercolor=SAND,
                font=(fam, 10))
    s.configure("Treeview.Heading", background=PARCHMENT, foreground=INK_SOFT, relief="flat", font=(fam, 10, "bold"))
    s.map("Treeview", background=[("selected", "#DCE8F6")], foreground=[("selected", INK)])
    s.configure("Horizontal.TScale", background=CREAM, troughcolor=SAND)
    s.configure("Horizontal.TProgressbar", background=SAGE, troughcolor=PARCHMENT, bordercolor=SAND)
    s.configure("TCheckbutton", background=CREAM, foreground=INK)
    s.configure("TNotebook", background=CREAM, bordercolor=SAND)
    s.configure("TNotebook.Tab", background=PARCHMENT, foreground=INK_SOFT, padding=(12, 4))
    s.map("TNotebook.Tab", background=[("selected", WHITE)], foreground=[("selected", INK)])
    s.configure("TLabelframe", background=CREAM, bordercolor=SAND)
    s.configure("TLabelframe.Label", background=CREAM, foreground=INK_SOFT)


KINDS = {   # button kind -> (fill, hover, text, border)
    "primary": (INK, "#2B3D63", WHITE, INK),
    "outline": (WHITE, PARCHMENT, BLUE_INK, "#9CC3EC"),
    "quiet": ("transparent", PARCHMENT, INK, SAND),
    "danger": (BURGUNDY, "#6E1622", WHITE, BURGUNDY),
    "waiting": (GOLD, "#B38E1E", INK, GOLD),
    "on": ("#2E9D5B", "#24804A", WHITE, "#2E9D5B"),
}
_STYLE_KIND = {"Waiting.TButton": "waiting", "Accent.TButton": None, "Primary.TButton": None, "PastelRed.TButton": None}


class LButton(ctk.CTkButton):
    """A Likit pill button that also understands the old calls of the main window: configure(style='Waiting.TButton')
    while it waits for clicks on the picture, configure(style='Accent.TButton') back, config(bg=, fg=) for toggles."""

    def __init__(self, master, text="", command=None, kind="outline", height=32, width=0, font=None, **kw):
        self.kind = kind
        fill, hover, txt, border = KINDS[kind]
        bg = kw.pop("bg_color", None)
        if bg is None:
            try:
                bg = master.cget("fg_color") if isinstance(master, ctk.CTkBaseClass) else master.cget("bg")
            except Exception:
                bg = CREAM
        super().__init__(master, text=text, command=command, height=height, width=width, corner_radius=height // 2,
                         fg_color=fill, hover_color=hover, text_color=txt, border_color=border,
                         border_width=0 if kind in ("primary", "danger", "on") else 1,
                         font=font or F(11, "bold" if kind == "primary" else "normal"), bg_color=bg, **kw)

    def set_kind(self, kind):
        fill, hover, txt, border = KINDS[kind]
        super().configure(fg_color=fill, hover_color=hover, text_color=txt, border_color=border,
                          border_width=0 if kind in ("primary", "danger", "on", "waiting") else 1)

    def configure(self, require_redraw=False, **kw):
        if "style" in kw:
            k = _STYLE_KIND.get(kw.pop("style"), None)
            self.set_kind(k or self.kind)
        bg, fg = kw.pop("bg", None), kw.pop("fg", None)
        if bg is not None:
            kw["fg_color"] = bg
            kw["hover_color"] = bg
        if fg is not None:
            kw["text_color"] = fg
        if kw:
            super().configure(require_redraw=require_redraw, **kw)

    config = configure


class LLabel(ctk.CTkLabel):
    """A CTkLabel that also takes the old calls: config(text=, fg=, bg=)."""

    def configure(self, require_redraw=False, **kw):
        if "fg" in kw:
            kw["text_color"] = kw.pop("fg")
        if "bg" in kw:
            kw["fg_color"] = kw.pop("bg")
        if "wraplength" in kw:
            kw["wraplength"] = kw.pop("wraplength")
        super().configure(require_redraw=require_redraw, **kw)

    config = configure


def card(master, tint=WHITE, radius=18, border=True, **kw):
    return ctk.CTkFrame(master, fg_color=tint, corner_radius=radius, border_width=1 if border else 0,
                        border_color=SAND, **kw)


def label(master, text="", size=11, weight="normal", color=INK, **kw):
    return ctk.CTkLabel(master, text=text, font=F(size, weight), text_color=color, **kw)


def tile(master, glyph, color, size=30):
    """The coloured rounded square with a mode glyph (as in the Likit home cards)."""
    return ctk.CTkLabel(master, text=glyph, width=size, height=size, corner_radius=8, fg_color=color,
                        text_color=WHITE, font=F(14, "bold"))


def chip(master, text, fill=PARCHMENT, color=INK, dot=None, **kw):
    t = ("●  " + text) if dot else text
    w = ctk.CTkLabel(master, text=t, fg_color=fill, text_color=color, corner_radius=11, height=22, font=F(10), **kw)
    w.configure(padx=8)
    return w
