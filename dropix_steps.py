"""
dropix_steps.py — the numbered steps on the left of the DropIX window

Each method has its own list of steps. A step is a card: a numbered circle (green ✓ when done, the method's colour
when it is the step to do now, grey when not reached yet), a title, one line of status (what was done: the file, the
frame, the result) and, when open, its buttons and settings. Clicking a step's title opens it; the window opens the
next step by itself when one is done.

Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropIX).
"""
import os
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

import dropix_theme as th

_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def glyph_image(glyph, color, px, scale=4):
    """A mode glyph drawn in the middle of a px-by-px picture (a CTkImage). Drawn, not typed: in a label the emoji
    and the symbols come from fall-back fonts that sit higher or lower than the text."""
    n = px * scale
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if glyph == "⟋":                    # sliding angle: a rising line, drawn (Windows 7 fonts have no U+27CB)
        w = max(2, int(n * 0.11))
        d.line((n * 0.2, n * 0.8, n * 0.8, n * 0.2), fill=color, width=w)
        for x, y in ((n * 0.2, n * 0.8), (n * 0.8, n * 0.2)):
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=color)
        im = im.resize((px * 2, px * 2), Image.LANCZOS)
        return ctk.CTkImage(light_image=im, dark_image=im, size=(px, px))
    font = None
    for f in ("seguisym.ttf", "seguiemj.ttf"):
        try:
            ft = ImageFont.truetype(os.path.join(_FONTS, f), int(n * 0.86))
            if ft.getmask(glyph).getbbox():
                font = ft
                break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()
    x0, y0, x1, y1 = d.textbbox((0, 0), glyph, font=font)
    d.text(((n - (x1 - x0)) / 2 - x0, (n - (y1 - y0)) / 2 - y0), glyph, font=font, fill=color)
    im = im.resize((px * 2, px * 2), Image.LANCZOS)
    return ctk.CTkImage(light_image=im, dark_image=im, size=(px, px))


class MethodButton(ctk.CTkFrame):
    """One method to choose, at the top of the steps: an icon tile, the name and one line of what it measures.
    Chosen: filled with the method's colour."""

    def __init__(self, master, mode, sub, command):
        self.mode, self.m = mode, th.MODES[mode]
        super().__init__(master, fg_color=th.WHITE, corner_radius=th.RAD_CARD, border_width=th.BW,
                         border_color=th.CARD_EDGE, cursor="hand2")
        th.soft_shadow(self)
        self.grid_columnconfigure(1, weight=1)
        on_ink = self.m.get("on", th.WHITE)
        self.img_off = glyph_image(self.m["icon"], self.m["ink"], 24)
        self.img_on = glyph_image(self.m["icon"], on_ink, 24)
        self.icon = ctk.CTkLabel(self, text="", image=self.img_off, width=40, height=40, corner_radius=12,
                                 fg_color=self.m["tint"])
        self.icon.grid(row=0, column=0, rowspan=2, padx=(10, 12), pady=8)
        self.lbl_name = ctk.CTkLabel(self, text=self.m["name"], anchor="w", font=th.F(th.SZ["body"], "bold"),
                                     text_color=th.INK, height=18)
        self.lbl_name.grid(row=0, column=1, sticky="sew", pady=(8, 0))
        self.lbl_sub = ctk.CTkLabel(self, text=sub, anchor="w", font=th.F(th.SZ["small"]), text_color=th.INK_SOFT,
                                    height=16)
        self.lbl_sub.grid(row=1, column=1, sticky="new", pady=(0, 8))
        self.lbl_go = ctk.CTkLabel(self, text="›", width=20, font=th.F(16, "bold"), text_color=th.INK_SOFT)
        self.lbl_go.grid(row=0, column=2, rowspan=2, padx=(0, 10))
        self.on = False
        for w in (self, self.icon, self.lbl_name, self.lbl_sub, self.lbl_go):
            w.bind("<Button-1>", lambda e: command())
            w.bind("<Enter>", lambda e: self._hover(True))
            w.bind("<Leave>", lambda e: self._hover(False))
            if w is not self:
                w.configure(cursor="hand2")

    def _hover(self, inside):
        """A gentle tint step (Likit), never a jump."""
        if not self.on:
            self.configure(fg_color=th.PARCHMENT if inside else th.WHITE,
                           border_color=self.m["tile"] if inside else th.CARD_EDGE)

    def set_on(self, on):
        self.on = on
        if on:            # Likit's chosen item: a soft pill in the method's wash, ink text, the strong icon tile
            self.configure(fg_color=self.m["tint"], border_color=self.m["tile"])
            self.icon.configure(fg_color=self.m["tile"], image=self.img_on)
            self.lbl_name.configure(text_color=th.INK)
            self.lbl_sub.configure(text_color=self.m["ink"])
            self.lbl_go.configure(text_color=self.m["ink"])
        else:
            self.configure(fg_color=th.WHITE, border_color=th.CARD_EDGE)
            self.icon.configure(fg_color=self.m["tint"], image=self.img_off)
            self.lbl_name.configure(text_color=th.INK)
            self.lbl_sub.configure(text_color=th.INK_SOFT)
            self.lbl_go.configure(text_color=th.INK_SOFT)


