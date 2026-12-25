"""
dropix_theme.py — the look of DropIX, in one place

Since 17 Dec 2026 (DropIX 1.1.0) the look of Likit, palette v3 "Daylight" (Software/2026-DSA/Tk-LikitLook-Spec-20261217.md,
from likit_app/lib/theme/likit_theme.dart): a warm light page, white cards with a soft cool shadow, one vivid blue for
the main buttons, links and focus, pill-shaped buttons, the Lexend font. Each method keeps its own colour for its tile,
its step numbers and its result card: contact angle = sky, surface tension = lemon, sliding angle = mint.
The pictures (video, analysed frame) and the lines drawn on them are not changed. One font scale for the whole app (SZ).

Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropIX).
Fonts: Lexend and Noto Sans Thai Looped, SIL Open Font License 1.1 (fonts/*-OFL.txt), loaded for this program only.
"""
import math
import os
import re
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import customtkinter as ctk

HERE = os.path.dirname(os.path.abspath(__file__))
ICON_ICO = os.path.join(HERE, "assets", "dropix.ico")
ICON_PNG = os.path.join(HERE, "assets", "dropix-icon-256.png")

# ---- colours (the values of the "Daylight" look; apply_look sets them again) ----
BRAND = "#0A7AFF"         # the one vivid colour: main buttons, links, chosen things, focus
BRAND_HOVER = "#0866D6"
BRAND_WASH = "#E2EFFF"    # brand at 12 % on white: chosen chips, selected rows
BAR = "#FFFFFF"           # top bar (white, like Likit's frosted side bar)
INK = "#0A0D12"           # text
INK_2 = "#3E434C"         # secondary text
INK_SOFT = "#6A707A"      # hints, captions, meta
BURGUNDY = "#E5484D"      # errors, stop, delete (Likit coral)
GOLD = "#FFD66B"          # waiting state (a button that waits for clicks on the picture)
GOLD_INK = "#7A5200"
CREAM = "#FFF5EE"         # page (the old name is kept for the code that uses it)
WHITE = "#FFFFFF"         # cards
PARCHMENT = "#F3F8FF"     # inputs, alternate surface, table headings
SAND = "#DCE6F2"          # light fills (scroll bars)
LINE = "#DCE6F2"          # hairlines, edges of inputs and inner tiles
CARD_EDGE = "#ECEFF4"     # edge of a card: ink at ~5 %, nearly invisible
BTN_EDGE = "#D6D7D9"      # edge of an outline button: ink at 16 %
RAD = 12                  # corner radius of controls and inner tiles
RAD_CARD = 18             # corner radius of cards
BW = 1                    # border width of buttons, cards and tiles
SAGE = "#2EC48A"          # done / success (Likit mint)
OK_INK = "#1E8E5A"
TODO = "#E3E9F1"          # a step not reached yet
BLUE = BRAND              # links, outline buttons (old names)
BLUE_INK = BRAND

# one colour per method: tile = the strong colour (behind a white icon), ink = dark text in that hue,
# tint = the pastel of its card, hover = the strong colour a step darker, on = text on the strong colour,
# btn = the main button of its steps (the brand blue, as Likit's primary buttons)
MODES = {
    "CA": dict(name="Contact angle", tile="#1E88E5", ink="#0B4F94", tint="#CFE6FF", hover="#1976D2", icon="◔"),
    "ST": dict(name="Surface tension", tile="#E0A100", ink="#6B4A00", tint="#FFEFB8", hover="#C78F00", icon="💧"),
    "SA": dict(name="Sliding angle", tile="#1E9E5E", ink="#13633B", tint="#CFF2DE", hover="#178A51", icon="⟋"),
}
VIDEO_TINT = "#FFFFFF"
CARD_SOLID = False         # result card: the method's light tint with the number in its dark colour

