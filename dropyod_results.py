"""
dropyod_results.py — the results column of the DropYod main window (Likit look)

The latest result as a tinted card (the number large, how it was found, a few stat tiles, the other details,
warnings) and the list of every result of this session (contact angle, surface tension, sliding angle), which can be
copied or saved as CSV.

Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropYod).
"""
import csv
import os
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import customtkinter as ctk

import dropyod_theme as th

KINDS = {                       # kind: (title, colour of the card, text on it) — each method in its own bright colour
    "CA": ("Contact angle", th.MODES["CA"]["tile"], th.WHITE),
    "ST": ("Surface tension", th.MODES["ST"]["tile"], th.WHITE),
    "SA": ("Sliding angle", th.MODES["SA"]["tile"], th.WHITE),
    "SA_none": ("Sliding angle", "#EF4444", th.WHITE),
    "none": ("No result yet", th.WHITE, th.INK_SOFT),
}
TABLE_INK = {"CA": th.MODES["CA"]["ink"], "ST": th.MODES["ST"]["ink"], "SA": th.MODES["SA"]["ink"], "SA_none": "#B91C1C"}
SESSION_COLS = (("n", "#", 22), ("kind", "", 28), ("value", "Result", 190), ("video", "Video", 200))
# (how, frame and time are in the copied / saved table)
N_TILES = 4
SHORT = {"CA": "θ", "ST": "γ", "SA": "SA", "SA_none": "SA"}