class Step:
    def __init__(self, rail, n, key, title, hint="", optional=False):
        self.rail, self.n, self.key, self.title, self.optional = rail, n, key, title, optional
        self.state = "todo"
        self.card = ctk.CTkFrame(rail.box, fg_color=th.WHITE, corner_radius=th.RAD_CARD, border_width=th.BW,
                                 border_color=th.CARD_EDGE)
        th.soft_shadow(self.card)
        self.card.pack(fill=tk.X, pady=(0, 8))
        head = tk.Frame(self.card, bg=th.WHITE, cursor="hand2")
        head.pack(fill=tk.X, padx=10, pady=(8, 6))
        self.circle = ctk.CTkLabel(head, text=str(n), width=24, height=24, corner_radius=12, fg_color=th.TODO,
                                   text_color=th.INK, font=th.F(th.SZ["small"], "bold"))
        self.circle.pack(side=tk.LEFT, anchor="n")
        txt = tk.Frame(head, bg=th.WHITE, cursor="hand2"); txt.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(10, 0))
        self.lbl_title = th.LLabel(txt, text=title + ("  (optional)" if optional else ""), anchor="w",
                                   font=th.F(th.SZ["body"], "bold"), text_color=th.INK)
        self.lbl_title.pack(fill=tk.X)
        self.lbl_status = th.LLabel(txt, text=hint, anchor="w", justify="left", font=th.F(th.SZ["small"]),
                                    text_color=th.INK_SOFT, wraplength=230)
        self.lbl_status.pack(fill=tk.X)
        self.hint = hint
        for w in (head, txt, self.circle, self.lbl_title, self.lbl_status):
            w.bind("<Button-1>", lambda e: self.rail.open(self.key))
        self.body = tk.Frame(self.card, bg=th.WHITE)
        self.is_open = False

    def show_body(self, on):
        if on and not self.is_open:
            self.body.pack(fill=tk.X, padx=12, pady=(0, 10))
        elif not on and self.is_open:
            self.body.pack_forget()
        self.is_open = on

    def set_state(self, state, status=None):
        """todo / current / done."""
        self.state = state
        color = self.rail.color
        if state == "done":
            self.circle.configure(text="✓", fg_color=th.SAGE, text_color=th.WHITE)
            self.card.configure(border_color=th.CARD_EDGE, border_width=th.BW)
        elif state == "current":
            self.circle.configure(text=str(self.n), fg_color=color, text_color=th.MODES[self.rail.mode].get("on", th.WHITE))
            self.card.configure(border_color=color, border_width=th.BW + 1)
        else:
            self.circle.configure(text=str(self.n), fg_color=th.TODO, text_color=th.INK)
            self.card.configure(border_color=th.CARD_EDGE, border_width=th.BW)
        if status is not None:
            self.lbl_status.configure(text=status or self.hint)


class StepRail(ctk.CTkScrollableFrame):
    """The steps of one method. add() a step, then fill its .body with buttons."""

    def __init__(self, master, mode, **kw):
        super().__init__(master, fg_color=th.CREAM, corner_radius=0, scrollbar_button_color=th.SAND, **kw)
        self.mode = mode
        self.color = th.MODES[mode]["tile"]
        self.box = self
        self.steps = {}
        self.order = []

    def add(self, key, title, hint="", optional=False):
        s = Step(self, len(self.order) + 1, key, title, hint, optional)
        self.steps[key] = s
        self.order.append(key)
        return s

    def open(self, key, only=True):
        """Open a step (and close the others)."""
        for k, s in self.steps.items():
            if k == key:
                s.show_body(True)
            elif only:
                s.show_body(False)

    def done(self, key, status=None, go_next=True):
        """Mark a step done; the next step not done becomes the step to do now and opens."""
        s = self.steps.get(key)
        if s is None:
            return
        s.set_state("done", status)
        if go_next:
            self.point_next()

    def point_next(self):
        nxt = next((k for k in self.order if self.steps[k].state != "done" and not self.steps[k].optional), None)
        for k in self.order:
            st = self.steps[k]
            if st.state != "done":
                st.set_state("current" if k == nxt else "todo")
        if nxt is not None:
            self.open(nxt)

    def status(self, key, text):
        s = self.steps.get(key)
        if s is not None:
            s.lbl_status.configure(text=text)

    def reset(self, key, status=None):
        s = self.steps.get(key)
        if s is not None:
            s.set_state("todo", status if status is not None else s.hint)
