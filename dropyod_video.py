"""
dropyod_video.py — contact angle of every frame of a video, for DropYod

The baseline, the drop edge and the angle are found automatically in each frame (dropyod_ca). The crop, turn and
brightness / contrast of the main window are applied to every frame, so set those once on one frame. Results: a table,
a plot of the angle against time and a CSV file.
Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropYod).
"""
import csv
import math
import os
import queue
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox

import cv2
import numpy as np
from PIL import Image, ImageTk

import dropyod_ca as cca
import dropyod_theme as th

BASE_AUTO_ONCE = "Auto: found once for the whole video (sample does not move)"
BASE_AUTO_EACH = "Auto: found again in every frame"
BASE_MAIN = "From the main window (B1, B2 after Apply Baseline)"


def draw_result(gray, r, scale=1.0):
    """BGR picture with the baseline (blue), edge points (green), fitted curve (red), tangents (purple) and angles."""
    im = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR) if gray.ndim == 2 else gray.copy()
    h, w = im.shape[:2]
    if r.get("baseline"):
        m, c = r["baseline"]
        cv2.line(im, (0, int(round(c))), (w, int(round(m * w + c))), (255, 121, 41), 1, cv2.LINE_AA)
    for p in np.asarray(r.get("edge", np.zeros((0, 2))))[::2]:
        cv2.circle(im, (int(round(p[0])), int(round(p[1]))), 1, (83, 200, 0), -1)
    for cc in r.get("curves", []):
        if len(cc) > 1:
            cv2.polylines(im, [np.round(cc).astype(np.int32).reshape(-1, 1, 2)], False, (0, 0, 213), 1, cv2.LINE_AA)
    if r.get("ok") and r.get("contact_left") and r.get("tan_left"):
        L = 0.25 * max(40.0, r.get("width_px", 100.0))
        for side in ("left", "right"):
            (x, y), (tx, ty) = r["contact_" + side], r["tan_" + side]
            cv2.arrowedLine(im, (int(x), int(y)), (int(x + L * tx), int(y + L * ty)), (255, 77, 124), 2, cv2.LINE_AA,
                            tipLength=0.15)
            cv2.circle(im, (int(x), int(y)), 4, (0, 235, 255), -1)
    txt = ("L %.1f  R %.1f  mean %.1f deg" % (r["left"], r["right"], r["mean"])) if r.get("ok") else r.get("message", "")
    fs = max(0.5, w / 1100.0)
    cv2.putText(im, txt, (10, int(30 * fs + 6)), cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 255, 255), 4, cv2.LINE_AA)
    cv2.putText(im, txt, (10, int(30 * fs + 6)), cv2.FONT_HERSHEY_SIMPLEX, fs, (40, 0, 200) if r.get("ok") else (0, 0, 0),
                2, cv2.LINE_AA)
    return im


