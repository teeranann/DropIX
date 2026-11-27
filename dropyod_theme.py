"""
dropyod_theme.py — the look of DropYod: bright and clear, for a full-screen window

A deep blue top bar, a light sky ground, white cards, and one bright colour per method that is used everywhere for
that method (tab, step numbers, main button, result card): contact angle = sky, surface tension = amber,
sliding angle = green. One font scale for the whole app (SZ). Started from the Likit palette
(Software/2026-Likit/Likit-Palette-20260907.md), made brighter on request (27 Nov 2026).

Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropYod).
"""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import customtkinter as ctk

BAR = "#1E3A8A"           # top bar
INK = "#0F172A"           # text
INK_SOFT = "#64748B"      # secondary text
BURGUNDY = "#DC2626"      # errors, the one thing to do now
GOLD = "#F59E0B"          # waiting state
GOLD_INK = "#92400E"
CREAM = "#F1F6FD"         # ground (light sky; the old name is kept for the code that uses it)
WHITE = "#FFFFFF"         # cards
PARCHMENT = "#F1F5F9"     # inputs, alternate surface
SAND = "#E2E8F0"          # light fills (hover, scroll bars)
LINE = "#94A3B8"          # borders of buttons, cards, inputs and tables: clearly visible
RAD = 6                   # corner radius of cards, buttons and inputs (less round, as asked 27 Nov 2026)
BW = 1.4                  # border width of buttons, cards and tiles (CustomTkinter units: 1 too thin, 2 too thick)
SAGE = "#22C55E"          # done / success
TODO = "#CBD5E1"          # a step not reached yet
BLUE = "#2563EB"          # links, outline buttons
BLUE_INK = "#1D4ED8"

# one colour per method: tile = the bright colour, ink = dark text in that hue, tint = light background
MODES = {
    "CA": dict(name="Contact angle", tile="#0EA5E9", ink="#075985", tint="#E0F2FE", hover="#0284C7", icon="◔"),
    "ST": dict(name="Surface tension", tile="#F59E0B", ink="#92400E", tint="#FEF3C7", hover="#D97706", icon="💧"),
    "SA": dict(name="Sliding angle", tile="#22C55E", ink="#166534", tint="#DCFCE7", hover="#16A34A", icon="⟋"),
}
VIDEO_TINT = "#FFFFFF"
CARD_SOLID = True          # result card filled with the method's colour (else a light tint with coloured text)

