"""
dropyod_slide.py — sliding angle of a tilting-stage video, for DropYod (window; the engine is dropyod_sa.py)

Open a video of a drop on a tilting stage (side view, back light). The window measures the tilt of every frame,
finds the moment the drop goes (brightness jump, and optionally the contact line), and reports the sliding angle.
A frame viewer shows the stage line and the contact points. Results are saved as CSV and the plot as PNG.

Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropYod).
"""
import math
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import cv2
import numpy as np
from PIL import Image, ImageTk

import dropyod_ca as cca
import dropyod_sa as sa

TRACK_METHODS = ("Polynomial", "Parabola", "Conic L/R", "Robust")


class SlidingAngleWindow(tk.Toplevel):
    def __init__(self, master, app=None, theme=None, path=None):
        super().__init__(master)
        self.title("DropYod — Sliding angle (tilting stage)")
        self.geometry("1500x930")
        self.app = app
        self.theme = theme or {}
        self.path = path or (getattr(app, "video_path", None) if app is not None else None)
        self.res = None
        self.q = queue.Queue()
        self.worker = None
        self.stop_flag = False
        self.cap = None
        self.n_frames = 0
        self.cur = 0
        self.roi = None
        self._drag = None
        self._view = (1.0, 0, 0)                # scale, x offset, y offset of the picture on the canvas
        self._preview_t = 0.0
        self._fig = None
        self._build()
        self._open_video()
        self.after(120, self._poll)
        self.protocol("WM_DELETE_WINDOW", self._close)

    # ------------------------------------------------------------------ UI
    def _build(self):
        bg = self.theme.get("bg_sa", "#EAF7F5")
        top = tk.LabelFrame(self, text="Video and settings", bg=bg, padx=6, pady=4)
        top.pack(side=tk.TOP, fill=tk.X, padx=8, pady=6)
        r0 = tk.Frame(top, bg=bg); r0.pack(fill=tk.X)
        ttk.Button(r0, text="📂 Video …", command=self.pick_video).pack(side=tk.LEFT)
        self.lbl_path = tk.Label(r0, text="", bg=bg, anchor="w", font=("Arial", 9, "bold"))
        self.lbl_path.pack(side=tk.LEFT, padx=8, fill=tk.X, expand=True)

        r1 = tk.Frame(top, bg=bg); r1.pack(fill=tk.X, pady=3)
        tk.Label(r1, text="Tilt from", bg=bg).pack(side=tk.LEFT)
        self.v_source = tk.StringVar(value="Auto")
        ttk.Combobox(r1, textvariable=self.v_source, values=sa.SOURCES, width=10, state="readonly").pack(side=tk.LEFT, padx=(2, 4))
        self.v_strip = tk.StringVar(value="")
        self.v_side = tk.StringVar(value="auto")
        self.v_lo = tk.StringVar(value="%g" % sa.FIT_LO)
        self.v_hi = tk.StringVar(value="%g" % sa.FIT_HI)
        self.v_speed = tk.StringVar(value="")
        self.v_t0 = tk.StringVar(value="0")
        for lbl, var, wd in (("stage edge: strip px", self.v_strip, 5), ("line fit from", self.v_lo, 5),
                             ("to", self.v_hi, 5), ("deg      Speed mode: speed (deg/s)", self.v_speed, 6),
                             ("start (s)", self.v_t0, 6)):
            tk.Label(r1, text=lbl, bg=bg).pack(side=tk.LEFT, padx=(4, 2))
            ttk.Entry(r1, textvariable=var, width=wd).pack(side=tk.LEFT)
            if lbl.startswith("stage edge"):
                ttk.Combobox(r1, textvariable=self.v_side, values=("auto", "left", "right"), width=6,
                             state="readonly").pack(side=tk.LEFT, padx=2)
        tk.Label(top, text="Auto: the table log of DSA Camera if there is one (needed when the camera tilts with the "
                           "table), else the stage edge in the picture (empty strip = 15 % of the width).",
                 bg=bg, fg="#666", anchor="w").pack(fill=tk.X)

        r2 = tk.Frame(top, bg=bg); r2.pack(fill=tk.X, pady=3)
        self.v_contact = tk.BooleanVar(value=False)
        tk.Checkbutton(r2, text="Track the contact line (sliding drops on smooth samples: onset, advancing / receding "
                                "angles)", variable=self.v_contact, bg=bg).pack(side=tk.LEFT)
        tk.Label(r2, text="track with", bg=bg).pack(side=tk.LEFT, padx=(8, 2))
        self.v_track = tk.StringVar(value="Polynomial")
        ttk.Combobox(r2, textvariable=self.v_track, values=TRACK_METHODS, width=11, state="readonly").pack(side=tk.LEFT)
        tk.Label(r2, text="angles with", bg=bg).pack(side=tk.LEFT, padx=(8, 2))
        self.v_angle = tk.StringVar(value="Young-Laplace L/R")
        ttk.Combobox(r2, textvariable=self.v_angle, values=cca.METHODS, width=17, state="readonly").pack(side=tk.LEFT)
        self.btn_crop = ttk.Button(r2, text="✂ Crop the drop", command=self.start_crop)
        self.btn_crop.pack(side=tk.LEFT, padx=(10, 2))
        ttk.Button(r2, text="✖", width=3, command=self.clear_crop).pack(side=tk.LEFT)
        self.lbl_crop = tk.Label(r2, text="no crop", bg=bg, fg="#666")
        self.lbl_crop.pack(side=tk.LEFT, padx=4)

        r3 = tk.Frame(top, bg=bg); r3.pack(fill=tk.X, pady=3)
        sc = getattr(self.app, "scale_factor", None) if self.app is not None else None
        rho = ""
        try:
            rho = self.app.ent_drho.get()
        except Exception:
            pass
        self.v_scale = tk.StringVar(value=("%.3f" % sc) if sc else "")
        self.v_gamma = tk.StringVar(value="72.0")
        self.v_rho = tk.StringVar(value=rho or "997")
        for lbl, var, wd in (("Scale (px/mm)", self.v_scale, 9), ("γ (mN/m)", self.v_gamma, 7), ("ρ (kg/m³)", self.v_rho, 7)):
            tk.Label(r3, text=lbl, bg=bg).pack(side=tk.LEFT, padx=(4, 2))
            ttk.Entry(r3, textvariable=var, width=wd).pack(side=tk.LEFT)
        tk.Label(r3, text="(optional: base in mm, volume in µL, Furmidge check)", bg=bg, fg="#666").pack(side=tk.LEFT, padx=6)
        self.btn_run = ttk.Button(r3, text="▶ Find the sliding angle", command=self.run)
        self.btn_run.pack(side=tk.RIGHT)
        self.btn_stop = ttk.Button(r3, text="■ Stop", command=self.stop, state=tk.DISABLED)
        self.btn_stop.pack(side=tk.RIGHT, padx=4)

        out = tk.Frame(self); out.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(0, 8))
        ttk.Button(out, text="💾 Save CSV", command=self.save_csv).pack(side=tk.LEFT)
        ttk.Button(out, text="📋 Copy results", command=self.copy_summary).pack(side=tk.LEFT, padx=4)
        ttk.Button(out, text="🖼 Save plot PNG", command=self.save_plot).pack(side=tk.LEFT, padx=4)
        ttk.Button(out, text="🖼 Save frame PNG", command=self.save_frame).pack(side=tk.LEFT, padx=4)
        tk.Label(out, text="Brightness jump used:").pack(side=tk.LEFT, padx=(16, 2))
        self.v_event = tk.StringVar(value="")
        self.cmb_event = ttk.Combobox(out, textvariable=self.v_event, values=(), width=34, state="readonly")
        self.cmb_event.pack(side=tk.LEFT)
        self.cmb_event.bind("<<ComboboxSelected>>", self.on_event)
        self.txt = tk.Label(self, text="", anchor="w", fg="#444")
        self.txt.pack(side=tk.BOTTOM, fill=tk.X, padx=12)
        self.prog = ttk.Progressbar(self, maximum=1.0)
        self.prog.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=2)

        body = tk.PanedWindow(self, orient=tk.HORIZONTAL, sashwidth=4)
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=8)
        left = tk.Frame(body); body.add(left, width=720)
        self.cv = tk.Canvas(left, bg="black", highlightthickness=0)
        self.cv.pack(fill=tk.BOTH, expand=True)
        self.cv.bind("<Configure>", lambda e: self.show_frame(self.cur))
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._motion)
        self.cv.bind("<ButtonRelease-1>", self._release)
        nav = tk.Frame(left); nav.pack(fill=tk.X, pady=2)
        ttk.Button(nav, text="◀", width=3, command=lambda: self.show_frame(self.cur - 1)).pack(side=tk.LEFT)
        ttk.Button(nav, text="▶", width=3, command=lambda: self.show_frame(self.cur + 1)).pack(side=tk.LEFT)
        self.v_pos = tk.IntVar(value=0)
        self.sld = ttk.Scale(nav, from_=0, to=1, orient=tk.HORIZONTAL, command=lambda v: self.show_frame(int(float(v))))
        self.sld.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        ttk.Button(nav, text="⤓ sliding frame", command=self.go_slide).pack(side=tk.LEFT)
        self.lbl_frame = tk.Label(nav, text="", width=26, anchor="w")
        self.lbl_frame.pack(side=tk.LEFT, padx=4)
        right = tk.PanedWindow(body, orient=tk.VERTICAL, sashwidth=4); body.add(right)
        self.plot_frame = tk.Frame(right)
        right.add(self.plot_frame, height=470)
        self.summary = tk.Text(right, height=10, wrap="word", font=("Consolas", 9))
        right.add(self.summary)

    def log(self, s):
        self.txt.config(text=time.strftime("%H:%M:%S  ") + s)

    # ------------------------------------------------------------------ video
    def _open_video(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        self.lbl_path.config(text=os.path.basename(self.path) if self.path else
                             "[no video: open one in the main window or here]")
        if not self.path or not os.path.exists(self.path):
            return
        self.cap = cv2.VideoCapture(self.path)
        self.n_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
        self.sld.config(to=max(1, self.n_frames - 1))
        self.show_frame(0)

    def pick_video(self):
        p = filedialog.askopenfilename(parent=self, title="Video of a drop on a tilting stage",
                                       filetypes=[("Video", "*.avi *.mp4 *.mov *.mkv *.AVI *.MP4 *.MOV"), ("All", "*.*")])
        if p:
            self.path = p
            self.res = None
            self.roi = None
            self.lbl_crop.config(text="no crop")
            self._open_video()

    def _read(self, i):
        if self.cap is None:
            return None
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, f = self.cap.read()
        return f if ok else None

    def show_frame(self, i):
        if self.cap is None:
            return
        i = int(max(0, min(self.n_frames - 1, i)))
        f = self._read(i)
        if f is None:
            return
        self.cur = i
        if self.res is not None and i < self.res["n"]:
            im = sa.draw_frame(f, self.res, i)
            self.lbl_frame.config(text="frame %d  t %.2f s  tilt %.2f°" % (i + 1, self.res["t"][i], self.res["theta"][i]))
        else:
            im = f if f.ndim == 3 else cv2.cvtColor(f, cv2.COLOR_GRAY2BGR)
            self.lbl_frame.config(text="frame %d" % (i + 1))
        if self.roi is not None:
            # the crop is in the first frame; it turns with the stage
            x1, y1, x2, y2 = self.roi
            box = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], float)
            c = self.res.get("contact") if self.res is not None else None
            if c and c["pivot"] is not None and i < len(c["tau_pic"]):
                box = sa.level_to_image(box, c["tau_pic"][i], c["pivot"])
            im = im.copy()
            cv2.polylines(im, [np.round(box).astype(np.int32).reshape(-1, 1, 2)], True, (246, 182, 41), 2, cv2.LINE_AA)
        self._show(im)
        try:
            if int(float(self.sld.get())) != i:
                self.sld.set(i)
        except Exception:
            pass

    def _show(self, bgr):
        cw, ch = max(200, self.cv.winfo_width()), max(150, self.cv.winfo_height())
        k = min(cw / bgr.shape[1], ch / bgr.shape[0])
        w, h = int(bgr.shape[1] * k), int(bgr.shape[0] * k)
        im = Image.fromarray(cv2.cvtColor(cv2.resize(bgr, (max(1, w), max(1, h)), interpolation=cv2.INTER_AREA),
                                          cv2.COLOR_BGR2RGB))
        self.cv.tkimg = ImageTk.PhotoImage(im)
        self.cv.delete("all")
        self.cv.create_image(cw // 2, ch // 2, image=self.cv.tkimg)
        self._view = (k, (cw - w) / 2.0, (ch - h) / 2.0)

    def go_slide(self):
        if self.res is None:
            return
        c = self.res.get("contact")
        on = c["onset"] if c else {}
        fr = next((on[k] for k in ("rolloff", "rear") if on.get(k) is not None), self.res.get("slide_frame"))
        if fr is not None:
            self.show_frame(max(0, fr - 1))

    # ------------------------------------------------------------------ crop
    def start_crop(self):
        if self.cap is None:
            return
        self.show_frame(0)
        self._drag = "armed"
        self.log("drag a box around the drop with some of the sample below it (first frame)")

    def clear_crop(self):
        self.roi = None
        self.lbl_crop.config(text="no crop")
        self.show_frame(self.cur)

    def _img_xy(self, e):
        k, ox, oy = self._view
        return (e.x - ox) / k, (e.y - oy) / k

    def _press(self, e):
        if self._drag == "armed":
            self._drag = self._img_xy(e)

    def _motion(self, e):
        if isinstance(self._drag, tuple):
            self.cv.delete("crop")
            k, ox, oy = self._view
            x0, y0 = self._drag
            self.cv.create_rectangle(x0 * k + ox, y0 * k + oy, e.x, e.y, outline="#29B6F6", width=2, tags="crop")

    def _release(self, e):
        if isinstance(self._drag, tuple):
            x0, y0 = self._drag
            x1, y1 = self._img_xy(e)
            self._drag = None
            xa, xb = sorted((int(round(x0)), int(round(x1))))
            ya, yb = sorted((int(round(y0)), int(round(y1))))
            if xb - xa > 20 and yb - ya > 20:
                self.roi = (max(0, xa), max(0, ya), xb, yb)
                self.lbl_crop.config(text="crop %d,%d – %d,%d px" % self.roi)
                self.v_contact.set(True)
            self.show_frame(self.cur)

    # ------------------------------------------------------------------ run
    def _num(self, var, name, allow_empty=True):
        s = var.get().strip().replace(",", ".")
        if not s:
            if allow_empty:
                return None
            raise ValueError(name + " is empty")
        try:
            return float(s)
        except ValueError:
            raise ValueError("%s: '%s' is not a number" % (name, s))

    def run(self):
        if not self.path or not os.path.exists(self.path):
            messagebox.showinfo("DropYod", "Open a video first", parent=self); return
        try:
            strip = self._num(self.v_strip, "strip")
            prm = dict(source=self.v_source.get(), strip=int(strip) if strip else None, side=self.v_side.get(),
                       speed=self._num(self.v_speed, "speed"), t_start=self._num(self.v_t0, "start") or 0.0,
                       fit_lo=self._num(self.v_lo, "line fit from", False), fit_hi=self._num(self.v_hi, "to", False),
                       contact=bool(self.v_contact.get()), track_method=self.v_track.get(),
                       angle_method=self.v_angle.get(), roi=self.roi, scale=self._num(self.v_scale, "scale"),
                       gamma=self._num(self.v_gamma, "γ"), rho=self._num(self.v_rho, "ρ") or 997.0)
        except ValueError as e:
            messagebox.showerror("DropYod", "Check the settings: %s" % e, parent=self); return
        if prm["source"] == "Speed" and not prm["speed"]:
            messagebox.showerror("DropYod", "Enter the speed of the stage (deg/s) and the time it starts", parent=self); return
        self.stop_flag = False
        self.btn_run.config(state=tk.DISABLED); self.btn_stop.config(state=tk.NORMAL)
        self.log("analysing %s ..." % os.path.basename(self.path))
        self.worker = threading.Thread(target=self._work, args=(self.path, prm), daemon=True)
        self.worker.start()

    def stop(self):
        self.stop_flag = True
        self.log("stopping ...")

    def _work(self, path, prm):
        def on_frame(i, f, r):
            now = time.perf_counter()
            if now - self._preview_t > 0.3:
                self._preview_t = now
                im = f.copy() if f.ndim == 3 else cv2.cvtColor(f, cv2.COLOR_GRAY2BGR)
                if r is not None:
                    a = math.radians(r["angle"])
                    L = im.shape[0] + im.shape[1]
                    p0 = np.array([r["cx"], r["cy"]]); u = np.array([math.cos(a), math.sin(a)]) * L
                    cv2.line(im, tuple(int(v) for v in p0 - u), tuple(int(v) for v in p0 + u), (255, 121, 41), 2)
                cv2.putText(im, "frame %d: tilt of the stage" % (i + 1), (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                            (40, 0, 200), 2, cv2.LINE_AA)
                self.q.put(("preview", im))

        def on_contact(i, g, r):
            now = time.perf_counter()
            if now - self._preview_t > 0.3:
                self._preview_t = now
                from dropyod_video import draw_result
                self.q.put(("preview", draw_result(g, r)))
        try:
            res = sa.analyse(path, progress=lambda p: self.q.put(("progress", p)), stop=lambda: self.stop_flag,
                             on_frame=on_frame, on_contact=on_contact, **prm)
            self.q.put(("done", res))
        except Exception as e:
            self.q.put(("error", str(e)))

    def _poll(self):
        try:
            n = 0
            while n < 200:
                m = self.q.get_nowait()
                n += 1
                if m[0] == "progress":
                    self.prog["value"] = m[1]
                elif m[0] == "preview":
                    self._show(m[1])
                elif m[0] == "done":
                    self.res = m[1]
                    self._finish()
                elif m[0] == "error":
                    self.btn_run.config(state=tk.NORMAL); self.btn_stop.config(state=tk.DISABLED)
                    self.prog["value"] = 0
                    self.log("error: " + m[1])
                    messagebox.showerror("DropYod", m[1], parent=self)
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(100, self._poll)

    def _finish(self):
        self.btn_run.config(state=tk.NORMAL); self.btn_stop.config(state=tk.DISABLED)
        self.prog["value"] = 0
        r = self.res
        ev = ["frame %d  (jump %.2f grey)" % (e["frame"] + 1, e["jump"]) for e in r["events"]]
        self.cmb_event.config(values=ev)
        self.v_event.set(ev[r["event"]] if r["event"] is not None else "")
        self._refresh()
        self.go_slide()
        self.log("done in %.1f s (%d frames)" % (r["seconds"], r["n"]))

    def on_event(self, _e=None):
        if self.res is None:
            return
        vals = list(self.cmb_event.cget("values"))
        if self.v_event.get() in vals:
            sa.set_event(self.res, vals.index(self.v_event.get()))
            self._refresh()
            self.go_slide()

    def _refresh(self):
        self.summary.delete("1.0", tk.END)
        self.summary.insert(tk.END, "\n".join(sa.summary_lines(self.res)))
        self.plot()
        self.show_frame(self.cur)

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
        r = self.res
        c = r.get("contact")
        rows = 3 if c else 2
        fig = Figure(figsize=(7.4, 5.2), dpi=100, layout="constrained")
        t = r["t"]
        f = r["fit"]
        ax = fig.add_subplot(rows, 1, 1)
        ax.plot(t, r["theta"], ".", ms=2.5, color="#2979FF", label="tilt (%s)" % r["source"])
        ax.plot(t, f["speed"] * t + f["c"], "-", lw=1, color="#424242",
                label="%.3f°/s (%.3f°/frame)" % (f["speed"], f["speed"] / r["fps"]))
        if r.get("slide_frame") is not None:
            ax.axvline(r["t_S"], color="#D50000", lw=1)
            ax.plot([r["t_S"]], [r["sa_bright"]], "o", color="#D50000", label="brightness: SA %.2f°" % r["sa_bright"])
        if c and np.isfinite(c.get("sa_rolloff", np.nan)):
            ax.axvline(c["t_rolloff"], color="#00A152", lw=1, ls="--")
            ax.plot([c["t_rolloff"]], [c["sa_rolloff"]], "s", color="#00A152",
                    label="contact line (ISO, both ≥ 1 mm): SA %.2f°" % c["sa_rolloff"])
        if c and np.isfinite(c.get("sa_rear", np.nan)):
            ax.plot([c["t_rear"]], [c["sa_rear"]], "^", color="#9E9E9E", ms=5,
                    label="both lines first move %.2f°" % c["sa_rear"])
        ax.set_ylabel("tilt θ_T / °")
        top = float(np.nanmax(r["theta"])) if np.isfinite(r["theta"]).any() else 1.0
        ax.set_ylim(-0.03 * top, 1.6 * top)          # room for the legend above the data
        ax.legend(fontsize=7.5, frameon=False, loc="upper left", ncol=2)
        ax2 = fig.add_subplot(rows, 1, 2, sharex=ax)
        ax2.plot(t, r["bright"], "-", lw=1, color="#7C4DFF")
        for k, e in enumerate(r["events"]):
            ax2.axvline(t[e["frame"]], color="#D50000" if k == r["event"] else "#FFAB91", lw=1)
        ax2.set_ylabel("mean grey")
        if c:
            ax3 = fig.add_subplot(rows, 1, 3, sharex=ax)
            ok = [q for q in c["recs"] if q["ok"]]
            if ok:
                tt = np.array([t[q["frame"]] for q in ok])
                ax3.plot(tt, [q["x_left"] - ok[0]["x_left"] for q in ok], ".", ms=3, color="#2979FF", label="left contact")
                ax3.plot(tt, [q["x_right"] - ok[0]["x_right"] for q in ok], ".", ms=3, color="#FF6D00", label="right contact")
                ax3.legend(fontsize=8, frameon=False, loc="upper left")
            ax3.set_ylabel("moved / px")
            ax3.set_xlabel("time / s")
        else:
            ax2.set_xlabel("time / s")
        for a in fig.axes:
            a.spines["top"].set_visible(False); a.spines["right"].set_visible(False)
        ax.set_title(os.path.basename(r["path"]), fontsize=9)
        self._fig = fig
        cvs = FigureCanvasTkAgg(fig, master=self.plot_frame)
        cvs.draw()
        cvs.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        def click(ev):
            if ev.xdata is not None and self.res is not None:
                self.show_frame(int(np.argmin(np.abs(self.res["t"] - ev.xdata))))
        cvs.mpl_connect("button_press_event", click)

    def _base(self):
        return os.path.splitext(os.path.basename(self.path or "video"))[0]

    def save_csv(self):
        if self.res is None:
            messagebox.showinfo("DropYod", "No results yet", parent=self); return
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                         initialfile="%s_sliding_angle.csv" % self._base())
        if f:
            sa.write_csv(self.res, f)
            self.log("saved " + f)

    def copy_summary(self):
        if self.res is None:
            return
        self.clipboard_clear()
        self.clipboard_append(os.path.basename(self.path) + "\n" + "\n".join(sa.summary_lines(self.res)))
        self.log("results copied to the clipboard")

    def save_plot(self):
        if self._fig is None:
            messagebox.showinfo("DropYod", "No plot yet", parent=self); return
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".png", filetypes=[("PNG", "*.png")],
                                         initialfile="%s_sliding_angle.png" % self._base())
        if f:
            self._fig.savefig(f, dpi=200)
            self.log("saved " + f)

    def save_frame(self):
        fr = self._read(self.cur)
        if fr is None:
            return
        im = sa.draw_frame(fr, self.res, self.cur) if self.res is not None else fr
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".png", filetypes=[("PNG", "*.png")],
                                         initialfile="%s_frame%d.png" % (self._base(), self.cur + 1))
        if f:
            ok, buf = cv2.imencode(".png", im)
            if ok:
                buf.tofile(f)               # works with Thai / non-ASCII folder names
                self.log("saved " + f)

    def _close(self):
        self.stop_flag = True
        if self.cap is not None:
            self.cap.release()
        self.destroy()