LOOKS = {
    # Likit palette v3 "Daylight" (17 Dec 2026). Lexend; the Thai font for Thai text.
    "Daylight": dict(font="Lexend", font_semi="Lexend SemiBold", BAR="#FFFFFF", BAR_INK="#0A0D12", BAR_SOFT="#6A707A",
                     INK="#0A0D12", INK_SOFT="#6A707A", CREAM="#FFF5EE", PARCHMENT="#F3F8FF", SAND="#DCE6F2",
                     LINE="#DCE6F2", SAGE="#2EC48A", TODO="#E3E9F1", BLUE=BRAND, BLUE_INK=BRAND, CARD_SOLID=False,
                     TAB_OFF="#F3F8FF", TAB_OFF_HOVER="#E2EFFF", TAB_OFF_INK="#0A0D12",
                     # tile, ink, tint, hover, text on the tile
                     CA=("#1E88E5", "#0B4F94", "#CFE6FF", "#1976D2", "#FFFFFF"),
                     ST=("#E0A100", "#6B4A00", "#FFEFB8", "#C78F00", "#FFFFFF"),
                     SA=("#1E9E5E", "#13633B", "#CFF2DE", "#178A51", "#FFFFFF")),
    # the look from 27 Nov to 16 Dec 2026 (DropIX 1.0.x), kept for reference
    "Coral": dict(font="Roboto", font_semi=None, BAR="#0F766E", BAR_INK="#FFFFFF", BAR_SOFT="#99F6E4",
                  INK="#1F2937", INK_SOFT="#6B7280", CREAM="#F4F9F8", PARCHMENT="#EEF5F4", SAND="#DCE7E5", LINE="#7FA8A2",
                  SAGE="#10B981", TODO="#D1D5DB", BLUE="#0F766E", BLUE_INK="#0F766E", CARD_SOLID=False,
                  TAB_OFF="#115E59", TAB_OFF_HOVER="#134E4A", TAB_OFF_INK="#FFFFFF",
                  CA=("#FB7185", "#881337", "#FFE4E6", "#F43F5E", "#FFFFFF"),
                  ST=("#FBBF24", "#713F12", "#FEF3C7", "#F59E0B", "#713F12"),
                  SA=("#38BDF8", "#075985", "#E0F2FE", "#0EA5E9", "#FFFFFF")),
}
LOOK = ["Daylight"]
BAR_INK, BAR_SOFT = "#0A0D12", "#6A707A"
TAB_OFF, TAB_OFF_HOVER, TAB_OFF_INK = "#F3F8FF", "#E2EFFF", "#0A0D12"
FONT = "Lexend"           # Lexend has ² ³ ° µ Δ; the Greek letters and the symbols come from Windows' fall-back fonts
FONT_SEMI = "Lexend SemiBold"
MONO = "Consolas"


def apply_look(name="Daylight"):
    """Set the colours and the font of a look (before the window is built)."""
    g = globals()
    L = LOOKS[name]
    LOOK[0] = name
    for k in ("BAR", "BAR_INK", "BAR_SOFT", "INK", "INK_SOFT", "CREAM", "PARCHMENT", "SAND", "LINE", "SAGE", "TODO", "BLUE",
              "BLUE_INK", "CARD_SOLID", "TAB_OFF", "TAB_OFF_HOVER", "TAB_OFF_INK"):
        g[k] = L[k]
    g["FONT"], g["FONT_SEMI"] = L["font"], L.get("font_semi")
    for m in ("CA", "ST", "SA"):
        tile_, ink, tint, hover = L[m][:4]
        on = L[m][4] if len(L[m]) > 4 else "#FFFFFF"       # text on the method's colour
        MODES[m].update(tile=tile_, ink=ink, tint=tint, hover=hover, on=on)
        if name == "Daylight":                             # main buttons: one blue for every method (Likit primary)
            MODES[m].update(btn=BRAND, btn_hover=BRAND_HOVER, btn_on=WHITE)
        else:
            MODES[m].update(btn=tile_, btn_hover=hover, btn_on=on)
    KINDS.update({"primary": (BRAND, BRAND_HOVER, WHITE, BRAND),
                  "outline": (WHITE, PARCHMENT, INK, BTN_EDGE),
                  "quiet": ("transparent", PARCHMENT, INK, LINE),
                  "danger": (BURGUNDY, "#CC3B40", WHITE, BURGUNDY),
                  "waiting": (GOLD, "#F5B914", INK, "#F5B914"),
                  "on": (SAGE, "#25A876", WHITE, SAGE)})
    PANEL_THEME.update({"bg_main": CREAM, "bg_panel": WHITE, "bg_vid": WHITE, "bg_tool": PARCHMENT, "bg_info": PARCHMENT,
                        "bg_calib": PARCHMENT, "bg_st": MODES["ST"]["tint"], "bg_ca": MODES["CA"]["tint"],
                        "bg_sa": MODES["SA"]["tint"], "accent": BRAND, "text_res": INK})


# one font scale for the whole app (CustomTkinter sizes; ttk / tk widgets get the matching point sizes in setup)
SZ = dict(number=28, title=15, body=13, small=12)
TK_BODY = 10              # tk points that look like SZ["body"] (set in setup for the screen)
EFF = [1.5]               # the size of one design pixel on this screen (the layout is drawn for 1920 px wide)
_TKPX = [2.0]             # tk pixels per point on this screen