# Looks to choose from (saved in ~/.dropyod_look; also DROPYOD_LOOK=<name>). Each sets the colours, the font and
# whether the result card is filled.
LOOKS = {
    # the user's choice (27 Nov 2026): Roboto, the Coral colours. Amber is light: dark text on it ("on").
    "Coral": dict(font="Roboto", BAR="#0F766E", BAR_INK="#FFFFFF", BAR_SOFT="#99F6E4",
                  INK="#1F2937", INK_SOFT="#6B7280", CREAM="#F4F9F8", PARCHMENT="#EEF5F4", SAND="#DCE7E5", LINE="#7FA8A2",
                  SAGE="#10B981", TODO="#D1D5DB", BLUE="#0F766E", BLUE_INK="#0F766E", CARD_SOLID=False,
                  TAB_OFF="#115E59", TAB_OFF_HOVER="#134E4A", TAB_OFF_INK="#FFFFFF",
                  CA=("#FB7185", "#881337", "#FFE4E6", "#F43F5E", "#FFFFFF"),
                  ST=("#FBBF24", "#713F12", "#FEF3C7", "#F59E0B", "#713F12"),
                  SA=("#38BDF8", "#075985", "#E0F2FE", "#0EA5E9", "#FFFFFF")),
    "Clean": dict(font="Segoe UI Variable Text", BAR="#FFFFFF", BAR_INK="#111827", BAR_SOFT="#6B7280",
                  INK="#111827", INK_SOFT="#6B7280", CREAM="#F6F7F9", PARCHMENT="#F3F4F6", SAND="#E5E7EB", LINE="#9CA3AF",
                  SAGE="#16A34A", TODO="#D1D5DB", BLUE="#4F46E5", BLUE_INK="#4338CA", CARD_SOLID=False,
                  TAB_OFF="#F3F4F6", TAB_OFF_HOVER="#E5E7EB", TAB_OFF_INK="#374151",
                  CA=("#3B82F6", "#1E40AF", "#EFF6FF", "#2563EB"), ST=("#F59E0B", "#92400E", "#FFFBEB", "#D97706"),
                  SA=("#10B981", "#065F46", "#ECFDF5", "#059669")),
    "Soft": dict(font="Roboto", BAR="#2F3B52", BAR_INK="#FFFFFF", BAR_SOFT="#C7D0E0",
                 INK="#27303F", INK_SOFT="#6B7385", CREAM="#F4F2EE", PARCHMENT="#EFECE6", SAND="#E2DED6", LINE="#A8A29E",
                 SAGE="#4C9A73", TODO="#D6D1C8", BLUE="#3E6FA8", BLUE_INK="#2F5A8C", CARD_SOLID=True,
                 TAB_OFF="#3B4963", TAB_OFF_HOVER="#46567A", TAB_OFF_INK="#FFFFFF",
                 CA=("#4A8FC7", "#24527A", "#E8F1F8", "#3D7BAE"), ST=("#D4973B", "#7A4E12", "#FAF0DF", "#BD8430"),
                 SA=("#4C9A73", "#255238", "#E6F2EB", "#3F8562")),
    "Likit": dict(font="Sarabun", BAR="#1B2A4A", BAR_INK="#FFFFFF", BAR_SOFT="#C9A227",
                  INK="#1B2A4A", INK_SOFT="#5C6370", CREAM="#FAF6EC", PARCHMENT="#F2ECDD", SAND="#E5DCC8", LINE="#B8A77F",
                  SAGE="#5B8C5A", TODO="#DDD3BE", BLUE="#1E88E5", BLUE_INK="#185FA5", CARD_SOLID=False,
                  TAB_OFF="#283A61", TAB_OFF_HOVER="#33497A", TAB_OFF_INK="#FFFFFF",
                  CA=("#1E88E5", "#0C447C", "#E3F0FB", "#1976D2"), ST=("#E0A100", "#633806", "#FFF6D6", "#C78F00"),
                  SA=("#2E9D5B", "#173404", "#E4F4EA", "#26844C")),
}
LOOK = ["Coral"]
BAR_INK, BAR_SOFT = "#111827", "#6B7280"
TAB_OFF, TAB_OFF_HOVER, TAB_OFF_INK = "#F3F4F6", "#E5E7EB", "#374151"


def saved_look():
    import os
    name = os.environ.get("DROPYOD_LOOK")
    if not name:
        try:
            with open(os.path.join(os.path.expanduser("~"), ".dropyod_look"), encoding="utf-8") as fh:
                name = fh.read().strip()
        except OSError:
            name = None
    return name if name in LOOKS else "Coral"


def save_look(name):
    import os
    with open(os.path.join(os.path.expanduser("~"), ".dropyod_look"), "w", encoding="utf-8") as fh:
        fh.write(name)


def apply_look(name):
    """Set the colours and the font of a look (before the window is built)."""
    g = globals()
    L = LOOKS[name]
    LOOK[0] = name
    for k in ("BAR", "BAR_INK", "BAR_SOFT", "INK", "INK_SOFT", "CREAM", "PARCHMENT", "SAND", "LINE", "SAGE", "TODO", "BLUE",
              "BLUE_INK", "CARD_SOLID", "TAB_OFF", "TAB_OFF_HOVER", "TAB_OFF_INK"):
        g[k] = L[k]
    g["FONT"] = L["font"]
    for m in ("CA", "ST", "SA"):
        tile, ink, tint, hover = L[m][:4]
        on = L[m][4] if len(L[m]) > 4 else "#FFFFFF"       # text on the method's colour
        MODES[m].update(tile=tile, ink=ink, tint=tint, hover=hover, on=on)
    KINDS.update({"primary": (MODES["CA"]["ink"] if name == "Clean" else INK, "#000000", WHITE, INK),
                  "outline": (WHITE, PARCHMENT, BLUE_INK, LINE), "quiet": ("transparent", PARCHMENT, INK, LINE),
                  "waiting": (GOLD, "#D97706", INK, GOLD), "on": (SAGE, SAGE, WHITE, SAGE)})
    PANEL_THEME.update({"bg_main": CREAM, "bg_vid": WHITE, "bg_tool": PARCHMENT, "bg_info": PARCHMENT,
                        "bg_calib": PARCHMENT, "bg_st": MODES["ST"]["tint"], "bg_ca": MODES["CA"]["tint"],
                        "bg_sa": MODES["SA"]["tint"], "accent": BLUE, "text_res": INK})

