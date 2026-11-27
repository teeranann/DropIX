"""
dropyod_steps.py — the numbered steps on the left of the DropYod window

Each method has its own list of steps. A step is a card: a numbered circle (green ✓ when done, the method's colour
when it is the step to do now, grey when not reached yet), a title, one line of status (what was done: the file, the
frame, the result) and, when open, its buttons and settings. Clicking a step's title opens it; the window opens the
next step by itself when one is done.

Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropYod).
"""
import tkinter as tk

import customtkinter as ctk

import dropyod_theme as th


class Step:
    def __init__(self, rail, n, key, title, hint="", optional=False):
        self.rail, self.n, self.key, self.title, self.optional = rail, n, key, title, optional
        self.state = "todo"
        self.card = ctk.CTkFrame(rail.box, fg_color=th.WHITE, corner_radius=th.RAD, border_width=th.BW, border_color=th.LINE)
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
            self.card.configure(border_color=th.LINE, border_width=th.BW)
        elif state == "current":
            self.circle.configure(text=str(self.n), fg_color=color, text_color=th.MODES[self.rail.mode].get("on", th.WHITE))
            self.card.configure(border_color=color, border_width=th.BW + 1)
        else:
            self.circle.configure(text=str(self.n), fg_color=th.TODO, text_color=th.INK)
            self.card.configure(border_color=th.LINE, border_width=th.BW)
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