def PT(size):
    """tk point size that looks like CustomTkinter size `size` on this screen."""
    return max(7, int(round(size * EFF[0] / _TKPX[0])))


def tkf(size="body", weight="normal", mono=False):
    """A tk font tuple on the app's scale: size is a key of SZ (number, title, body, small) or a CustomTkinter size.
    Bold is Lexend SemiBold (Likit's headings are 600) when that font is there."""
    n = SZ[size] if isinstance(size, str) else size
    if mono:
        return (MONO, PT(n), weight) if weight != "normal" else (MONO, PT(n))
    if weight == "bold" and _SEMI[0]:
        return (_SEMI[0], PT(n))
    return (_FAMILY[0], PT(n), weight) if weight != "normal" else (_FAMILY[0], PT(n))


def fig_dpi():
    """matplotlib dpi so that plot text matches the app on this screen."""
    return int(round(100 * EFF[0] / 1.5))


def PX(n):
    """Design pixels (1920-wide layout) -> screen pixels, for plain tk widths."""
    return int(round(n * EFF[0]))


# ---- fonts: Lexend and Noto Sans Thai Looped from fonts/, for this program only (never installed in Windows) ----
FONT_DIR = os.path.join(HERE, "fonts")
FONT_FILES = ("Lexend-Regular.ttf", "Lexend-Medium.ttf", "Lexend-SemiBold.ttf", "Lexend-Bold.ttf",
              "NotoSansThaiLooped-Regular.ttf", "NotoSansThaiLooped-SemiBold.ttf")
_FONTS_LOADED = [None]


def load_fonts():
    """AddFontResourceExW(FR_PRIVATE): the fonts exist for this process only. Quietly nothing when it fails
    (no files, not Windows): the app then uses Segoe UI."""
    if _FONTS_LOADED[0] is not None:
        return _FONTS_LOADED[0]
    n = 0
    try:
        import ctypes
        add = ctypes.windll.gdi32.AddFontResourceExW
        add.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
        for f in FONT_FILES:
            p = os.path.join(FONT_DIR, f)
            if os.path.exists(p) and add(p, 0x10, None) > 0:
                n += 1
    except Exception:
        n = 0
    _FONTS_LOADED[0] = n
    return n


def font_family(root=None):
    try:
        fams = set(tkfont.families(root))
    except Exception:
        return "Segoe UI"
    _SEMI[0] = FONT_SEMI if (FONT_SEMI and FONT_SEMI in fams and FONT in fams) else None
    for f in (FONT, "Segoe UI Variable Text", "Segoe UI"):
        if f in fams:
            return f
    return "TkDefaultFont"


def F(size=None, weight="normal"):
    size = size or SZ["body"]
    if weight == "bold" and _SEMI[0]:
        return ctk.CTkFont(family=_SEMI[0], size=size)
    return ctk.CTkFont(family=_FAMILY[0], size=size, weight=weight)


_FAMILY = ["Segoe UI"]
_SEMI = [None]

# the colours that the inner panels (sliding angle, every frame, batch) take for their own backgrounds
PANEL_THEME = {
    "bg_main": CREAM, "bg_panel": WHITE, "bg_vid": VIDEO_TINT, "bg_tool": PARCHMENT, "bg_info": PARCHMENT,
    "bg_calib": PARCHMENT, "bg_st": MODES["ST"]["tint"], "bg_ca": MODES["CA"]["tint"], "bg_sa": MODES["SA"]["tint"],
    "accent": BLUE, "text_res": INK,
}


def _no_emoji(s):
    """The text without characters above U+FFFF (emoji), and without the spaces they leave at the start."""
    out = "".join(c for c in s if ord(c) <= 0xFFFF)
    return out if out == s else re.sub(r" {2,}", " ", out).strip()


def emoji_safe(root):
    """Tk before 8.6.10 (Python 3.8 on the Windows 7 instrument PC) draws emoji as empty boxes: there every text
    given to a widget loses its emoji ("📂  Open video …" -> "Open video …"). Newer Tk is left as it is."""
    try:
        level = tuple(int(x) for x in re.findall(r"\d+", str(root.tk.call("info", "patchlevel")))[:3])
    except Exception:
        return
    if level >= (8, 6, 10) or getattr(tk.Misc, "_emoji_safe", False):
        return
    orig = tk.Misc._options

    def _options(self, cnf, kw=None):
        opts = list(orig(self, cnf, kw))
        for i in range(0, len(opts) - 1, 2):
            if opts[i] in ("-text", "-label") and isinstance(opts[i + 1], str):
                opts[i + 1] = _no_emoji(opts[i + 1])
        return tuple(opts)

    tk.Misc._options = _options
    tk.Misc._emoji_safe = True


