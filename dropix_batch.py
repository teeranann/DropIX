"""
dropix_batch.py — Batch pendant-drop window for DropIX
Select several videos, give each a concentration, detect every drop, fit the frame at a chosen
fraction of the drop time with the full Young–Laplace profile, export CSV and plot the isotherm
(gamma versus ln c) with the two-line CMC and the Gibbs surface excess.
Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropIX).
"""
import os, re, csv, json, threading, queue, time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox
import numpy as np
import cv2
from PIL import Image, ImageTk
import dropix_pd as cpd
import dropix_theme as th

CONC_RE = re.compile(r"(\d+(?:\.\d+)?)\s*m?M", re.I)


def conc_from_name(name):
    """'SDS_1.5mM_IMG_4392.MOV' -> 1.5; 'SDS_6.0_IMG_4441.MOV' or '2.5.mp4' -> first decimal number; else nan."""
    base = os.path.splitext(os.path.basename(name))[0]
    m = CONC_RE.search(base)
    if m:
        return float(m.group(1))
    m = re.search(r"(?<![\dA-Za-z])(\d+\.\d+)(?![\d])", base)
    return float(m.group(1)) if m else float("nan")


class BatchWindow(tk.Frame):
    COLS = ("file", "conc", "status", "n", "gamma", "sd", "DE", "S")

    def __init__(self, master, app=None, theme=None):
        super().__init__(master, bg=(theme or {}).get("bg_main", "#FAF6EC"))
        self.title_text = "Batch pendant drop (full Young–Laplace fit)"
        self.app = app
        self.theme = theme or {}
        self.records = []        # per-drop dicts
        self.files = []          # dict(path, conc)
        self.q = queue.Queue()
        self.worker = None
        self.stop_flag = False
        self._build()
        self.after(150, self._poll)

    # ------------------------------------------------------------------ UI
    def _build(self):
        bg = self.theme.get("bg_st", "#FFF9E6")
        top = tk.Frame(self, bg=bg, padx=10, pady=6); top.pack(fill=tk.X, padx=8, pady=(4, 2))
        self.v_od = tk.StringVar(value="0.5"); self.v_drho = tk.StringVar(value="997.0"); self.v_frac = tk.StringVar(value="0.80")
        self.v_max = tk.StringVar(value="8"); self.v_rms = tk.StringVar(value="1.5"); self.v_T = tk.StringVar(value="298.15")
        self.v_crop = tk.BooleanVar(value=False); self.v_n = tk.StringVar(value="2"); self.v_mad = tk.BooleanVar(value=True)
        for lbl, var, w in [("Needle OD (mm)", self.v_od, 6), ("Δρ (kg/m³)", self.v_drho, 6), ("at drop age (0–1)", self.v_frac, 4),
                            ("drops per video", self.v_max, 4), ("max rms (px)", self.v_rms, 4), ("T (K)", self.v_T, 6),
                            ("Gibbs n", self.v_n, 3)]:
            tk.Label(top, text=lbl, bg=bg).pack(side=tk.LEFT, padx=(0, 4)); ttk.Entry(top, textvariable=var, width=w).pack(side=tk.LEFT, padx=(0, 14))
        top2 = tk.Frame(self, bg=bg); top2.pack(fill=tk.X, padx=8)
        cb = ttk.Checkbutton(top2, text="Only the crop box of the main window", variable=self.v_crop)
        cb.pack(side=tk.LEFT, padx=10)
        ttk.Checkbutton(top2, text="Leave out outlier drops (3 s.d.)", variable=self.v_mad).pack(side=tk.LEFT, padx=10)
        tk.Label(top2, text="drops per video 0 = all · Gibbs n 2 = ionic surfactant", bg=bg, fg="#64748B").pack(side=tk.LEFT, padx=10)
        if self.app is None or getattr(self.app, "last_crop_box", None) is None:
            cb.config(state=tk.DISABLED)

        self.split = tk.PanedWindow(self, orient=tk.HORIZONTAL, sashwidth=6, bg=self.cget("bg"))
        mid = tk.Frame(self.split)
        self.split.add(mid, width=th.PX(640))
        self.viewbox = tk.Frame(self.split, bg="#FFFFFF")
        self.split.add(self.viewbox)
        self.view_title = tk.Label(self.viewbox, text="Plots", bg="#FFFFFF", anchor="w", font=th.tkf("title", "bold"))
        self.view_title.pack(fill=tk.X, padx=10, pady=(6, 2))
        self.view_body = tk.Frame(self.viewbox, bg="#FFFFFF")
        self.view_body.pack(fill=tk.BOTH, expand=True)
        hint = tk.Label(self.view_body, text="Run the batch, then: Drops of a video · γ vs drop age · Isotherm & CMC. "
                 "They show here.", bg="#FFFFFF", fg="#64748B", anchor="nw", justify="left",
                 wraplength=th.PX(420))
        hint.pack(fill=tk.BOTH, padx=10, pady=10)
        self.view_body.bind("<Configure>", lambda e: hint.winfo_exists() and hint.configure(wraplength=max(80, e.width - 24)))
        btns = tk.Frame(mid); btns.pack(fill=tk.X, pady=4)
        ttk.Button(btns, text="➕ Add videos", command=self.add_videos).pack(side=tk.LEFT)
        ttk.Button(btns, text="➖ Remove", command=self.remove_selected).pack(side=tk.LEFT, padx=4)
        btns2 = tk.Frame(mid); btns2.pack(fill=tk.X, pady=(0, 4))
        tk.Label(btns2, text="conc (mM)").pack(side=tk.LEFT, padx=(0, 4))
        self.v_conc = tk.StringVar(); ttk.Entry(btns2, textvariable=self.v_conc, width=8).pack(side=tk.LEFT)
        ttk.Button(btns2, text="Set for selected", command=self.apply_conc).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns2, text="From file names", command=self.auto_conc).pack(side=tk.LEFT)
        self.btn_run = ttk.Button(btns, text="▶ Run batch", command=self.run); self.btn_run.pack(side=tk.RIGHT)
        self.btn_stop = ttk.Button(btns, text="■ Stop", command=self.stop, state=tk.DISABLED); self.btn_stop.pack(side=tk.RIGHT, padx=4)

        try:
            ttk.Style(self).configure("Treeview", rowheight=tkfont.nametofont("TkDefaultFont").metrics("linespace") + 8)
        except Exception:
            pass
        self.tree = ttk.Treeview(mid, columns=self.COLS, show="headings", height=12, selectmode="extended")
        heads = dict(file="video", conc="conc (mM)", status="status", n="n drops", gamma="γ (mN/m)", sd="s.d.", DE="DE (mm)", S="S")
        widths = dict(file=th.PX(200), conc=th.PX(70), status=th.PX(80), n=th.PX(50), gamma=th.PX(70), sd=th.PX(50),
                      DE=th.PX(60), S=th.PX(50))
        for c in self.COLS:
            self.tree.heading(c, text=heads[c]); self.tree.column(c, width=widths[c], anchor="center" if c != "file" else "w")
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True); sb.pack(side=tk.LEFT, fill=tk.Y)
        self.tree.bind("<Double-1>", lambda e: self.show_drops())

        bot = tk.Frame(self); bot.pack(fill=tk.BOTH, padx=8, pady=4)
        self.prog = ttk.Progressbar(bot, maximum=1.0); self.prog.pack(fill=tk.X)
        self.txt = tk.Text(bot, height=4, font=th.tkf("small", mono=True), relief=tk.FLAT, bg="#F8FAFC"); self.txt.pack(fill=tk.BOTH, expand=True, pady=4)
        out = tk.Frame(self); out.pack(fill=tk.X, padx=8, pady=(0, 8))
        ttk.Button(out, text="🔍 Drops of a video", command=self.show_drops).pack(side=tk.LEFT)
        ttk.Button(out, text="📉 γ vs drop age", command=self.plot_age).pack(side=tk.LEFT, padx=4)
        ttk.Button(out, text="📈 Isotherm & CMC", command=self.plot_isotherm, style="Primary.TButton").pack(side=tk.LEFT, padx=4)
        out2 = tk.Frame(self); out2.pack(fill=tk.X, padx=8, pady=(0, 8))
        ttk.Button(out2, text="💾 Drops CSV", command=self.save_drops).pack(side=tk.LEFT)
        ttk.Button(out2, text="💾 Summary CSV", command=self.save_summary).pack(side=tk.LEFT, padx=4)
        ttk.Button(out2, text="📋 Copy summary", command=self.copy_summary).pack(side=tk.LEFT, padx=4)
        ttk.Button(out2, text="💾 Save session", command=self.save_session).pack(side=tk.LEFT, padx=4)
        ttk.Button(out2, text="📂 Load session", command=self.load_session).pack(side=tk.LEFT, padx=4)
        self.lbl_cmc = tk.Label(self, text="", fg="blue", anchor="w", font=th.tkf("body", "bold"))
        # pack from the bottom up so that the result line and the buttons never fall outside the window; the table takes the rest
        for w in (mid, bot, out, out2): w.pack_forget()
        self.lbl_cmc.pack(side=tk.BOTTOM, fill=tk.X, padx=12, pady=(0, 6))
        out2.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(0, 6))
        out.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(0, 6))
        bot.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=4)
        self.split.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=8)

    def log(self, s):
        self.txt.insert(tk.END, time.strftime("%H:%M:%S ") + s + "\n"); self.txt.see(tk.END)

    # ------------------------------------------------------------------ file list
    def add_videos(self):
        paths = filedialog.askopenfilenames(parent=self, title="Select pendant-drop videos",
                                            filetypes=[("Video", "*.mov *.mp4 *.avi *.mkv *.MOV *.MP4"), ("All", "*.*")])
        for p in paths:
            if any(f["path"] == p for f in self.files):
                continue
            f = dict(path=p, conc=conc_from_name(p))
            self.files.append(f)
            self.tree.insert("", tk.END, iid=p, values=(os.path.basename(p), "" if np.isnan(f["conc"]) else f["conc"], "queued", "", "", "", "", ""))

    def remove_selected(self):
        for iid in self.tree.selection():
            self.tree.delete(iid); self.files = [f for f in self.files if f["path"] != iid]

    def apply_conc(self):
        try:
            c = float(self.v_conc.get())
        except ValueError:
            messagebox.showerror("DropIX", "Enter a concentration in mM", parent=self); return
        for iid in self.tree.selection():
            for f in self.files:
                if f["path"] == iid:
                    f["conc"] = c
            v = list(self.tree.item(iid, "values")); v[1] = c; self.tree.item(iid, values=v)

    def auto_conc(self):
        for f in self.files:
            f["conc"] = conc_from_name(f["path"])
            v = list(self.tree.item(f["path"], "values")); v[1] = "" if np.isnan(f["conc"]) else f["conc"]; self.tree.item(f["path"], values=v)

    # ------------------------------------------------------------------ run
    def _params(self):
        p = dict(od=float(self.v_od.get()), drho=float(self.v_drho.get()), frac=float(self.v_frac.get()),
                 max_cycles=int(float(self.v_max.get())), rms=float(self.v_rms.get()), T=float(self.v_T.get()), n=int(self.v_n.get()))
        p["crop"] = self.app.last_crop_box if (self.v_crop.get() and self.app is not None) else None
        return p

    def run(self):
        if not self.files:
            messagebox.showinfo("DropIX", "Add at least one video", parent=self); return
        try:
            prm = self._params()
        except ValueError as e:
            messagebox.showerror("DropIX", "Bad parameter: %s" % e, parent=self); return
        self.records = [r for r in self.records if r["video"] not in [f["path"] for f in self.files]]
        self.stop_flag = False
        self.btn_run.config(state=tk.DISABLED); self.btn_stop.config(state=tk.NORMAL)
        self.worker = threading.Thread(target=self._work, args=(list(self.files), prm), daemon=True); self.worker.start()

    def stop(self):
        self.stop_flag = True; self.log("stopping after the current frame ...")

    def _work(self, files, prm):
        for f in files:
            if self.stop_flag:
                break
            self.q.put(("status", f["path"], "running"))
            try:
                recs, cinfo = cpd.batch_video(f["path"], prm["od"], prm["drho"], prm["frac"], prm["max_cycles"], prm["crop"],
                                              progress=lambda p: self.q.put(("progress", p)), log=lambda s: self.q.put(("log", s)),
                                              label=os.path.basename(f["path"]), conc=f["conc"], stop=lambda: self.stop_flag)
                self.q.put(("result", f["path"], recs, prm["rms"]))
            except Exception as e:
                self.q.put(("log", "ERROR %s: %s" % (os.path.basename(f["path"]), e))); self.q.put(("status", f["path"], "error"))
        self.q.put(("done",))

    def _poll(self):
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "log":
                    self.log(m[1])
                elif m[0] == "progress":
                    self.prog["value"] = m[1]
                elif m[0] == "status":
                    v = list(self.tree.item(m[1], "values")); v[2] = m[2]; self.tree.item(m[1], values=v)
                elif m[0] == "result":
                    path, recs, rms = m[1], m[2], m[3]
                    self.records.extend(recs)
                    rows = cpd.summarise(recs, rms, 3.0 if self.v_mad.get() else None)
                    v = list(self.tree.item(path, "values"))
                    if rows:
                        w = rows[0]
                        v[2:] = ["done" if not w["n_rejected"] else "done (%d out)" % w["n_rejected"], w["n"], "%.2f" % w["gamma"], "%.2f" % w["sd"], "%.3f" % w["DE_mm"], "%.3f" % w["S"]]
                    else:
                        v[2] = "no fit"
                    self.tree.item(path, values=v)
                elif m[0] == "done":
                    self.btn_run.config(state=tk.NORMAL); self.btn_stop.config(state=tk.DISABLED); self.prog["value"] = 0
                    self.log("batch finished: %d drops fitted" % len(self.records))
                    f = getattr(self.app, "series_st", None)
                    if f is not None and self.records:
                        try:
                            f(self.records, "γ against drop age · %d drops" % len(self.records), "age_s", "drop age / s")
                        except Exception as e:
                            self.log("not sent to the main window: %s" % e)
        except queue.Empty:
            pass
        self.after(150, self._poll)

    # ------------------------------------------------------------------ outputs
    def _summary_rows(self):
        return cpd.summarise(self.records, float(self.v_rms.get()), 3.0 if self.v_mad.get() else None)

    def save_drops(self):
        if not self.records:
            messagebox.showinfo("DropIX", "No results yet", parent=self); return
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile="dropix_drops.csv")
        if not f:
            return
        keys = ["label", "conc_mM", "cycle_i", "n_cycles", "t", "t0", "t1", "cycle_s", "frac", "age_s", "gamma_fit", "gamma_A_exact",
                "gamma_A_goy", "DE_mm", "DS_mm", "S", "Bo", "R0_mm", "rms_px", "skipped", "px_per_mm", "needle_w_px", "n_rows", "cap_len_mm", "video"]
        with open(f, "w", newline="", encoding="utf8") as fh:
            w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore"); w.writeheader(); w.writerows(self.records)
        self.log("saved " + f)

    def save_summary(self):
        rows = self._summary_rows()
        if not rows:
            messagebox.showinfo("DropIX", "No results yet", parent=self); return
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile="dropix_summary.csv")
        if not f:
            return
        with open(f, "w", newline="", encoding="utf8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
        self.log("saved " + f)

    def copy_summary(self):
        rows = self._summary_rows()
        if not rows:
            return
        txt = "video\tconc (mM)\tn\trejected\tgamma (mN/m)\ts.d.\tDE (mm)\tS\tt of representative drop (s)\n" + "\n".join(
            "%s\t%s\t%d\t%d\t%.2f\t%.2f\t%.3f\t%.3f\t%.2f" % (r["label"], r["conc_mM"], r["n"], r["n_rejected"], r["gamma"], r["sd"], r["DE_mm"], r["S"], r["t_representative"]) for r in rows)
        self.clipboard_clear(); self.clipboard_append(txt); self.log("summary copied to clipboard")

    # ------------------------------------------------------------------ drop viewer, drop age, session
    def _selected_path(self):
        sel = self.tree.selection()
        if not sel:
            kids = self.tree.get_children()
            return kids[0] if len(kids) == 1 else None
        return sel[0]

    def _view(self, title):
        """An empty frame in the plot area on the right of the panel (the plots used to open new windows)."""
        for w in self.view_body.winfo_children():
            w.destroy()
        self.view_title.config(text=title)
        f = tk.Frame(self.view_body, bg="#FFFFFF")
        f.pack(fill=tk.BOTH, expand=True)
        return f

    def show_drops(self):
        """List every fitted drop of the selected video; click a drop to see its contour and fitted profile."""
        path = self._selected_path()
        recs = [r for r in self.records if r["video"] == path]
        if not path or not recs:
            messagebox.showinfo("DropIX", "Select a video that has results", parent=self); return
        rms = float(self.v_rms.get()); good = [r for r in recs if r["rms_px"] <= rms]
        km = cpd.keep_mask([r["gamma_fit"] for r in good], 3.0 if self.v_mad.get() else None)
        kept_ids = set(id(r) for r, k in zip(good, km) if k)
        win = self._view("Drops of " + os.path.basename(path))
        info = tk.Label(win, text="click a drop to see its contour (green) and the fitted Young–Laplace profile (red)", anchor="w", justify="left", font=th.tkf("small", mono=True))
        info.pack(side=tk.TOP, fill=tk.X, padx=8, pady=(6, 0))
        left = tk.Frame(win); left.pack(side=tk.LEFT, fill=tk.Y, padx=6, pady=6)
        cols = ("drop", "t", "age", "gamma", "rms", "status")
        tv = ttk.Treeview(left, columns=cols, show="headings", height=20)
        for c, w, h in zip(cols, (50, 70, 70, 90, 80, 150), ("drop", "t (s)", "age (s)", "γ (mN/m)", "rms (px)", "status")):
            tv.heading(c, text=h); tv.column(c, width=th.PX(w), anchor="center")
        tv.pack(fill=tk.Y, expand=True)
        for i, r in enumerate(recs):
            if r["rms_px"] > rms: st = "rejected: poor fit"
            elif id(r) not in kept_ids: st = "rejected: outlier"
            else: st = "kept"
            tv.insert("", tk.END, iid=str(i), values=(r["cycle_i"] + 1, "%.2f" % r["t"], "%.2f" % r["age_s"], "%.2f" % r["gamma_fit"], "%.2f" % r["rms_px"], st))
        cv = tk.Canvas(win, bg="white"); cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=6, pady=6)
        prm = self._params()

        def on_sel(_e=None):
            s = tv.selection()
            if not s: return
            r = recs[int(s[0])]
            try:
                vr = cpd.VideoReader(path); gray = vr.frame(int(round(r["t"] * vr.fps))); vr.close()
                if prm["crop"] is not None:
                    x1, y1, x2, y2 = prm["crop"]; gray = gray[y1:y2, x1:x2]
                res, prof = cpd.analyse_image(gray, prm["od"], prm["drho"])
                img = cv2.cvtColor(cpd.render_overlay(gray, prof, res), cv2.COLOR_BGR2RGB)
            except Exception as e:
                info.config(text="cannot render: %s" % e); return
            cw, ch = max(200, cv.winfo_width()), max(200, cv.winfo_height())
            k = min(cw / img.shape[1], ch / img.shape[0])
            im = Image.fromarray(cv2.resize(img, (int(img.shape[1] * k), int(img.shape[0] * k))))
            cv.tkimg = ImageTk.PhotoImage(im); cv.delete("all"); cv.create_image(cw // 2, ch // 2, image=cv.tkimg)
            info.config(text="γ %.2f mN/m   Bo %.3f   R0 %.3f mm   S %.3f   rms %.2f px   scale %.1f px/mm" % (
                res["gamma_fit"], res["Bo"], res["R0_mm"], res["S"], res["rms_px"], res["px_per_mm"]))
        tv.bind("<<TreeviewSelect>>", on_sel)

    def plot_age(self):
        """Surface tension of every kept drop against its age: shows whether the drops are slow enough."""
        if not self.records:
            messagebox.showinfo("DropIX", "No results yet", parent=self); return
        try:
            import matplotlib
            matplotlib.use("TkAgg")
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
        except Exception as e:
            messagebox.showinfo("DropIX", "matplotlib not available (%s)" % e, parent=self); return
        rms = float(self.v_rms.get()); sel = set(self.tree.selection())
        win = self._view("γ against drop age")
        fig = Figure(figsize=(6.4, 4.6), dpi=th.fig_dpi()); ax = fig.add_subplot(111)
        for f in self.files:
            if sel and f["path"] not in sel: continue
            rr = [r for r in self.records if r["video"] == f["path"] and r["rms_px"] <= rms]
            if len(rr) < 2: continue
            a = np.array([r["age_s"] for r in rr]); g = np.array([r["gamma_fit"] for r in rr])
            lab = os.path.basename(f["path"])[:22]
            if len(rr) >= 4 and a.max() - a.min() > 0.3:
                lab += "  (%+.2f mN/m per s)" % np.polyfit(a, g, 1)[0]
            ax.plot(a, g, "o", ms=6, mec="white", mew=0.6, label=lab)
        ax.set_xlabel("drop age at the analysed frame / s"); ax.set_ylabel("γ / mN m$^{-1}$"); ax.legend(fontsize=9, frameon=False)
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
        ax.set_title("A negative slope means the surface is still adsorbing: slow the feed", fontsize=9); fig.tight_layout()
        c = FigureCanvasTkAgg(fig, master=win); c.draw(); c.get_tk_widget().pack(fill=tk.BOTH, expand=True); NavigationToolbar2Tk(c, win).update()

    def save_session(self):
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".json", filetypes=[("DropIX batch session", "*.json")], initialfile="dropix_batch_session.json")
        if not f: return
        data = dict(dropix_batch_session=1, params={k: v.get() for k, v in (("od", self.v_od), ("drho", self.v_drho), ("frac", self.v_frac), ("max", self.v_max),
                    ("rms", self.v_rms), ("T", self.v_T), ("n", self.v_n))}, mad=bool(self.v_mad.get()),
                    files=[dict(path=x["path"], conc=None if np.isnan(x["conc"]) else x["conc"]) for x in self.files], records=self.records)
        with open(f, "w", encoding="utf8") as fh:
            json.dump(data, fh, indent=1)
        self.log("session saved: " + f)

    def load_session(self):
        f = filedialog.askopenfilename(parent=self, filetypes=[("DropIX batch session", "*.json")])
        if not f: return
        try:
            data = json.load(open(f, encoding="utf8")); assert any(data.get(k) for k in ("dropix_batch_session", "dropyod_batch_session", "yodyod_batch_session"))
        except Exception as e:
            messagebox.showerror("DropIX", "Not a DropIX batch session: %s" % e, parent=self); return
        for k, v in (("od", self.v_od), ("drho", self.v_drho), ("frac", self.v_frac), ("max", self.v_max), ("rms", self.v_rms), ("T", self.v_T), ("n", self.v_n)):
            if k in data.get("params", {}): v.set(data["params"][k])
        self.v_mad.set(bool(data.get("mad", True)))
        for iid in self.tree.get_children(): self.tree.delete(iid)
        self.files = [dict(path=x["path"], conc=float("nan") if x["conc"] is None else float(x["conc"])) for x in data["files"]]
        self.records = data["records"]
        rows = {r["label"]: r for r in self._summary_rows()}
        for x in self.files:
            w = rows.get(os.path.basename(x["path"]))
            vals = [os.path.basename(x["path"]), "" if np.isnan(x["conc"]) else x["conc"], "queued", "", "", "", "", ""]
            if w: vals[2:] = ["done" if not w["n_rejected"] else "done (%d out)" % w["n_rejected"], w["n"], "%.2f" % w["gamma"], "%.2f" % w["sd"], "%.3f" % w["DE_mm"], "%.3f" % w["S"]]
            self.tree.insert("", tk.END, iid=x["path"], values=vals)
        self.log("session loaded: %d videos, %d drops" % (len(self.files), len(self.records)))

    def plot_isotherm(self):
        rows = [r for r in self._summary_rows() if np.isfinite(r["conc_mM"]) and r["conc_mM"] > 0]
        if len(rows) < 5:
            messagebox.showinfo("DropIX", "Need at least 5 concentrations with results", parent=self); return
        c = np.array([r["conc_mM"] for r in rows]); g = np.array([r["gamma"] for r in rows]); sd = np.array([r["sd"] for r in rows])
        try:
            fit = cpd.two_line_cmc(c, g, None, float(self.v_T.get()), int(self.v_n.get()))
        except Exception as e:
            messagebox.showerror("DropIX", str(e), parent=self); return
        txt = "CMC = %.2f mM   dγ/dln c = %.1f ± %.1f mN/m   Γmax = %.2f µmol/m²   A = %.2f nm²   γ_CMC = %.1f   slope above CMC = %+.1f" % (
            fit["cmc"], fit["slope"], fit["slope_sd"], fit["Gmax"], fit["Amin"], fit["plateau"], fit["slope2"])
        self.lbl_cmc.config(text=txt); self.log(txt)
        warns = cpd.isotherm_warnings(c, g, fit)
        for w in warns: self.log("WARNING: " + w)
        if warns: messagebox.showwarning("DropIX — check the data", "\n\n".join(warns), parent=self)
        try:
            import matplotlib
            matplotlib.use("TkAgg")
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
        except Exception as e:
            messagebox.showinfo("DropIX", "matplotlib not available (%s); numbers are in the log" % e, parent=self); return
        win = self._view("Isotherm and CMC")
        fig = Figure(figsize=(6, 4.5), dpi=th.fig_dpi(), constrained_layout=True); ax = fig.add_subplot(111)
        ax.errorbar(c, g, yerr=sd, fmt="o", ms=7, mfc="#2b6ca3", mec="white", mew=0.8, ecolor="#2b6ca3", capsize=3)
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
        # two lines with free slopes: solid over the fitted points, dashed to the intersection (the CMC)
        l1 = lambda v: fit["intercept"] + fit["slope"] * np.log(v); l2 = lambda v: fit["intercept2"] + fit["slope2"] * np.log(v)
        for fn, a0, a1 in ((l1, c.min() * 0.9, fit["c_lo_end"]), (l2, fit["c_hi_start"], c.max() * 1.1)):
            cc = np.linspace(a0, a1, 40); ax.plot(cc, fn(cc), "-", color="0.25", lw=1.3)
        for fn, a0 in ((l1, fit["c_lo_end"]), (l2, fit["c_hi_start"])):
            cc = np.linspace(min(a0, fit["cmc"]), max(a0, fit["cmc"]), 20); ax.plot(cc, fn(cc), "--", color="0.25", lw=1.0, dashes=(3, 2))
        ax.plot([fit["cmc"]] * 2, [min(g.min(), fit["plateau"]) - 4, fit["plateau"]], ":", color="grey"); ax.set_xscale("log")
        ax.set_ylim(bottom=min(g.min(), fit["plateau"]) - 4)
        from matplotlib.ticker import LogLocator, FuncFormatter, NullFormatter
        ax.xaxis.set_major_locator(LogLocator(base=10, subs=(1.0, 2.0, 5.0))); ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: "%g" % v))
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_xlabel("c / mM"); ax.set_ylabel("γ / mN m$^{-1}$")
        ax.set_title("CMC %.2f mM   γ(CMC) %.1f mN/m\nΓmax %.2f µmol/m²   A %.2f nm²" % (fit["cmc"], fit["plateau"], fit["Gmax"], fit["Amin"]), fontsize=9)
        cv = FigureCanvasTkAgg(fig, master=win); cv.draw(); cv.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        NavigationToolbar2Tk(cv, win).update()


if __name__ == "__main__":
    root = tk.Tk(); root.geometry("1380x800")
    w = BatchWindow(root); w.pack(fill=tk.BOTH, expand=True); root.title("DropIX — " + w.title_text)
    root.mainloop()