# one font scale for the whole app (CustomTkinter sizes; ttk / tk widgets get the matching point sizes in setup)
SZ = dict(number=28, title=15, body=13, small=12)
TK_BODY = 10              # tk points that look like SZ["body"] (set in setup for the screen)
EFF = [1.5]               # the size of one design pixel on this screen (the layout is drawn for 1920 px wide)
_TKPX = [2.0]             # tk pixels per point on this screen


def PT(size):
    """tk point size that looks like CustomTkinter size `size` on this screen."""
    return max(7, int(round(size * EFF[0] / _TKPX[0])))


def tkf(size="body", weight="normal", mono=False):
    """A tk font tuple on the app's scale: size is a key of SZ (number, title, body, small) or a CustomTkinter size."""
    n = SZ[size] if isinstance(size, str) else size
    fam = MONO if mono else _FAMILY[0]
    return (fam, PT(n), weight) if weight != "normal" else (fam, PT(n))


def fig_dpi():
    """matplotlib dpi so that plot text matches the app on this screen."""
    return int(round(100 * EFF[0] / 1.5))


def PX(n):
    """Design pixels (1920-wide layout) -> screen pixels, for plain tk widths."""
    return int(round(n * EFF[0]))

FONT = "Segoe UI"         # Noto Sans Thai is NOT used: it has no ³ (kg/m³ showed as kg/m≥)
MONO = "Consolas"


def font_family(root=None):
    try:
        fams = set(tkfont.families(root))
    except Exception:
        return "Segoe UI"
    for f in (FONT, "Segoe UI Variable Text", "Segoe UI"):
        if f in fams:
            return f
    return "TkDefaultFont"


def F(size=None, weight="normal"):
    size = size or SZ["body"]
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
    global TK_BODY
    _FAMILY[0] = font_family(root)
    ctk.set_appearance_mode("light")
    # sizes follow the Windows scale; enlarging to the screen width as well (x2 on 4K) made everything too big
    try:
        dpi = float(ctk.ScalingTracker.get_window_dpi_scaling(root))
    except Exception:
        dpi = 1.0
    EFF[0] = dpi                       # the Windows scale (150 % here): CustomTkinter already uses it
    ctk.set_widget_scaling(1.0)
    try:
        _TKPX[0] = float(root.tk.call("tk", "scaling"))
    except tk.TclError:
        pass
    TK_BODY = PT(SZ["body"])
    root.configure(bg=CREAM)
    fam = _FAMILY[0]
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            tkfont.nametofont(name).configure(family=fam, size=TK_BODY)
        except tk.TclError:
            pass
    root.option_add("*Font", (fam, TK_BODY))
    s = ttk.Style(root)
    try:
        s.theme_use("clam")
    except tk.TclError:
        pass
    s.configure(".", background=CREAM, foreground=INK, font=(fam, TK_BODY), bordercolor=LINE, lightcolor=CREAM,
                darkcolor=LINE, troughcolor=PARCHMENT, focuscolor=BLUE)
    s.configure("TFrame", background=CREAM)
    s.configure("TLabel", background=CREAM, foreground=INK)
    s.configure("TButton", background=WHITE, foreground=INK, bordercolor=LINE, padding=(10, 5), relief="solid", borderwidth=2)
    s.map("TButton", background=[("active", PARCHMENT), ("disabled", CREAM)], foreground=[("disabled", "#A8A39A")])
    for st in ("Accent.TButton", "Primary.TButton", "Big.TButton"):
        s.configure(st, background=INK, foreground=WHITE, bordercolor=INK)
        s.map(st, background=[("active", "#2B3D63")])
    s.configure("PastelRed.TButton", background=WHITE, foreground=INK)
    s.configure("Outline.TButton", background=WHITE, foreground=BLUE_INK)
    s.configure("Waiting.TButton", background=GOLD, foreground=INK)
    s.map("Waiting.TButton", background=[("active", "#B38E1E")])
    s.configure("TEntry", fieldbackground=WHITE, bordercolor=LINE, padding=4, borderwidth=2)
    s.configure("TCombobox", fieldbackground=WHITE, background=WHITE, bordercolor=LINE, arrowcolor=INK, padding=3, borderwidth=2)
    s.map("TCombobox", fieldbackground=[("readonly", WHITE)])
    s.configure("Treeview", background=WHITE, fieldbackground=WHITE, foreground=INK, rowheight=PX(26), bordercolor=LINE,
                font=(fam, TK_BODY))
    s.configure("Treeview.Heading", background=PARCHMENT, foreground=INK_SOFT, relief="flat", font=(fam, TK_BODY, "bold"))
    s.map("Treeview", background=[("selected", "#DCE8F6")], foreground=[("selected", INK)])
    s.configure("Horizontal.TScale", background=CREAM, troughcolor=SAND)
    s.configure("Horizontal.TProgressbar", background=SAGE, troughcolor=PARCHMENT, bordercolor=LINE)
    s.configure("TCheckbutton", background=CREAM, foreground=INK)
    s.configure("TNotebook", background=CREAM, bordercolor=LINE)
    s.configure("TNotebook.Tab", background=PARCHMENT, foreground=INK_SOFT, padding=(12, 4))
    s.map("TNotebook.Tab", background=[("selected", WHITE)], foreground=[("selected", INK)])
    s.configure("TLabelframe", background=CREAM, bordercolor=LINE)
    s.configure("TLabelframe.Label", background=CREAM, foreground=INK_SOFT)