class ResultsPanel(ctk.CTkFrame):
    """Right column. show() puts a result on the card and adds it to the session list."""

    def __init__(self, master, on_copy_image=None, on_save_png=None, on_append_csv=None, methods_text="", width=430,
                 **kw):
        super().__init__(master, fg_color=th.CREAM, width=width, corner_radius=0)
        self.pack_propagate(False)
        # scrolls when a long result (several warnings) does not fit the window
        body = self.body = ctk.CTkScrollableFrame(self, fg_color=th.CREAM, corner_radius=0,
                                                  scrollbar_button_color=th.SAND)
        body.pack(fill=tk.BOTH, expand=True)
        # two columns when there is room (the latest result and the session | values over time), one when not
        self.colA = tk.Frame(body, bg=th.CREAM)
        self.colB = tk.Frame(body, bg=th.CREAM)
        body.grid_columnconfigure(0, weight=1, uniform="c")
        body.grid_columnconfigure(1, weight=0)
        self.wide = None
        self.methods_text = methods_text
        self.rows = []                  # every result of the session: dict with the keys of SESSION_COLS + "data"
        self.current = None

        th.label(self.colA, "Results", th.SZ["title"], "bold").pack(anchor="w", padx=4, pady=(0, 6))
        self.card = th.card(self.colA, KINDS["none"][2], border=True)
        self.card.pack(fill=tk.X)
        self.lbl_kind = th.LLabel(self.card, text="", font=th.F(th.SZ["body"], "bold"), anchor="w")
        self.lbl_kind.pack(fill=tk.X, padx=16, pady=(12, 0))
        self.lbl_big = th.LLabel(self.card, text="", font=th.F(th.SZ["number"] + 6, "bold"), anchor="w")
        self.lbl_big.pack(fill=tk.X, padx=16)
        self.lbl_sub = th.LLabel(self.card, text="", font=th.F(th.SZ["body"]), anchor="w", justify="left", wraplength=250)
        self.lbl_sub.pack(fill=tk.X, padx=16, pady=(0, 10))
        self.lbl_note = th.LLabel(self.card, text="", font=th.F(th.SZ["small"]), anchor="w", justify="left", wraplength=250)
        self.tiles_box = tk.Frame(self.card)
        self.tiles = []
        for k in range(N_TILES):
            t = ctk.CTkFrame(self.tiles_box, fg_color=th.WHITE, corner_radius=th.RAD, border_width=th.BW, border_color=th.LINE)
            v = th.LLabel(t, text="", font=th.F(th.SZ["body"] + 2, "bold"), anchor="w", text_color=th.INK)
            v.pack(fill=tk.X, padx=10, pady=(6, 0))
            n = th.LLabel(t, text="", font=th.F(th.SZ["small"]), anchor="w", text_color=th.INK_SOFT)
            n.pack(fill=tk.X, padx=10, pady=(0, 6))
            t.grid(row=k // 2, column=k % 2, sticky="ew", padx=(0 if k % 2 == 0 else 6, 0), pady=(0, 6))
            self.tiles.append((t, v, n))
        self.tiles_box.grid_columnconfigure(0, weight=1, uniform="t")
        self.tiles_box.grid_columnconfigure(1, weight=1, uniform="t")
        self.lbl_more = th.LLabel(self.card, text="", font=th.F(th.SZ["small"]), anchor="w", justify="left", text_color=th.INK_SOFT,
                                  wraplength=250)
        self.lbl_warn = th.LLabel(self.colA, text="", font=th.F(th.SZ["small"]), anchor="w", justify="left", fg_color="#FEF3C7",
                                  text_color="#92400E", corner_radius=th.RAD, wraplength=255)

        self.actions = tk.Frame(self.colA, bg=th.CREAM)
        self.actions.pack(fill=tk.X, pady=(8, 0))
        btns = [("Copy result", self.copy_current)]
        if on_copy_image:
            btns.append(("Copy picture", on_copy_image))
        if on_save_png:
            btns.append(("Save picture", on_save_png))
        for k, (t, cmd) in enumerate(btns):
            th.LButton(self.actions, t, cmd, "outline", height=30).grid(row=0, column=k, sticky="ew", padx=(0 if k == 0 else 4, 0))
            self.actions.grid_columnconfigure(k, weight=1, uniform="b")
        if on_append_csv:
            th.LButton(self.colA, "Append this result to a CSV file …", on_append_csv, "quiet", height=28).pack(fill=tk.X, pady=(6, 0))

        # values over time of the last whole-video analysis (every frame, sliding angle, batch)
        ot = self.over_card = th.card(self.colB, th.WHITE)
        ot.pack(fill=tk.BOTH, expand=True, pady=(0, 0))
        oh = tk.Frame(ot, bg=th.WHITE); oh.pack(fill=tk.X, padx=14, pady=(10, 2))
        th.label(oh, "Over time", th.SZ["title"], "bold").pack(side=tk.LEFT)
        self.lbl_series = th.LLabel(oh, text="", font=th.F(th.SZ["small"]), text_color=th.INK_SOFT, anchor="w")
        self.lbl_series.pack(side=tk.LEFT, padx=8)
        self.series_hint = th.LLabel(ot, text="Every frame (contact angle or surface tension), a sliding angle, or a batch "
                                              "puts its values against time here.", font=th.F(th.SZ["small"]),
                                     text_color=th.INK_SOFT, anchor="w", justify="left", wraplength=500)
        self.series_hint.pack(fill=tk.X, padx=14, pady=(0, 10))
        self.plot_box = tk.Frame(ot, bg=th.WHITE, height=th.PX(300))
        self.plot_box.pack_propagate(False)
        tb = self.series_table_box = tk.Frame(ot, bg=th.WHITE)
        self.stv = ttk.Treeview(tb, show="headings", height=12)
        ssy = ttk.Scrollbar(tb, orient=tk.VERTICAL, command=self.stv.yview)
        self.stv.configure(yscrollcommand=ssy.set)
        ssy.pack(side=tk.RIGHT, fill=tk.Y)
        self.stv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.series_btns = tk.Frame(ot, bg=th.WHITE)
        for k, (t, cmd) in enumerate((("Copy table", self.copy_series), ("Save CSV", self.save_series))):
            th.LButton(self.series_btns, t, cmd, "outline", height=30).grid(row=0, column=k, sticky="ew", padx=(0 if k == 0 else 4, 0))
            self.series_btns.grid_columnconfigure(k, weight=1, uniform="s")
        self.series = None
        self._series_fig = None

        sess = th.card(self.colA, th.WHITE)
        sess.pack(fill=tk.BOTH, expand=True, pady=(12, 0))
        sh = tk.Frame(sess, bg=th.WHITE); sh.pack(fill=tk.X, padx=14, pady=(10, 4))
        th.label(sh, "This session", th.SZ["title"], "bold").pack(side=tk.LEFT)
        self.lbl_count = th.LLabel(sh, text="", font=th.F(th.SZ["small"]), text_color=th.INK_SOFT)
        self.lbl_count.pack(side=tk.LEFT, padx=8)
        box = tk.Frame(sess, bg=th.WHITE); box.pack(fill=tk.BOTH, expand=True, padx=12)
        self.tv = ttk.Treeview(box, columns=[c[0] for c in SESSION_COLS], show="headings", height=9)
        for key, name, wd in SESSION_COLS:
            self.tv.heading(key, text=name)
            self.tv.column(key, width=th.PX(wd), anchor="w" if key in ("value", "video") else "center",
                           stretch=key == "video")
        for kind in ("CA", "ST", "SA", "SA_none"):
            self.tv.tag_configure(kind, foreground=TABLE_INK[kind])
        sx = ttk.Scrollbar(box, orient=tk.HORIZONTAL, command=self.tv.xview)
        self.tv.configure(xscrollcommand=sx.set)
        sx.pack(side=tk.BOTTOM, fill=tk.X)
        self.tv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.tv.bind("<<TreeviewSelect>>", self._on_select)
        r2 = tk.Frame(sess, bg=th.WHITE); r2.pack(fill=tk.X, padx=12, pady=(6, 4))
        for k, (t, cmd) in enumerate((("Copy table", self.copy_table), ("Save CSV", self.save_table),
                                      ("Clear", self.clear_table))):
            th.LButton(r2, t, cmd, "outline", height=28).grid(row=0, column=k, sticky="ew", padx=(0 if k == 0 else 4, 0))
            r2.grid_columnconfigure(k, weight=1, uniform="b")
        th.LButton(sess, "ⓘ  How it is calculated", self.show_methods, "quiet", height=28).pack(fill=tk.X, padx=12, pady=(0, 10))
        self.series = None
        self.set_wide(False)
        self.clear()

    # ------------------------------------------------------------------ card
    def set_wide(self, wide, force=False):
        """Two columns (result and session | over time) or one (stacked). Over time stays hidden until it has values."""
        if wide == self.wide and not force:
            return
        self.wide = wide
        self.colA.grid_forget(); self.colB.grid_forget()
        body = self.body
        if self.series is None:
            body.grid_columnconfigure(1, weight=0, uniform="")
            self.colA.grid(row=0, column=0, sticky="nsew")
            return
        if wide:
            body.grid_columnconfigure(1, weight=1, uniform="c")
            self.colA.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
            self.colB.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        else:
            body.grid_columnconfigure(1, weight=0, uniform="")
            self.colA.grid(row=0, column=0, sticky="nsew")
            self.colB.grid(row=1, column=0, sticky="nsew", pady=(12, 0))

    # ------------------------------------------------------------------ over time
    def show_series(self, kind, title, xlabel, x, curves, cols, rows, ylabel=""):
        """Values against time of one whole-video analysis. curves: (label, y values, colour, marker); cols: table
        headings; rows: table rows (tuples)."""
        self.series = dict(kind=kind, title=title, cols=list(cols), rows=[list(r) for r in rows])
        self.set_wide(bool(self.wide), force=True)          # the Over time card appears with its first values
        self.lbl_series.configure(text=title)
        self.series_hint.pack_forget()
        self.plot_box.pack(fill=tk.X, padx=8)
        self.series_table_box.pack(fill=tk.X, padx=12, pady=(6, 4))
        self.series_btns.pack(fill=tk.X, padx=12, pady=(2, 10))
        try:
            import matplotlib
            matplotlib.use("TkAgg")
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        except Exception:
            return
        for w in self.plot_box.winfo_children():
            w.destroy()
        fig = Figure(figsize=(5.2, 2.6), dpi=th.fig_dpi(), layout="constrained")
        ax = fig.add_subplot(111)
        for label, y, color, marker in curves:
            ax.plot(x, y, marker, ms=3, color=color, label=label, lw=1.2)
        ax.set_xlabel(xlabel, fontsize=10)
        if ylabel:
            ax.set_ylabel(ylabel, fontsize=10)
        ax.tick_params(labelsize=9)
        ax.ticklabel_format(axis="y", useOffset=False)      # 71.81, not +7.181e1 and 0.008
        ax.grid(alpha=0.25)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        if len(curves) > 1:
            ax.legend(fontsize=9, frameon=False)
        self._series_fig = fig
        cv = FigureCanvasTkAgg(fig, master=self.plot_box)
        cv.draw()
        cv.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self.stv.configure(columns=[str(k) for k in range(len(cols))])
        for k, c in enumerate(cols):
            self.stv.heading(str(k), text=c)
            self.stv.column(str(k), width=th.PX(70), anchor="center", stretch=True)
        self.stv.delete(*self.stv.get_children())
        for r in rows:
            self.stv.insert("", tk.END, values=["" if v is None else v for v in r])

    def _series_text(self):
        s = self.series
        return "\n".join(["\t".join(s["cols"])] + ["\t".join("" if v is None else str(v) for v in r) for r in s["rows"]])

    def copy_series(self):
        if not self.series:
            return
        self.clipboard_clear()
        self.clipboard_append(self._series_text())

    def save_series(self):
        if not self.series:
            return
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                         initialfile="dropyod_over_time_%s.csv" % time.strftime("%Y%m%d"))
        if f:
            with open(f, "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.writer(fh)
                w.writerow(["# " + self.series["title"]])
                w.writerow(self.series["cols"])
                w.writerows(self.series["rows"])

    def clear(self, text="Choose a method on the left, open a video and run it."):
        """Empty card (the session list is kept)."""
        self.current = None
        self._card("none", "–", text, [], [])

    def _card(self, kind, big, sub, details, warnings, note=""):
        title, card, txt = KINDS.get(kind, KINDS["none"])
        if not th.CARD_SOLID and kind in th.MODES:            # a light tint with the number in the method's colour
            card, txt = th.MODES[kind]["tint"], th.MODES[kind]["ink"]
        soft = "#EEF2F7" if txt == th.WHITE else th.INK_SOFT
        self.card.configure(fg_color=card)
        self.tiles_box.configure(bg=card)
        for w in (self.lbl_kind, self.lbl_big, self.lbl_sub, self.lbl_more, self.lbl_note):
            w.configure(fg_color=card)
        self.lbl_kind.configure(text=title, text_color=soft)
        self.lbl_big.configure(text=big, text_color=txt)
        self.lbl_sub.configure(text=sub, text_color=soft if txt == th.WHITE else th.INK_SOFT)
        self.lbl_more.configure(text_color=soft)
        tiles, more = details[:N_TILES], details[N_TILES:]
        self.lbl_note.pack_forget()
        if note:                                    # how the value was found (the method, in one or two lines)
            self.lbl_note.configure(text="ⓘ  " + note, text_color=soft)
            self.lbl_note.pack(fill=tk.X, padx=16, pady=(0, 10), after=self.lbl_sub)
        self.tiles_box.pack_forget()
        self.lbl_more.pack_forget()
        if tiles:
            self.tiles_box.pack(fill=tk.X, padx=12, pady=(0, 8))
        for k, (t, v, n) in enumerate(self.tiles):
            if k < len(tiles):
                v.configure(text=str(tiles[k][1]))
                n.configure(text=str(tiles[k][0]))
                t.grid()
            else:
                t.grid_remove()
        if more:
            self.lbl_more.configure(text="\n".join("%s:  %s" % kv for kv in more))
            self.lbl_more.pack(fill=tk.X, padx=16, pady=(0, 12))
        if warnings:
            self.lbl_warn.configure(text="\n".join("⚠  " + w for w in warnings))
            self.lbl_warn.pack(fill=tk.X, pady=(8, 0), ipady=6, after=self.card)
        else:
            self.lbl_warn.pack_forget()

    def show(self, kind, big, sub="", details=(), warnings=(), value="", how="", video="", frame="", t="", data=None,
             add=True, note=""):
        """A result: kind CA / ST / SA / none; big: the number as text; sub: one line under it; details: (name, value)
        pairs; warnings: strings. add: also a row of the session table (value, how, video, frame, t; data: the numbers
        for the CSV)."""
        self._card(kind, big, sub, list(details), list(warnings), note)
        self.current = dict(kind=kind, big=big, sub=sub, details=list(details), warnings=list(warnings), note=note,
                            value=value or big,
                            how=how or sub, video=video, frame=frame, time=t, data=dict(data or {}),
                            clock=time.strftime("%H:%M:%S"))
        if add:
            self.current["n"] = len(self.rows) + 1
            self.rows.append(self.current)
            self.tv.insert("", tk.END, iid=str(len(self.rows) - 1),
                           values=[self.current["n"], SHORT.get(kind, ""), self.current["value"], video],
                           tags=(kind,))
            self.tv.see(str(len(self.rows) - 1))
            self.lbl_count.configure(text="%d result%s" % (len(self.rows), "" if len(self.rows) == 1 else "s"))

    def _on_select(self, _e=None):
        sel = self.tv.selection()
        if sel:
            r = self.rows[int(sel[0])]
            self.current = r
            self._card(r["kind"], r["big"], r["sub"], r["details"], r["warnings"], r.get("note", ""))

    # ------------------------------------------------------------------ output
    @staticmethod
    def _text(r):
        lines = ["%s: %s" % (KINDS.get(r["kind"], KINDS["none"])[0], r["big"])]
        if r["sub"]:
            lines.append(r["sub"])
        lines += ["%s\t%s" % kv for kv in r["details"]]
        lines += ["! " + w for w in r["warnings"]]
        if r["video"]:
            lines.append("video\t%s\tframe\t%s\ttime\t%s" % (r["video"], r["frame"], r["time"]))
        return "\n".join(lines)

    def copy_current(self):
        if not self.current:
            messagebox.showinfo("DropYod", "No result yet", parent=self); return
        self.clipboard_clear()
        self.clipboard_append(self._text(self.current))

    BASE_FIELDS = ("n", "method", "result", "how", "video", "frame", "time", "clock")

    def _data(self, r):
        """The numbers of a result, named by method (ca_*, st_*, sa_*) so that different methods and the base columns
        do not overwrite one another in one table."""
        pre = r["kind"].split("_")[0].lower() + "_"
        return {(k if k.startswith(pre) else pre + k): v for k, v in r["data"].items() if k != "video"}

    def _table_fields(self):
        keys = []
        for r in self.rows:
            for k in self._data(r):
                if k not in keys:
                    keys.append(k)
        return list(self.BASE_FIELDS) + keys

    def _table_rows(self):
        for r in self.rows:
            row = dict(n=r["n"], method=KINDS.get(r["kind"], KINDS["none"])[0], result=r["value"], how=r["how"],
                       video=r["video"], frame=r["frame"], time=r["time"], clock=r["clock"])
            row.update(self._data(r))
            yield row

    def copy_table(self):
        if not self.rows:
            messagebox.showinfo("DropYod", "No results yet", parent=self); return
        f = self._table_fields()
        lines = ["\t".join(f)] + ["\t".join(str(row.get(k, "")) for k in f) for row in self._table_rows()]
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))

    def save_table(self):
        if not self.rows:
            messagebox.showinfo("DropYod", "No results yet", parent=self); return
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                         initialfile="dropyod_session_%s.csv" % time.strftime("%Y%m%d"))
        if not f:
            return
        self.write_table(f)

    def write_table(self, f):
        fields = self._table_fields()
        with open(f, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            for row in self._table_rows():
                w.writerow(row)

    def clear_table(self):
        if self.rows and not messagebox.askyesno("DropYod", "Remove the %d results of this session from the table?"
                                                 % len(self.rows), parent=self):
            return
        self.rows = []
        self.tv.delete(*self.tv.get_children())
        self.lbl_count.configure(text="")

    def show_methods(self):
        w = tk.Toplevel(self)
        w.title("DropYod — how it is calculated")
        w.geometry("820x760")
        t = tk.Text(w, wrap="none", font=("Consolas", 10))
        sy = ttk.Scrollbar(w, orient=tk.VERTICAL, command=t.yview)
        t.configure(yscrollcommand=sy.set)
        sy.pack(side=tk.RIGHT, fill=tk.Y)
        t.pack(fill=tk.BOTH, expand=True)
        t.insert(tk.END, self.methods_text)
        t.config(state=tk.DISABLED)