class VideoCAWindow(tk.Frame):
    COLS = ("frame", "t", "left", "right", "mean", "base", "height", "volume", "note")

    def __init__(self, master, app=None, theme=None, path=None):
        super().__init__(master, bg=(theme or {}).get("bg_main", "#FAF6EC"))
        self.title_text = "Contact angle of every frame (automatic)"
        self.app = app
        self.theme = theme or {}
        self.path = path or (getattr(app, "video_path", None) if app is not None else None)
        self.records = []
        self.info = {}
        self.q = queue.Queue()
        self.worker = None
        self.stop_flag = False
        self._preview_t = 0.0
        self._build()
        self.after(150, self._poll)

    # ------------------------------------------------------------------ UI
    def _build(self):
        bg = self.theme.get("bg_ca", "#FBF4FF")
        top = tk.LabelFrame(self, text="Video and settings", bg=bg, padx=6, pady=4)
        top.pack(side=tk.TOP, fill=tk.X, padx=8, pady=6)
        r0 = tk.Frame(top, bg=bg); r0.pack(fill=tk.X)
        ttk.Button(r0, text="📂 Video …", command=self.pick_video).pack(side=tk.LEFT)
        self.lbl_path = tk.Label(r0, text=self._path_text(), bg=bg, anchor="w", font=th.tkf("small", "bold"))
        self.lbl_path.pack(side=tk.LEFT, padx=8, fill=tk.X, expand=True)
        r1 = tk.Frame(top, bg=bg); r1.pack(fill=tk.X, pady=3)
        tk.Label(r1, text="Method", bg=bg).pack(side=tk.LEFT)
        self.v_method = tk.StringVar(value=getattr(getattr(self.app, "fit_method", None), "get", lambda: "Young-Laplace")())
        if self.v_method.get() not in cca.METHODS:
            self.v_method.set("Young-Laplace")
        ttk.Combobox(r1, textvariable=self.v_method, values=cca.METHODS, width=14, state="readonly").pack(side=tk.LEFT, padx=(2, 12))
        self.v_every = tk.StringVar(value="1"); self.v_start = tk.StringVar(value="1"); self.v_end = tk.StringVar(value="")
        for lbl, var, wd in (("every", self.v_every, 4), ("frame(s), from frame", self.v_start, 6), ("to", self.v_end, 6)):
            tk.Label(r1, text=lbl, bg=bg).pack(side=tk.LEFT, padx=(4, 2))
            ttk.Entry(r1, textvariable=var, width=wd).pack(side=tk.LEFT)
        tk.Label(r1, text="(empty = to the end)", bg=bg, fg="#666").pack(side=tk.LEFT, padx=4)
        lbl_fit = tk.Label(top, text="", bg=bg, fg="#475569", anchor="w", justify="left")
        lbl_fit.pack(fill=tk.X, pady=(0, 3))
        show_fit = lambda *a: lbl_fit.config(text="ⓘ  %s: %s" % (self.v_method.get(), cca.METHOD_INFO.get(self.v_method.get(), "")))
        self.v_method.trace_add("write", show_fit)
        show_fit()
        r2 = tk.Frame(top, bg=bg); r2.pack(fill=tk.X, pady=3)
        tk.Label(r2, text="Baseline", bg=bg).pack(side=tk.LEFT)
        has_main = self.app is not None and getattr(self.app, "baseline_params", None) is not None
        self.v_base = tk.StringVar(value=BASE_MAIN if has_main else BASE_AUTO_ONCE)
        vals = [BASE_AUTO_ONCE, BASE_AUTO_EACH] + ([BASE_MAIN] if has_main else [])
        ttk.Combobox(r2, textvariable=self.v_base, values=vals, width=52, state="readonly").pack(side=tk.LEFT, padx=(2, 12))
        has_crop = self.app is not None and getattr(self.app, "last_crop_box", None) is not None
        self.v_main = tk.BooleanVar(value=has_crop)
        cb = tk.Checkbutton(r2, text="use the crop, turn and brightness of the main window", variable=self.v_main, bg=bg)
        cb.pack(side=tk.LEFT)
        if not has_crop:
            cb.config(state=tk.DISABLED)
        r3 = tk.Frame(top, bg=bg); r3.pack(fill=tk.X, pady=3)
        tk.Label(r3, text="Scale (px/mm, optional)", bg=bg).pack(side=tk.LEFT)
        sc = getattr(self.app, "scale_factor", None) if self.app is not None else None
        self.v_scale = tk.StringVar(value=("%.3f" % sc) if sc else "")
        ttk.Entry(r3, textvariable=self.v_scale, width=9).pack(side=tk.LEFT, padx=(2, 4))
        tk.Label(r3, text="gives the base diameter and height in mm and the drop volume in µL", bg=bg, fg="#666").pack(side=tk.LEFT)
        self.btn_run = ttk.Button(r3, text="▶ Analyze all frames", command=self.run)
        self.btn_run.pack(side=tk.RIGHT)
        self.btn_stop = ttk.Button(r3, text="■ Stop", command=self.stop, state=tk.DISABLED)
        self.btn_stop.pack(side=tk.RIGHT, padx=4)

        out = tk.Frame(self); out.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(0, 8))
        ttk.Button(out, text="💾 Save CSV", command=self.save_csv).pack(side=tk.LEFT)
        ttk.Button(out, text="📋 Copy table", command=self.copy_table).pack(side=tk.LEFT, padx=4)
        ttk.Button(out, text="🖼 Save plot PNG", command=self.save_plot).pack(side=tk.LEFT, padx=4)
        ttk.Button(out, text="👁 Show selected frame", command=self.show_selected).pack(side=tk.LEFT, padx=4)
        self.lbl_sum = tk.Label(self, text="", fg="blue", anchor="w", font=th.tkf("body", "bold"))
        self.lbl_sum.pack(side=tk.BOTTOM, fill=tk.X, padx=12, pady=(0, 4))
        self.prog = ttk.Progressbar(self, maximum=1.0)
        self.prog.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=2)

        body = tk.PanedWindow(self, orient=tk.HORIZONTAL, sashwidth=4)
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=8)
        left = tk.PanedWindow(body, orient=tk.VERTICAL, sashwidth=4); body.add(left, width=th.PX(620))
        self.cv = tk.Canvas(left, bg="black", highlightthickness=0)
        left.add(self.cv, height=300)
        self.plot_frame = tk.Frame(left)
        left.add(self.plot_frame, height=280)
        right = tk.Frame(body); body.add(right)
        try:
            ttk.Style(self).configure("Treeview", rowheight=tkfont.nametofont("TkDefaultFont").metrics("linespace") + 6)
        except Exception:
            pass
        self.tree = ttk.Treeview(right, columns=self.COLS, show="headings", selectmode="browse")
        heads = dict(frame="frame", t="t (s)", left="θ left (°)", right="θ right (°)", mean="θ mean (°)", base="base",
                     height="height", volume="volume", note="note")
        widths = dict(frame=55, t=65, left=75, right=75, mean=75, base=85, height=80, volume=80, note=300)
        for c in self.COLS:
            self.tree.heading(c, text=heads[c])
            self.tree.column(c, width=widths[c], anchor="center" if c != "note" else "w", stretch=(c == "note"))
        sb = ttk.Scrollbar(right, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.LEFT, fill=tk.Y)
        self.tree.bind("<Double-1>", lambda e: self.show_selected())
        self.txt = tk.Label(self, text="", anchor="w", fg="#444")
        self.txt.pack(side=tk.BOTTOM, fill=tk.X, padx=12)
        self._fig = None

    def _path_text(self):
        return os.path.basename(self.path) if self.path else "[no video: open one in the main window or here]"

    def log(self, s):
        self.txt.config(text=time.strftime("%H:%M:%S  ") + s)

    def pick_video(self):
        p = filedialog.askopenfilename(parent=self, title="Video of a sessile drop",
                                       filetypes=[("Video", "*.mp4 *.avi *.mov *.mkv *.MP4 *.AVI *.MOV"), ("All", "*.*")])
        if p:
            self.path = p
            self.lbl_path.config(text=self._path_text())
            if self.app is not None and p != getattr(self.app, "video_path", None):
                self.v_main.set(False)

    # ------------------------------------------------------------------ run
    def _prep(self):
        """Frame (BGR) -> gray picture as in the main window (brightness / contrast, crop, turn), or plain gray."""
        if not self.v_main.get() or self.app is None:
            return cca.to_gray
        a = self.app
        alpha = 1.0 + a.v_contrast.get() / 100.0
        beta = a.v_bright.get()
        box = a.last_crop_box
        rot = float(getattr(a, "total_rotation", 0.0) or 0.0)

        def prep(f):
            img = cv2.convertScaleAbs(f, alpha=alpha, beta=beta)
            if box is not None:
                x1, y1, x2, y2 = box
                img = img[y1:y2, x1:x2]
            if abs(rot) > 1e-9:
                h, w = img.shape[:2]
                M = cv2.getRotationMatrix2D((w / 2, h / 2), rot, 1)
                img = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
            return cca.to_gray(img)
        return prep

    def _params(self):
        every = max(1, int(float(self.v_every.get() or 1)))
        start = max(0, int(float(self.v_start.get() or 1)) - 1)
        end = int(float(self.v_end.get())) if self.v_end.get().strip() else None
        scale = float(self.v_scale.get()) if self.v_scale.get().strip() else None
        base = None
        track = self.v_base.get() == BASE_AUTO_EACH
        if self.v_base.get() == BASE_MAIN and self.app is not None and self.app.baseline_params is not None:
            m, c = self.app.baseline_params
            w = self.app.rotated_img.shape[1]
            base = (m * w / 2.0 + c, m)
        return dict(method=self.v_method.get(), every=every, start=start, end=end, scale=scale, baseline=base,
                    track=track)

    def run(self):
        if not self.path or not os.path.exists(self.path):
            messagebox.showinfo("DropYod", "Open a video first", parent=self); return
        try:
            prm = self._params()
        except ValueError as e:
            messagebox.showerror("DropYod", "Check the settings: %s" % e, parent=self); return
        if prm["baseline"] is None and self.v_base.get() == BASE_MAIN:
            messagebox.showerror("DropYod", "Set B1, B2 and press Apply Baseline in the main window first", parent=self); return
        self.records = []
        self.tree.delete(*self.tree.get_children())
        self.stop_flag = False
        self.prm = prm
        self.btn_run.config(state=tk.DISABLED); self.btn_stop.config(state=tk.NORMAL)
        self.log("analysing %s with %s ..." % (os.path.basename(self.path), prm["method"]))
        self.worker = threading.Thread(target=self._work, args=(self.path, prm, self._prep()), daemon=True)
        self.worker.start()

    def stop(self):
        self.stop_flag = True
        self.log("stopping after the current frame ...")

    def _work(self, path, prm, prep):
        def on_frame(i, g, r, rec):
            self.q.put(("rec", rec))
            now = time.perf_counter()
            if now - self._preview_t > 0.25:
                self._preview_t = now
                self.q.put(("preview", draw_result(g, r)))
        try:
            recs, info = cca.analyse_video(path, prm["method"], prm["every"], prm["start"], prm["end"], prm["baseline"],
                                           prep, track_baseline=prm["track"], progress=lambda p: self.q.put(("progress", p)),
                                           stop=lambda: self.stop_flag, on_frame=on_frame)
            self.q.put(("done", info))
        except Exception as e:
            self.q.put(("error", str(e)))

    def _poll(self):
        try:
            n = 0
            while n < 500:
                m = self.q.get_nowait()
                n += 1
                if m[0] == "rec":
                    self.records.append(m[1])
                    self._insert(m[1])
                elif m[0] == "progress":
                    self.prog["value"] = m[1]
                elif m[0] == "preview":
                    self._show(m[1])
                elif m[0] == "done":
                    self.info = m[1]
                    self._finish()
                elif m[0] == "error":
                    self.btn_run.config(state=tk.NORMAL); self.btn_stop.config(state=tk.DISABLED)
                    self.log("error: " + m[1])
                    messagebox.showerror("DropYod", m[1], parent=self)
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(100, self._poll)

    def _mm(self, px, power=1):
        s = self.prm.get("scale") if hasattr(self, "prm") else None
        return px / s ** power if s else None

    def _insert(self, r, iid=None):
        def f(v, d=2):
            return "" if v is None or (isinstance(v, float) and math.isnan(v)) else ("%.*f" % (d, v))
        base = self._mm(r["width_px"]); hgt = self._mm(r["height_px"]); vol = self._mm(r["volume_px3"], 3)
        vals = (r["frame"] + 1, f(r["t"], 3), f(r["left"]) if r["ok"] else "", f(r["right"]) if r["ok"] else "",
                f(r["mean"]) if r["ok"] else "",
                (f(base, 3) + " mm") if (base is not None and r["ok"]) else (f(r["width_px"], 1) + " px" if r["ok"] else ""),
                (f(hgt, 3) + " mm") if (hgt is not None and r["ok"]) else (f(r["height_px"], 1) + " px" if r["ok"] else ""),
                (f(vol, 3) + " µL") if (vol is not None and r["ok"]) else "",
                r["message"])
        self.tree.insert("", tk.END, iid=str(len(self.records) - 1) if iid is None else iid, values=vals,
                         tags=("bad",) if not r["ok"] else ())
        self.tree.tag_configure("bad", foreground="#999")
        if iid is None and len(self.records) % 20 == 0:          # while running, not when the table is rebuilt
            self.tree.see(str(len(self.records) - 1))

    def _show(self, bgr):
        cw, ch = max(200, self.cv.winfo_width()), max(150, self.cv.winfo_height())
        k = min(cw / bgr.shape[1], ch / bgr.shape[0])
        im = Image.fromarray(cv2.cvtColor(cv2.resize(bgr, (int(bgr.shape[1] * k), int(bgr.shape[0] * k)),
                                                      interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))
        self.cv.tkimg = ImageTk.PhotoImage(im)
        self.cv.delete("all")
        self.cv.create_image(cw // 2, ch // 2, image=self.cv.tkimg)

    def _finish(self):
        self.btn_run.config(state=tk.NORMAL); self.btn_stop.config(state=tk.DISABLED)
        self.prog["value"] = 0
        f = getattr(self.app, "series_ca", None)
        if f is not None:
            try:
                f(self.records, self.path)          # θ against time to the Results column of the main window
            except Exception as e:
                self.log("not sent to the main window: %s" % e)
        self.tree.delete(*self.tree.get_children())            # again: frames that jump from their neighbours are marked
        for k, r in enumerate(self.records):
            self._insert(r, iid=str(k))
        ok = [r for r in self.records if r["ok"]]
        secs = self.info.get("seconds", 0.0)
        b = self.info.get("baseline")
        tilt = (", baseline tilt %.2f°" % math.degrees(math.atan(b[1]))) if b else ""
        if ok:
            a = np.array([r["mean"] for r in ok])
            self.lbl_sum.config(text="%s: angle found on %d of %d frames — θ mean %.2f° (s.d. %.2f°), first %.2f°, last %.2f°%s" % (
                self.prm["method"], len(ok), len(self.records), a.mean(), a.std(), ok[0]["mean"], ok[-1]["mean"], tilt))
        else:
            self.lbl_sum.config(text="No angle found in %d frames: check the crop (the sample must be dark at the bottom) "
                                     "or set B1, B2 in the main window" % len(self.records))
        self.log("done: %d frames in %.1f s (%.0f ms per frame); %d frame(s) jumped from their neighbours and are "
                 "marked" % (len(self.records), secs, 1000 * secs / max(1, len(self.records)), self.info.get("n_outliers", 0)))
        self.plot()

    # ------------------------------------------------------------------ outputs
    def plot(self):
        try:
            import matplotlib
            matplotlib.use("TkAgg")
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        except Exception as e:
            self.log("matplotlib not available (%s)" % e); return
        for wdg in self.plot_frame.winfo_children():
            wdg.destroy()
        ok = [r for r in self.records if r["ok"]]
        fig = Figure(figsize=(7.4, 2.8), dpi=th.fig_dpi(), layout="constrained")   # labels stay inside when resized
        ax = fig.add_subplot(111)
        if ok:
            t = np.array([r["t"] for r in ok])
            ax.plot(t, [r["left"] for r in ok], ".", ms=4, color="#2979FF", label="left")
            ax.plot(t, [r["right"] for r in ok], ".", ms=4, color="#FF6D00", label="right")
            ax.plot(t, [r["mean"] for r in ok], "-", lw=1.5, color="#7C4DFF", label="mean")
            ax.legend(fontsize=10, frameon=False, ncol=3)
        ax.set_xlabel("time / s"); ax.set_ylabel("contact angle / °")
        ax.set_title("%s — %s" % (os.path.basename(self.path or ""), self.prm.get("method", "")), fontsize=9)
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
        self._fig = fig
        c = FigureCanvasTkAgg(fig, master=self.plot_frame)
        c.draw()
        c.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    def save_csv(self):
        if not self.records:
            messagebox.showinfo("DropYod", "No results yet", parent=self); return
        base = os.path.splitext(os.path.basename(self.path or "video"))[0]
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                         initialfile="%s_contact_angle_%s.csv" % (base, self.prm["method"]))
        if not f:
            return
        self.write_csv(f)
        self.log("saved " + f)

    def write_csv(self, f):
        s = self.prm.get("scale")
        b = self.info.get("baseline")
        with open(f, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["# DropYod video contact angle", os.path.basename(self.path or ""), "method " + self.prm["method"],
                        "baseline " + ("y_mid %.2f px, tilt %.3f deg" % (b[0], math.degrees(math.atan(b[1]))) if b else "auto per frame"),
                        "scale %s px/mm" % (s if s else "-")])
            w.writerow(["frame", "t_s", "ok", "theta_left_deg", "theta_right_deg", "theta_mean_deg", "base_px", "height_px",
                        "volume_px3", "base_mm", "height_mm", "volume_uL", "rms_left_px", "rms_right_px", "x_center_px", "note"])
            for r in self.records:
                def g(v, d=4):
                    return "" if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), d)
                w.writerow([r["frame"] + 1, g(r["t"]), int(bool(r["ok"])), g(r["left"]) if r["ok"] else "",
                            g(r["right"]) if r["ok"] else "", g(r["mean"]) if r["ok"] else "", g(r["width_px"], 2),
                            g(r["height_px"], 2), g(r["volume_px3"], 1),
                            g(r["width_px"] / s) if s else "", g(r["height_px"] / s) if s else "",
                            g(r["volume_px3"] / s ** 3) if s else "", g(r["rms_left"], 3), g(r["rms_right"], 3),
                            g(r["x_center"], 2), r["message"]])

    def copy_table(self):
        if not self.records:
            return
        lines = ["frame\tt (s)\ttheta left\ttheta right\ttheta mean\tnote"]
        for r in self.records:
            if r["ok"]:
                lines.append("%d\t%.3f\t%.2f\t%.2f\t%.2f\t%s" % (r["frame"] + 1, r["t"], r["left"], r["right"], r["mean"], r["message"]))
            else:
                lines.append("%d\t%.3f\t\t\t\t%s" % (r["frame"] + 1, r["t"], r["message"]))
        self.clipboard_clear(); self.clipboard_append("\n".join(lines))
        self.log("table copied to the clipboard")

    def save_plot(self):
        if self._fig is None:
            messagebox.showinfo("DropYod", "No plot yet", parent=self); return
        base = os.path.splitext(os.path.basename(self.path or "video"))[0]
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".png", filetypes=[("PNG", "*.png")],
                                         initialfile="%s_contact_angle.png" % base)
        if f:
            self._fig.savefig(f, dpi=200)
            self.log("saved " + f)

    def show_selected(self):
        """The selected frame again, with its edge, fit and angles."""
        sel = self.tree.selection()
        if not sel or not self.path:
            return
        rec = self.records[int(sel[0])]
        cap = cv2.VideoCapture(self.path)
        cap.set(cv2.CAP_PROP_POS_FRAMES, rec["frame"])
        ok, f = cap.read()
        cap.release()
        if not ok:
            return
        g = self._prep()(f)
        base = self.info.get("baseline")
        r = cca.measure(g, base, self.prm["method"], x_hint=rec["x_center"] if rec["ok"] else None)
        self._show(draw_result(g, r))
        self.log("frame %d: %s" % (rec["frame"] + 1, ("θ %.2f / %.2f°" % (r["left"], r["right"])) if r["ok"] else r["message"]))