_HICONS = {}


def _win_icons(win, ico):
    """Give the window its own small and big icon (WM_SETICON), loaded from the .ico at the system's own sizes.
    Tk puts its icon only on the window class, and the Windows 7 task bar then stretches the 16 px picture to
    32 px, which looks blurry. Applied again whenever the window is mapped (Tk may make a new frame window).
    Never fails."""
    try:
        import ctypes
        u = ctypes.WinDLL("user32")             # own copy, so these argtypes don't touch windll.user32
        u.GetParent.restype = ctypes.c_void_p
        u.GetParent.argtypes = [ctypes.c_void_p]
        u.LoadImageW.restype = ctypes.c_void_p
        u.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_uint]
        u.SendMessageW.restype = ctypes.c_void_p
        u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    except Exception:
        return

    def hicon(px):
        if (ico, px) not in _HICONS:            # kept for the life of the program: windows keep using them
            _HICONS[(ico, px)] = u.LoadImageW(None, ico, 1, px, px, 0x10)     # IMAGE_ICON, LR_LOADFROMFILE
        return _HICONS[(ico, px)]

    def apply(e=None):
        if e is not None and e.widget is not win:
            return
        try:
            hw = u.GetParent(win.winfo_id())
            if not hw or getattr(win, "_icon_hwnd", None) == hw:
                return
            for kind, metric in ((0, 49), (1, 11)):     # ICON_SMALL: SM_CXSMICON, ICON_BIG: SM_CXICON
                h = hicon(u.GetSystemMetrics(metric))
                if h:
                    u.SendMessageW(hw, 0x80, kind, h)   # WM_SETICON
            win._icon_hwnd = hw
        except Exception:
            pass

    try:
        win.bind("<Map>", apply, add="+")
        if win.winfo_ismapped():
            apply()
    except Exception:
        pass


def set_icon(win):
    """The DropIX icon on a window (and, as the default, on every window opened from it)."""
    try:
        if os.name == "nt" and os.path.exists(ICON_ICO):
            win.iconbitmap(default=ICON_ICO)
            _win_icons(win, ICON_ICO)
            return
    except tk.TclError:
        pass
    try:
        if os.path.exists(ICON_PNG):
            img = tk.PhotoImage(master=win, file=ICON_PNG)
            win.iconphoto(True, img)
            win._dropix_icon = img
    except tk.TclError:
        pass


def _entry_focus(e, on):
    """Likit inputs: the edge turns blue while the box has the keyboard."""
    w = getattr(e.widget, "master", None) if not isinstance(e.widget, str) else None
    if not isinstance(w, ctk.CTkEntry):
        return
    try:
        if on:
            if not hasattr(w, "_dx_edge"):
                w._dx_edge = (w.cget("border_color"), w.cget("border_width"))
            w.configure(border_color=BRAND, border_width=2)
        elif hasattr(w, "_dx_edge"):
            c, bw = w._dx_edge
            w.configure(border_color=c, border_width=bw)
            del w._dx_edge
    except (tk.TclError, ValueError, AttributeError):
        pass


def thai_family():
    """Noto Sans Thai Looped when it is loaded, else None (Windows then chooses a font for the Thai letters)."""
    if _THAI_FAM[0] is None:
        try:
            _THAI_FAM[0] = "Noto Sans Thai Looped" if "Noto Sans Thai Looped" in tkfont.families() else ""
        except Exception:
            return None
    return _THAI_FAM[0] or None


_THAI_FAM = [None]
ZOOM = [1.0]                                     # size of the contents next to the Windows scale
ZOOMS = (0.7, 0.75, 0.8, 0.85, 0.9, 1.0, 1.1, 1.2)
_DPI = [1.0]


def auto_zoom(root):
    """The layout is drawn for 1920 x 1080: a smaller screen (1600 x 900 at the instrument) gets smaller contents.
    A larger screen stays at 100 %."""
    try:
        z = min(root.winfo_screenwidth() / (1920.0 * _DPI[0]), root.winfo_screenheight() / (1080.0 * _DPI[0]))
    except tk.TclError:
        return 1.0
    return min([k for k in ZOOMS if k <= 1.0], key=lambda k: abs(k - max(0.8, min(1.0, z))))