KINDS = {   # button kind -> (fill, hover, text, border)
    "primary": (BAR, "#1E40AF", WHITE, BAR),
    "outline": (WHITE, "#EFF6FF", BLUE_INK, "#93C5FD"),
    "quiet": ("transparent", PARCHMENT, INK, SAND),
    "danger": (BURGUNDY, "#6E1622", WHITE, BURGUNDY),
    "waiting": (GOLD, "#B38E1E", INK, GOLD),
    "on": ("#22C55E", "#16A34A", WHITE, "#22C55E"),
}
_STYLE_KIND = {"Waiting.TButton": "waiting", "Accent.TButton": None, "Primary.TButton": None, "PastelRed.TButton": None}


class LButton(ctk.CTkButton):
    """A Likit pill button that also understands the old calls of the main window: configure(style='Waiting.TButton')
    while it waits for clicks on the picture, configure(style='Accent.TButton') back, config(bg=, fg=) for toggles."""

    def __init__(self, master, text="", command=None, kind="outline", height=26, width=0, font=None, color=None,
                 hover=None, **kw):
        self.kind = kind
        fill, hover_, txt, border = KINDS[kind]
        if color is not None:               # a main button in the colour of its method
            fill, hover_, txt, border = color, hover or color, kw.pop("on", None) or WHITE, color
        hover = hover_
        self._own = (fill, hover, txt, border) if color is not None else None
        bg = kw.pop("bg_color", None)
        if bg is None:
            try:
                bg = master.cget("fg_color") if isinstance(master, ctk.CTkBaseClass) else master.cget("bg")
            except Exception:
                bg = CREAM
        super().__init__(master, text=text, command=command, height=height, width=width, corner_radius=RAD,
                         fg_color=fill, hover_color=hover, text_color=txt, border_color=border,
                         border_width=0 if kind in ("primary", "danger", "on") else BW,
                         font=font or F(SZ["body"], "bold" if kind == "primary" or color else "normal"), bg_color=bg, **kw)

    def set_kind(self, kind):
        fill, hover, txt, border = self._own if (self._own and kind == self.kind) else KINDS[kind]
        super().configure(fg_color=fill, hover_color=hover, text_color=txt, border_color=border,
                          border_width=0 if kind in ("primary", "danger", "on", "waiting") else BW)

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


def card(master, tint=WHITE, radius=None, border=True, **kw):
    radius = RAD if radius is None else radius
    return ctk.CTkFrame(master, fg_color=tint, corner_radius=radius, border_width=BW if border else 0,
                        border_color=LINE, **kw)


def label(master, text="", size=11, weight="normal", color=INK, **kw):
    return ctk.CTkLabel(master, text=text, font=F(size, weight), text_color=color, **kw)


def tile(master, glyph, color, size=30):
    """The coloured rounded square with a mode glyph (as in the Likit home cards)."""
    return ctk.CTkLabel(master, text=glyph, width=size, height=size, corner_radius=RAD - 2, fg_color=color,
                        text_color=WHITE, font=F(14, "bold"))


def chip(master, text, fill=PARCHMENT, color=INK, dot=None, **kw):
    t = ("●  " + text) if dot else text
    w = ctk.CTkLabel(master, text=t, fg_color=fill, text_color=color, corner_radius=RAD, height=22, font=F(10), **kw)
    w.configure(padx=8)
    return w