class CompareFitsWindow(tk.Frame):
    """Every fit on the same drop, side by side, with the recommended value (dropyod_ca.compare_methods)."""

    def __init__(self, master, rows, summary, on_use=None, title="Compare all fits", on_close=None):
        super().__init__(master, bg="#FAF6EC")
        self.title_text = title
        self.rows, self.summary, self.on_use = rows, summary, on_use
        self.on_close = on_close
        top = ttk.Frame(self, padding=8)
        top.pack(fill=tk.BOTH, expand=True)
        best = summary.get("best")
        if best:
            txt = "Recommended: {}   θ = {:.1f}°   (left {:.1f}°, right {:.1f}°)".format(
                best, summary["best_mean"], summary["best_left"], summary["best_right"])
        else:
            txt = "No fit gave an angle"
        ttk.Label(top, text=txt, font=th.tkf("title", "bold")).pack(anchor="w")
        if summary.get("note"):
            ttk.Label(top, text=summary["note"], wraplength=1060, foreground="#8a4b00").pack(anchor="w", pady=(2, 6))
        cols = ("fit", "left", "right", "mean", "diff", "rms", "what")
        self.tree = ttk.Treeview(top, columns=cols, show="headings", height=len(rows) + 1, selectmode="browse")
        for c, label, wd in (("fit", "Fit", 165), ("left", "θ left", 70), ("right", "θ right", 70),
                             ("mean", "θ mean", 70), ("diff", "vs recommended", 125), ("rms", "rms px", 65),
                             ("what", "What it is / note", 540)):
            self.tree.heading(c, text=label)
            self.tree.column(c, width=wd, anchor="w" if c in ("fit", "what") else "center", stretch=(c == "what"))
        self.tree.tag_configure("best", background="#E3F6E8")
        self.tree.tag_configure("bad", foreground="#999999")
        for r in rows:
            f = (lambda v: "{:.1f}".format(v)) if r["ok"] else (lambda v: "–")
            d = "{:+.1f}".format(r["mean"] - summary["best_mean"]) if r["ok"] and best else ""
            note = r["info"] if r["ok"] and not r["message"] else (r["message"] or r["info"])
            tag = "best" if r["method"] == best else ("" if r["ok"] else "bad")
            self.tree.insert("", tk.END, iid=r["method"], values=(
                r["method"], f(r["left"]), f(r["right"]), f(r["mean"]), d,
                "{:.2f}".format(r["rms"]) if r["ok"] else "", note), tags=(tag,))
        self.tree.pack(fill=tk.BOTH, expand=True)
        if best:
            self.tree.selection_set(best)
        bar = ttk.Frame(top)
        bar.pack(fill=tk.X, pady=(6, 0))
        if on_use is not None:
            ttk.Button(bar, text="Use the selected fit", command=self._use).pack(side=tk.LEFT)
        ttk.Button(bar, text="Copy table", command=self.copy).pack(side=tk.LEFT, padx=6)
        ttk.Button(bar, text="Close", command=lambda: (self.on_close or self.destroy)()).pack(side=tk.RIGHT)
        self.tree.bind("<Double-1>", lambda e: self._use())

    def _use(self):
        sel = self.tree.selection()
        if sel and self.on_use is not None:
            self.on_use(sel[0])

    def table_text(self):
        lines = ["Fit\ttheta left\ttheta right\ttheta mean\trms px\tnote"]
        for r in self.rows:
            v = (lambda x: "{:.2f}".format(x)) if r["ok"] else (lambda x: "")
            lines.append("\t".join([r["method"], v(r["left"]), v(r["right"]), v(r["mean"]),
                                    "{:.2f}".format(r["rms"]) if r["ok"] else "", r["message"] or ""]))
        lines.append("Recommended\t{}\t{:.2f}".format(self.summary.get("best"), self.summary.get("best_mean", float("nan"))))
        return "\n".join(lines)

    def copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.table_text())