def set_zoom(root, zoom=None):
    """Size of everything (None: from the screen). Call lang.rescale(root) after it when the window is there already."""
    global TK_BODY
    ZOOM[0] = float(zoom) if zoom in ZOOMS else auto_zoom(root)
    EFF[0] = _DPI[0] * ZOOM[0]
    ctk.set_widget_scaling(ZOOM[0])
    TK_BODY = PT(SZ["body"])
    root.option_add("*Font", (_FAMILY[0], TK_BODY))
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            tkfont.nametofont(name).configure(family=_FAMILY[0], size=TK_BODY)
        except tk.TclError:
            pass


def style_fonts(root, thai=False):
    """Fonts and row height of the ttk widgets, for the size and language now."""
    fam = (thai_family() if thai else None) or _FAMILY[0]
    s = ttk.Style(root)
    s.configure(".", font=(fam, TK_BODY))
    s.configure("Treeview", rowheight=PX(26), font=(_FAMILY[0], TK_BODY))
    s.configure("Treeview.Heading", font=(fam, PT(SZ["small"])))


def setup(root, zoom=None):
    """Fonts, icon, CustomTkinter appearance, and a ttk style in the same palette for the tables and inner panels."""
    global BW
    emoji_safe(root)
    load_fonts()
    _FAMILY[0] = font_family(root)
    set_icon(root)
    ctk.set_appearance_mode("light")
    try:                                      # Likit controls: radius 12, thin edges, the brand blue
        T = ctk.ThemeManager.theme
        T["CTkEntry"].update(corner_radius=RAD, border_width=BW)
        T["CTkOptionMenu"]["corner_radius"] = RAD
        T["CTkComboBox"].update(corner_radius=RAD, border_width=BW)
        T["CTkCheckBox"].update(fg_color=[BRAND, BRAND], hover_color=[BRAND_HOVER, BRAND_HOVER])
        T["CTkSwitch"]["progress_color"] = [BRAND, BRAND]
        T["CTkRadioButton"].update(fg_color=[BRAND, BRAND], hover_color=[BRAND_HOVER, BRAND_HOVER])
        T["CTkProgressBar"]["progress_color"] = [BRAND, BRAND]
        T["CTkSlider"].update(button_color=[BRAND, BRAND], button_hover_color=[BRAND_HOVER, BRAND_HOVER])
    except Exception:
        pass
    # sizes follow the Windows scale; enlarging to the screen width as well (x2 on 4K) made everything too big
    try:
        dpi = float(ctk.ScalingTracker.get_window_dpi_scaling(root))
    except Exception:
        dpi = 1.0
    _DPI[0] = dpi                      # the Windows scale (150 % here): CustomTkinter already uses it
    try:
        _TKPX[0] = float(root.tk.call("tk", "scaling"))
    except tk.TclError:
        pass
    BW = max(1, 1.45 / dpi)            # thin edges stay one pixel wide, also when the contents are made smaller
    set_zoom(root, zoom)
    root.configure(bg=CREAM)
    fam = _FAMILY[0]
    root.bind_all("<FocusIn>", lambda e: _entry_focus(e, True), "+")
    root.bind_all("<FocusOut>", lambda e: _entry_focus(e, False), "+")
    s = ttk.Style(root)
    try:
        s.theme_use("clam")
    except tk.TclError:
        pass
    s.configure(".", background=CREAM, foreground=INK, font=(fam, TK_BODY), bordercolor=LINE, lightcolor=CREAM,
                darkcolor=LINE, troughcolor=PARCHMENT, focuscolor=BRAND, selectbackground=BRAND_WASH,
                selectforeground=INK)
    s.configure("TFrame", background=CREAM)
    s.configure("TLabel", background=CREAM, foreground=INK)
    s.configure("TButton", background=WHITE, foreground=INK, bordercolor=BTN_EDGE, lightcolor=WHITE, darkcolor=WHITE,
                padding=(12, 5), relief="solid", borderwidth=1)
    s.map("TButton", background=[("active", PARCHMENT), ("disabled", WHITE)], foreground=[("disabled", "#A9AEB6")])
    for st in ("Accent.TButton", "Primary.TButton", "Big.TButton"):
        s.configure(st, background=BRAND, foreground=WHITE, bordercolor=BRAND, lightcolor=BRAND, darkcolor=BRAND)
        s.map(st, background=[("active", BRAND_HOVER), ("disabled", "#9CC8FF")])
    s.configure("PastelRed.TButton", background=WHITE, foreground=INK)
    s.configure("Outline.TButton", background=WHITE, foreground=BRAND)
    s.configure("Waiting.TButton", background=GOLD, foreground=INK, bordercolor="#F5B914")
    s.map("Waiting.TButton", background=[("active", "#F5B914")])
    s.configure("TEntry", fieldbackground=WHITE, bordercolor=LINE, lightcolor=WHITE, darkcolor=WHITE, padding=4,
                borderwidth=1)
    s.map("TEntry", bordercolor=[("focus", BRAND)], lightcolor=[("focus", BRAND)])
    s.configure("TCombobox", fieldbackground=WHITE, background=WHITE, bordercolor=LINE, lightcolor=WHITE,
                darkcolor=WHITE, arrowcolor=INK, padding=3, borderwidth=1)
    s.map("TCombobox", fieldbackground=[("readonly", WHITE)], bordercolor=[("focus", BRAND)])
    root.option_add("*TCombobox*Listbox.background", WHITE)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", BRAND_WASH)
    root.option_add("*TCombobox*Listbox.selectForeground", INK)
    s.configure("TSpinbox", fieldbackground=WHITE, bordercolor=LINE, lightcolor=WHITE, darkcolor=WHITE, arrowcolor=INK)
    s.configure("Treeview", background=WHITE, fieldbackground=WHITE, foreground=INK, rowheight=PX(26), bordercolor=LINE,
                lightcolor=WHITE, darkcolor=WHITE, font=(fam, TK_BODY))
    # table headings: Lexend at the small size in the secondary ink (SemiBold is ~13 % wider and cut the headings
    # of the narrow columns)
    s.configure("Treeview.Heading", background=PARCHMENT, foreground=INK_2, relief="flat", bordercolor=LINE,
                lightcolor=PARCHMENT, darkcolor=LINE, font=(fam, PT(SZ["small"])))
    s.map("Treeview.Heading", background=[("active", BRAND_WASH)])
    s.map("Treeview", background=[("selected", BRAND_WASH)], foreground=[("selected", INK)])
    s.configure("Horizontal.TScale", background=WHITE, troughcolor="#E3ECF7", bordercolor="#C9D3E0",
                lightcolor=WHITE, darkcolor="#C9D3E0")
    s.map("Horizontal.TScale", background=[("active", BRAND_WASH)])
    s.configure("Horizontal.TProgressbar", background=BRAND, troughcolor=PARCHMENT, bordercolor=LINE,
                lightcolor=BRAND, darkcolor=BRAND)
    for o in ("Vertical", "Horizontal"):
        s.configure(o + ".TScrollbar", background=SAND, troughcolor=PARCHMENT, bordercolor=PARCHMENT,
                    lightcolor=SAND, darkcolor=SAND, arrowcolor=INK_SOFT, gripcount=0)
        s.map(o + ".TScrollbar", background=[("active", "#C9D3E0")])
    s.configure("TCheckbutton", background=CREAM, foreground=INK, indicatorbackground=WHITE,
                indicatorforeground=BRAND)
    s.map("TCheckbutton", indicatorbackground=[("selected", WHITE)], background=[("active", CREAM)])
    s.configure("TRadiobutton", background=CREAM, foreground=INK, indicatorforeground=BRAND)
    s.configure("TNotebook", background=CREAM, bordercolor=LINE)
    s.configure("TNotebook.Tab", background=PARCHMENT, foreground=INK_SOFT, padding=(12, 4), bordercolor=LINE)
    s.map("TNotebook.Tab", background=[("selected", WHITE)], foreground=[("selected", BRAND)])
    s.configure("TLabelframe", background=CREAM, bordercolor=LINE)
    s.configure("TLabelframe.Label", background=CREAM, foreground=INK_SOFT)


KINDS = {   # button kind -> (fill, hover, text, border); apply_look sets them for the look
    "primary": (BRAND, BRAND_HOVER, WHITE, BRAND),
    "outline": (WHITE, PARCHMENT, INK, BTN_EDGE),
    "quiet": ("transparent", PARCHMENT, INK, LINE),
    "danger": (BURGUNDY, "#CC3B40", WHITE, BURGUNDY),
    "waiting": (GOLD, "#F5B914", INK, "#F5B914"),
    "on": (SAGE, "#25A876", WHITE, SAGE),
}
_STYLE_KIND = {"Waiting.TButton": "waiting", "Accent.TButton": None, "Primary.TButton": None, "PastelRed.TButton": None}


class LButton(ctk.CTkButton):
    """A Likit pill button (fully round ends) that also understands the old calls of the main window:
    configure(style='Waiting.TButton') while it waits for clicks on the picture, configure(style='Accent.TButton')
    back, config(bg=, fg=) for toggles."""

    def __init__(self, master, text="", command=None, kind="outline", height=26, width=0, font=None, color=None,
                 hover=None, **kw):
        self.kind = kind
        if height < 30:
            height += 5                     # Thai letters are taller: without it they cover the edge of the button
        fill, hover_, txt, border = KINDS[kind]
        if color is not None:               # a main button in a colour of its own (the method's)
            fill, hover_, txt, border = color, hover or color, kw.pop("on", None) or WHITE, color
        else:
            kw.pop("on", None)
        hover = hover_
        self._own = (fill, hover, txt, border) if color is not None else None
        bg = kw.pop("bg_color", None)
        if bg is None:
            try:
                bg = master.cget("fg_color") if isinstance(master, ctk.CTkBaseClass) else master.cget("bg")
            except Exception:
                bg = CREAM
        super().__init__(master, text=text, command=command, height=height, width=width,
                         corner_radius=max(4, height // 2),
                         fg_color=fill, hover_color=hover, text_color=txt, border_color=border,
                         border_width=0 if kind in ("primary", "danger", "on") or color is not None else BW,
                         font=font or F(SZ["body"], "bold" if kind in ("primary", "danger") or color else "normal"),
                         bg_color=bg, **kw)

    def set_kind(self, kind):
        own = bool(self._own and kind == self.kind)
        fill, hover, txt, border = self._own if own else KINDS[kind]
        super().configure(fg_color=fill, hover_color=hover, text_color=txt, border_color=border,
                          border_width=0 if kind in ("primary", "danger", "on", "waiting") or own else BW)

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


# ---- the soft card shadow of Likit: a cool blue shadow and a thin contact line under it ----
# Likit's values (#1C4E80 24 %, blur 20, y +10, spread -6) are for its roomy pages; the cards of DropIX sit 6-12 px
# apart and the frames around them clip, so the shadow is the same colour, tighter: blur 12, y +5, spread -4.
SHADOW = (("#1C4E80", 0.20, 12, 5, -4), ("#0A0D12", 0.08, 3, 1.5, 0))
_SH_CACHE = {}


def _rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def _shadow_template(bg, rad):
    """The shadow of one card, square, composed on the page colour; corners and edges are cut from it (9 slices)."""
    s = EFF[0]
    key = (bg, rad, round(s, 3))
    if key in _SH_CACHE:
        return _SH_CACHE[key]
    from PIL import Image, ImageDraw, ImageFilter
    r = int(round(rad * s))
    m = 0
    for _, _, blur, dy, spread in SHADOW:
        sig = (blur * 0.57735 + 0.5) * s
        m = max(m, int(math.ceil(3 * sig + abs(dy * s) + max(0.0, spread * s))))
    n = 2 * (r + m) + 2
    W = n + 2 * m
    img = Image.new("RGB", (W, W), _rgb(bg))
    for col, a, blur, dy, spread in SHADOW:
        sig = (blur * 0.57735 + 0.5) * s
        sp, oy = spread * s, dy * s
        mask = Image.new("L", (W, W), 0)
        ImageDraw.Draw(mask).rounded_rectangle((m - sp, m - sp + oy, m + n - 1 + sp, m + n - 1 + sp + oy),
                                               radius=max(0, int(r + sp)), fill=int(round(255 * a)))
        mask = mask.filter(ImageFilter.GaussianBlur(sig))
        img = Image.composite(Image.new("RGB", (W, W), _rgb(col)), img, mask)
    _SH_CACHE[key] = (img, m, r)
    return _SH_CACHE[key]


def _stretch(img, W, H):
    """img (9-slice) to W x H: corners kept, the middle row / column repeated."""
    from PIL import Image

    def one(im, L):
        Wi, Hi = im.size
        c = Wi // 2
        a = min(c, L // 2)
        b = min(Wi - c - 1, L - a)
        out = Image.new(im.mode, (L, Hi))
        out.paste(im.crop((0, 0, a, Hi)), (0, 0))
        if b > 0:
            out.paste(im.crop((Wi - b, 0, Wi, Hi)), (L - b, 0))
        if L - a - b > 0:
            out.paste(im.crop((c, 0, c + 1, Hi)).resize((L - a - b, Hi)), (a, 0))
        return out
    im = one(img, W)
    return one(im.transpose(Image.TRANSPOSE), H).transpose(Image.TRANSPOSE)


def _parent_bg(master):
    try:
        if isinstance(master, ctk.CTkBaseClass):
            c = master.cget("fg_color")
            if c == "transparent":
                c = master.cget("bg_color")
        else:
            c = master.cget("bg")
        if isinstance(c, (list, tuple)):
            c = c[0]
        return c if isinstance(c, str) and c.startswith("#") and len(c) == 7 else None
    except Exception:
        return None


def soft_shadow(card_, radius=None):
    """Put Likit's card shadow under a CTkFrame that sits on the page. The shadow is a canvas behind the card (below
    every other widget of the same parent, so it shows only in the gaps) plus four corner pieces on the card's own
    canvas (the round corners would otherwise show the flat page colour). Cards on anything but the page: no shadow."""
    master = card_.master
    bg = _parent_bg(master)
    if bg is None or bg.upper() != CREAM.upper():
        return card_
    try:
        from PIL import ImageTk
    except ImportError:
        return card_
    rad = card_.cget("corner_radius") if radius is None else radius
    st = {"size": None, "job": None, "imgs": []}
    cv = tk.Canvas(master, bg=bg, highlightthickness=0, bd=0, takefocus=0)
    tk.Misc.lower(cv)                            # below every widget of this parent (a later shadow goes lower still)

    def build():
        st["job"] = None
        try:
            if not card_.winfo_exists():
                return
            if not card_.winfo_ismapped():
                cv.place_forget()
                return
            w, h = card_.winfo_width(), card_.winfo_height()
            if w < 4 or h < 4:
                return
            tmpl, m, r = _shadow_template(bg, rad)
            if st["size"] != (w, h):
                full = _stretch(tmpl, w + 2 * m, h + 2 * m)
                W, H = full.size
                cv.delete("all")
                st["imgs"] = []
                for box in ((0, 0, W, m), (0, m + h, W, H), (0, m, m, m + h), (m + w, m, W, m + h)):
                    im = ImageTk.PhotoImage(full.crop(box), master=cv)
                    st["imgs"].append(im)
                    cv.create_image(box[0], box[1], image=im, anchor="nw")
                cv.configure(width=W, height=H)
                c = card_._canvas
                c.delete("dx_sh")
                k = min(r + 1, w // 2, h // 2)
                for x0, y0 in ((0, 0), (w - k, 0), (0, h - k), (w - k, h - k)):
                    im = ImageTk.PhotoImage(full.crop((m + x0, m + y0, m + x0 + k, m + y0 + k)), master=c)
                    st["imgs"].append(im)
                    c.create_image(x0, y0, image=im, anchor="nw", tags="dx_sh")
                c.tag_lower("dx_sh")
                st["size"] = (w, h)
            cv.place(x=card_.winfo_x() - m, y=card_.winfo_y() - m)
        except tk.TclError:
            pass

    def later(e=None):
        if e is not None and e.widget is not card_:
            return
        if st["job"] is None:
            try:
                st["job"] = card_.after_idle(build)
            except tk.TclError:
                pass

    def gone(e):
        if e.widget is card_:
            try:
                cv.destroy()
            except tk.TclError:
                pass

    def hide(e):
        if e.widget is card_:
            try:
                cv.place_forget()
            except tk.TclError:
                pass

    orig_draw = card_._draw

    def _draw(no_color_updates=False):           # CustomTkinter lowers its own shapes when it draws them
        orig_draw(no_color_updates)
        try:
            card_._canvas.tag_lower("dx_sh")
        except tk.TclError:
            pass
    card_._draw = _draw
    tk.Misc.bind(card_, "<Configure>", later, "+")
    tk.Misc.bind(card_, "<Map>", later, "+")
    tk.Misc.bind(card_, "<Unmap>", hide, "+")
    tk.Misc.bind(card_, "<Destroy>", gone, "+")
    later()
    return card_


def card(master, tint=WHITE, radius=None, border=True, shadow=True, **kw):
    radius = RAD_CARD if radius is None else radius
    f = ctk.CTkFrame(master, fg_color=tint, corner_radius=radius, border_width=BW if border else 0,
                     border_color=CARD_EDGE, **kw)
    if shadow:
        soft_shadow(f)
    return f


def label(master, text="", size=11, weight="normal", color=INK, **kw):
    return ctk.CTkLabel(master, text=text, font=F(size, weight), text_color=color, **kw)


def tile(master, glyph, color, size=30):
    """The coloured rounded square with a mode glyph (as in the Likit home cards)."""
    return ctk.CTkLabel(master, text=glyph, width=size, height=size, corner_radius=max(4, int(size * 0.3)),
                        fg_color=color, text_color=WHITE, font=F(14, "bold"))


def chip(master, text, fill=PARCHMENT, color=INK, dot=None, **kw):
    t = ("●  " + text) if dot else text
    w = ctk.CTkLabel(master, text=t, fg_color=fill, text_color=color, corner_radius=11, height=22, font=F(10), **kw)
    w.configure(padx=8)
    return w
