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
import dropyod_theme as th
import dropyod_sa as sa

TRACK_METHODS = ("Polynomial", "Parabola", "Conic L/R", "Robust")


class SlidingAngleWindow(tk.Frame):
    """The sliding angle panel. It is a frame: the main window shows it in its middle column (no pop-up); on its own,
    pack it into a Tk root. on_close: called by the close button (default: destroy the panel)."""

    def __init__(self, master, app=None, theme=None, path=None, on_close=None):
        super().__init__(master, bg=(theme or {}).get("bg_main", "#FAF6EC"))
        self.title_text = "Sliding angle (tilting stage)"
        self.on_close = on_close
        self.batch_view = None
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

    # ------------------------------------------------------------------ UI
    def _build(self):
        bg = self.theme.get("bg_sa", "#EAF7F5")
        # settings in three short rows; the ones needed now and then fold away under "More settings"
        top = tk.Frame(self, bg=bg, padx=10, pady=6)
        top.pack(side=tk.TOP, fill=tk.X, padx=8, pady=(4, 6))
        r0 = tk.Frame(top, bg=bg); r0.pack(fill=tk.X)
        ttk.Button(r0, text="📂 Video …", command=self.pick_video).pack(side=tk.LEFT)
        self.lbl_path = tk.Label(r0, text="", bg=bg, anchor="w", font=th.tkf("body", "bold"))
        self.lbl_path.pack(side=tk.LEFT, padx=10, fill=tk.X, expand=True)
        self.btn_batch = ttk.Button(r0, text="📚 Several videos", command=self.run_batch)
        self.btn_batch.pack(side=tk.RIGHT, padx=(6, 0))
        self.btn_run = ttk.Button(r0, text="▶ Find the sliding angle", command=self.run, style="Primary.TButton")
        self.btn_run.pack(side=tk.RIGHT)
        self.btn_stop = ttk.Button(r0, text="■ Stop", command=self.stop, state=tk.DISABLED)
        self.btn_stop.pack(side=tk.RIGHT, padx=6)

        r1 = tk.Frame(top, bg=bg); r1.pack(fill=tk.X, pady=(6, 0))
        tk.Label(r1, text="Tilt from", bg=bg).pack(side=tk.LEFT)
        self.v_source = tk.StringVar(value="Auto")
        cb = ttk.Combobox(r1, textvariable=self.v_source, values=sa.SOURCES, width=9, state="readonly")
        cb.pack(side=tk.LEFT, padx=(4, 16))
        self.v_contact = tk.BooleanVar(value=False)
        ttk.Checkbutton(r1, text="Contact line (ISO 19403-7)", variable=self.v_contact).pack(side=tk.LEFT, padx=(0, 16))
        self.btn_crop = ttk.Button(r1, text="✂ Crop the drop", command=self.start_crop)
        self.btn_crop.pack(side=tk.LEFT)
        ttk.Button(r1, text="✖", width=3, command=self.clear_crop).pack(side=tk.LEFT, padx=(2, 4))
        self.lbl_crop = tk.Label(r1, text="no crop", bg=bg, fg="#64748B")
        self.lbl_crop.pack(side=tk.LEFT, padx=(0, 16))
        self.v_scale = tk.StringVar(value="")
        tk.Label(r1, text="px/mm", bg=bg).pack(side=tk.LEFT)
        ttk.Entry(r1, textvariable=self.v_scale, width=8).pack(side=tk.LEFT, padx=4)
        # The scale is NOT taken from the main window: it stays there after another video is opened (a pendant drop
        # at 200 px/mm made 1 mm 200 px here and hid the roll-off). Empty = _info.json or the drop volume of THIS video.
        self._scale_from_app = False
        self.v_needle = tk.StringVar(value="")
        tk.Label(r1, text="or needle OD (mm)", bg=bg).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Entry(r1, textvariable=self.v_needle, width=6).pack(side=tk.LEFT, padx=4)
        self.lbl_scale = tk.Label(r1, text="(empty = from the video)", bg=bg, fg="#64748B")
        self.lbl_scale.pack(side=tk.LEFT, padx=4)

        # how the SA is found with the choices above (changes with them)
        self.lbl_how = tk.Label(top, text="", bg=bg, fg="#475569", anchor="w", justify="left", wraplength=th.PX(1000))
        self.lbl_how.pack(fill=tk.X, pady=(4, 0))

        def show_how(*_a):
            src = self.v_source.get()
            self.lbl_how.config(text="ⓘ  " + sa.METHOD_INFO["contact" if self.v_contact.get() else "brightness"]
                                + "   Tilt from %s: %s" % (src, sa.SOURCE_INFO.get(src, "")))
        self.v_source.trace_add("write", show_how)
        self.v_contact.trace_add("write", show_how)
        show_how()
        more = tk.Frame(top, bg=bg)
        self._more_open = False

        def flip():
            self._more_open = not self._more_open
            btn_more.config(text=("▾ More settings" if self._more_open else "▸ More settings"))
            if self._more_open:
                more.pack(fill=tk.X, pady=(4, 0))
            else:
                more.pack_forget()
        btn_more = tk.Button(top, text="▸ More settings", command=flip, relief=tk.FLAT, bg=bg, activebackground=bg,
                             fg="#1D4ED8", cursor="hand2", anchor="w", bd=0, font=th.tkf("small", "bold"))
        btn_more.pack(fill=tk.X, pady=(4, 0))
        self.v_strip = tk.StringVar(value="")
        self.v_side = tk.StringVar(value="auto")
        self.v_lo = tk.StringVar(value="%g" % sa.FIT_LO)
        self.v_hi = tk.StringVar(value="%g" % sa.FIT_HI)
        self.v_speed = tk.StringVar(value="")
        self.v_t0 = tk.StringVar(value="0")
        self.v_track = tk.StringVar(value="Polynomial")
        self.v_angle = tk.StringVar(value="Young-Laplace L/R")
        rho = ""
        try:
            rho = self.app.ent_drho.get()
        except Exception:
            pass
        self.v_gamma = tk.StringVar(value="72.0")
        self.v_rho = tk.StringVar(value=rho or "997")
        rows = (
            (("Line fit from (°)", self.v_lo, 5), ("to", self.v_hi, 5), ("Stage edge strip (px)", self.v_strip, 5)),
            (("Speed mode: °/s", self.v_speed, 6), ("start (s)", self.v_t0, 6), ("γ (mN/m)", self.v_gamma, 6),
             ("ρ (kg/m³)", self.v_rho, 6)),
        )
        for k, row in enumerate(rows):
            rr = tk.Frame(more, bg=bg); rr.pack(fill=tk.X, pady=2)
            for lbl, var, wd in row:
                tk.Label(rr, text=lbl, bg=bg).pack(side=tk.LEFT, padx=(0, 4))
                ttk.Entry(rr, textvariable=var, width=wd).pack(side=tk.LEFT, padx=(0, 14))
            if k == 0:
                tk.Label(rr, text="side", bg=bg).pack(side=tk.LEFT, padx=(0, 4))
                ttk.Combobox(rr, textvariable=self.v_side, values=("auto", "left", "right"), width=6,
                             state="readonly").pack(side=tk.LEFT)
        rr = tk.Frame(more, bg=bg); rr.pack(fill=tk.X, pady=2)
        tk.Label(rr, text="Track with", bg=bg).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Combobox(rr, textvariable=self.v_track, values=TRACK_METHODS, width=11, state="readonly").pack(side=tk.LEFT, padx=(0, 14))
        tk.Label(rr, text="angles with", bg=bg).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Combobox(rr, textvariable=self.v_angle, values=cca.METHODS, width=17, state="readonly").pack(side=tk.LEFT)
        lbl_fits = tk.Label(more, text="", bg=bg, fg="#64748B", anchor="w", justify="left", wraplength=th.PX(1000))
        lbl_fits.pack(fill=tk.X, pady=(2, 0))

        def show_fits(*_a):
            lbl_fits.config(text=("Track with %s: %s\nAngles with %s: %s\nγ, ρ: for the Furmidge check of "
                                  "the force that holds the drop.") % (
                self.v_track.get(), cca.METHOD_INFO.get(self.v_track.get(), ""),
                self.v_angle.get(), cca.METHOD_INFO.get(self.v_angle.get(), "")))
        self.v_track.trace_add("write", show_fits)
        self.v_angle.trace_add("write", show_fits)
        show_fits()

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
        self.body = body
        left = tk.Frame(body); body.add(left, width=th.PX(560))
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
        rbox = tk.Frame(body); body.add(rbox)
        self.lbl_sa = tk.Label(rbox, text="Sliding angle: –", anchor="w", justify="left", font=th.tkf(th.SZ["title"] + 4, "bold"),
                               fg="#00796B")
        if self.app is None:                # on its own (no main window) the panel shows the result itself
            self.lbl_sa.pack(side=tk.TOP, fill=tk.X, padx=4)
        self.lbl_sa_how = tk.Label(rbox, text="", anchor="w", justify="left", fg="#555", wraplength=720)
        if self.app is None:
            self.lbl_sa_how.pack(side=tk.TOP, fill=tk.X, padx=4)
        right = tk.PanedWindow(rbox, orient=tk.VERTICAL, sashwidth=4)
        right.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.plot_frame = tk.Frame(right)
        right.add(self.plot_frame, height=th.PX(430))
        sbox = tk.Frame(right)
        sy = ttk.Scrollbar(sbox, orient=tk.VERTICAL)
        self.summary = tk.Text(sbox, height=10, wrap="word", font=th.tkf("body", mono=True), yscrollcommand=sy.set,
                               relief=tk.FLAT, bg="#F8FAFC", padx=8, pady=6)
        sy.config(command=self.summary.yview)
        sy.pack(side=tk.RIGHT, fill=tk.Y)
        self.summary.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        right.add(sbox)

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
            if self._scale_from_app:            # that scale was for the video of the main window
                self.v_scale.set("")
                self._scale_from_app = False
            self.lbl_sa.config(text="Sliding angle: –", fg="#00796B")
            self.lbl_sa_how.config(text="")
            self.summary.delete("1.0", tk.END)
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
        # the frame of the SA; with none, where the drop first moved, left the picture, or the brightness jump
        cand = [self.res.get("sa_frame"), on.get("rear"), on.get("rear_move"), on.get("front_move"),
                c.get("out_of_view") if c else None, self.res.get("slide_frame")]
        fr = next((k for k in cand if k is not None), None)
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

    def _params(self):
        """The settings of the window as keyword arguments of sa.analyse, or None (with a message) when one is wrong."""
        try:
            strip = self._num(self.v_strip, "strip")
            prm = dict(source=self.v_source.get(), strip=int(strip) if strip else None, side=self.v_side.get(),
                       speed=self._num(self.v_speed, "speed"), t_start=self._num(self.v_t0, "start") or 0.0,
                       fit_lo=self._num(self.v_lo, "line fit from", False), fit_hi=self._num(self.v_hi, "to", False),
                       contact=bool(self.v_contact.get()), track_method=self.v_track.get(),
                       angle_method=self.v_angle.get(), roi=self.roi, scale=self._num(self.v_scale, "scale"),
                       needle_od=self._num(self.v_needle, "needle OD"),
                       gamma=self._num(self.v_gamma, "γ"), rho=self._num(self.v_rho, "ρ") or 997.0)
        except ValueError as e:
            messagebox.showerror("DropYod", "Check the settings: %s" % e, parent=self); return None
        if prm["source"] == "Speed" and not prm["speed"]:
            messagebox.showerror("DropYod", "Enter the speed of the stage (deg/s) and the time it starts", parent=self)
            return None
        return prm

    def _busy(self, on):
        self.btn_run.config(state=tk.DISABLED if on else tk.NORMAL)
        self.btn_batch.config(state=tk.DISABLED if on else tk.NORMAL)
        self.btn_stop.config(state=tk.NORMAL if on else tk.DISABLED)
        if not on:
            self.prog["value"] = 0

    def run_batch(self):
        """The same settings on several videos (no crop: the drop is found in the whole picture); a table at the end."""
        ps = filedialog.askopenfilenames(parent=self, title="Videos of drops on a tilting stage",
                                         filetypes=[("Video", "*.avi *.mp4 *.mov *.mkv *.AVI *.MP4 *.MOV"), ("All", "*.*")])
        if not ps:
            return
        prm = self._params()
        if prm is None:
            return
        prm["roi"] = None
        self.stop_flag = False
        self._busy(True)
        self.log("analysing %d videos ..." % len(ps))

        def work():
            def one(k, p, r, err):
                self.q.put(("batch_one", (k, len(ps), p, err)))
            try:
                out = sa.analyse_many(list(ps), progress=lambda p: self.q.put(("progress", p)),
                                      stop=lambda: self.stop_flag, on_result=one, **prm)
                self.q.put(("batch_done", out))
            except Exception as e:
                self.q.put(("error", str(e)))
        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def show_result(self, path, res):
        """Show a result of the batch table in this window."""
        self.path = path
        self.roi = None
        self.lbl_crop.config(text="no crop")
        self._open_video()
        self.res = res
        ev = ["frame %d  (jump %.2f grey)" % (e["frame"] + 1, e["jump"]) for e in res["events"]]
        self.cmb_event.config(values=ev)
        self.v_event.set(ev[res["event"]] if res["event"] is not None else "")
        self._hide_batch()
        self._refresh()
        self.go_slide()

    def run(self):
        if not self.path or not os.path.exists(self.path):
            messagebox.showinfo("DropYod", "Open a video first", parent=self); return
        prm = self._params()
        if prm is None:
            return
        self.stop_flag = False
        self._busy(True)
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
                elif m[0] == "batch_one":
                    k, nv, p, err = m[1]
                    self.log("%d / %d  %s%s" % (k + 1, nv, os.path.basename(p), ("  error: " + err) if err else ""))
                elif m[0] == "batch_done":
                    self._busy(False)
                    self.log("%d videos done" % len(m[1]))
                    for _p, r_, _e in m[1]:
                        if r_ is not None:
                            self._to_main(r_)
                    self._show_batch(m[1])
                elif m[0] == "error":
                    self._busy(False)
                    self.log("error: " + m[1])
                    messagebox.showerror("DropYod", m[1], parent=self)
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(100, self._poll)

    def _finish(self):
        self._busy(False)
        r = self.res
        ev = ["frame %d  (jump %.2f grey)" % (e["frame"] + 1, e["jump"]) for e in r["events"]]
        self.cmb_event.config(values=ev)
        self.v_event.set(ev[r["event"]] if r["event"] is not None else "")
        self._refresh()
        self.go_slide()
        self._to_main(r)
        self.log("done in %.1f s (%d frames)" % (r["seconds"], r["n"]))

    def _to_main(self, res):
        """The sliding angle to the Results column of the main window (when there is one)."""
        f = getattr(self.app, "report_sa", None)
        if f is not None:
            try:
                f(res)
            except Exception as e:          # the main window must not stop the analysis here
                self.log("not sent to the main window: %s" % e)

    def on_event(self, _e=None):
        if self.res is None:
            return
        vals = list(self.cmb_event.cget("values"))
        if self.v_event.get() in vals:
            sa.set_event(self.res, vals.index(self.v_event.get()))
            self._refresh()
            self.go_slide()

    def _refresh(self):
        r = self.res
        self.summary.delete("1.0", tk.END)
        lines = sa.summary_lines(r)
        self.summary.insert(tk.END, "\n".join(lines))
        self.summary.tag_add("head", "1.0", "1.end")
        self.summary.tag_config("head", font=th.tkf("body", "bold", True), foreground="#166534")
        for k, s in enumerate(lines):
            if s.startswith("!"):
                self.summary.tag_add("warn", "%d.0" % (k + 1), "%d.end" % (k + 1))
        self.summary.tag_config("warn", foreground="#BF360C")
        if np.isfinite(r["sa"]):
            self.lbl_sa.config(text="Sliding angle SA = %.2f°   (frame %d, t = %.2f s)"
                                    % (r["sa"], r["sa_frame"] + 1, r["t"][r["sa_frame"]]), fg="#00796B")
        else:
            self.lbl_sa.config(text="Sliding angle: none", fg="#BF360C")
        self.lbl_sa_how.config(text=r["sa_method"])
        c = r.get("contact")
        if c and c.get("px_per_mm") and not r.get("scale"):
            self.lbl_scale.config(text="used %.2f px/mm, %s" % (c["px_per_mm"], c["scale_source"]), fg="#00796B")
        elif c and not c.get("px_per_mm"):
            self.lbl_scale.config(text="no px/mm: 1 mm taken as ¼ of the drop base", fg="#BF360C")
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
        fig = Figure(figsize=(7.4, 5.2), dpi=th.fig_dpi(), layout="constrained")
        t = r["t"]
        f = r["fit"]
        gs = fig.add_gridspec(rows, 1, height_ratios=(2.0, 1.0, 1.4)[:rows])
        ax = fig.add_subplot(gs[0])
        ax.plot(t, r["theta"], ".", ms=2.5, color="#2979FF")
        ax.plot(t, f["speed"] * t + f["c"], "-", lw=1, color="#424242")
        ax.text(0.99, 0.04, "tilt from %s, %.3f°/s (%.3f°/frame)" % (r["source"].lower(), f["speed"],
                                                                     f["speed"] / r["fps"]),
                transform=ax.transAxes, ha="right", va="bottom", fontsize=9, color="#424242")
        if r.get("slide_frame") is not None:
            ax.axvline(r["t_S"], color="#D50000", lw=1)
            ax.plot([r["t_S"]], [r["sa_bright"]], "o", color="#D50000",
                    label=("brightness jump (published): %.2f°" if c else "brightness: SA %.2f°") % r["sa_bright"])
        if c and np.isfinite(c.get("sa_rolloff", np.nan)):
            ax.axvline(c["t_rolloff"], color="#00A152", lw=1, ls="--")
            ax.plot([c["t_rolloff"]], [c["sa_rolloff"]], "s", color="#00A152",
                    label="SA %.2f° (ISO: both lines ≥ 1 mm)" % c["sa_rolloff"])
        if c and np.isfinite(c.get("sa_rear", np.nan)):
            ax.plot([c["t_rear"]], [c["sa_rear"]], "^", color="#9E9E9E", ms=5,
                    label="both lines first move %.2f°" % c["sa_rear"])
        ax.set_ylabel("tilt θ_T / °")
        top = float(np.nanmax(r["theta"])) if np.isfinite(r["theta"]).any() else 1.0
        ax.set_ylim(-0.03 * top, 1.08 * top)
        if ax.get_legend_handles_labels()[0]:
            ax.legend(fontsize=9, frameon=False, loc="upper left")  # the tilt rises from 0: the upper left is empty
        ax2 = fig.add_subplot(gs[1], sharex=ax)
        ax2.plot(t, r["bright"], "-", lw=1, color="#7C4DFF")
        for k, e in enumerate(r["events"]):
            ax2.axvline(t[e["frame"]], color="#D50000" if k == r["event"] else "#FFAB91", lw=1)
        ax2.set_ylabel("mean grey")
        if c:
            ax3 = fig.add_subplot(gs[2], sharex=ax)
            ok = [q for q in c["recs"] if q["ok"]]
            on = c["onset"]
            if ok and np.isfinite(on["x0_rear"]):
                # distance downhill from where each contact point was at rest; in mm when the scale is known
                k = 1.0 / c["px_per_mm"] if c.get("px_per_mm") else 1.0
                unit = "mm" if c.get("px_per_mm") else "px"
                lim = on["roll_px"] * k
                dn = c["downhill"]
                rk, fk = ("x_left", "x_right") if dn > 0 else ("x_right", "x_left")
                tt = np.array([t[q["frame"]] for q in ok])
                fit = np.array([q.get("fit", True) for q in ok])
                for key, x0, col, name in ((rk, on["x0_rear"], "#2979FF", "rear (uphill)"),
                                           (fk, on["x0_front"], "#FF6D00", "front (downhill)")):
                    d = np.array([dn * (q[key] - x0) * k for q in ok])
                    ax3.plot(tt[fit], d[fit], ".", ms=3, color=col, label=name)
                    if (~fit).any():
                        ax3.plot(tt[~fit], d[~fit], "x", ms=3, color=col)
                ax3.axhline(lim, color="#00A152", lw=1, ls="--")
                ax3.text(1.0, lim, "%s (ISO 19403-7) " % ("1 mm" if unit == "mm" else "%.0f px" % lim),
                         color="#00A152", fontsize=9, va="bottom", ha="right",
                         transform=ax3.get_yaxis_transform())
                if np.isfinite(c.get("sa_rolloff", np.nan)):
                    ax3.axvline(c["t_rolloff"], color="#00A152", lw=1, ls="--")
                ax3.set_ylim(-0.4 * lim, 3.0 * lim)     # the part that matters: up to 3 mm
                ax3.legend(fontsize=9, frameon=True, framealpha=0.85, edgecolor="none", loc="upper left")
                ax3.set_ylabel("moved / %s" % unit)
            else:
                ax3.set_ylabel("moved")
            ax3.set_xlabel("time / s   (× = contact point from the outline only)")
        else:
            ax2.set_xlabel("time / s")
        for a in fig.axes:
            a.spines["top"].set_visible(False); a.spines["right"].set_visible(False)
        fig.suptitle(os.path.basename(r["path"]), fontsize=10)      # kept for the saved PNG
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

    def _show_batch(self, results):
        """The table of several videos in place of the video and plot (◀ back to them from the table)."""
        if self.batch_view is not None:
            self.batch_view.destroy()
        self.body.pack_forget()
        self.batch_view = BatchTable(self, results)
        self.batch_view.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=8)

    def _hide_batch(self):
        if self.batch_view is not None and self.batch_view.winfo_ismapped():
            self.batch_view.pack_forget()
            self.body.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=8)

    def _close(self):
        self.stop_flag = True
        if self.cap is not None:
            self.cap.release()
        if self.on_close is not None:
            self.on_close()
        else:
            self.destroy()


class BatchTable(tk.Frame):
    """Sliding angles of several videos in one table. Double-click a row to see that video in the main window."""
    COLS = (("video", "Video", 250), ("sa_deg", "SA / °", 70), ("sa_method", "How", 420),
            ("iso_rolloff_deg", "ISO roll-off", 85), ("both_lines_move_deg", "Both move", 80),
            ("keeps_sliding_deg", "Keeps sliding", 90), ("brightness_sa_deg", "Brightness", 80),
            ("advancing_deg", "θ adv", 60), ("receding_deg", "θ rec", 60), ("hysteresis_deg", "CAH", 55),
            ("px_per_mm", "px/mm", 65), ("warnings", "Warnings / error", 400))

    def __init__(self, win, results):
        super().__init__(win, bg=win.cget("bg"))
        self.win = win
        self.results = results
        self.title_text = "Sliding angles of %d videos" % len(results)
        bar = tk.Frame(self, bg=win.cget("bg")); bar.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=6)
        ttk.Button(bar, text="◀ Back to the video", command=win._hide_batch).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(bar, text="💾 Save CSV", command=self.save).pack(side=tk.LEFT)
        ttk.Button(bar, text="📋 Copy table", command=self.copy).pack(side=tk.LEFT, padx=4)
        tk.Label(bar, text="Double-click a row to see that video, its plot and its frames.",
                 fg="#5C6370", bg=win.cget("bg")).pack(side=tk.LEFT, padx=10)
        box = tk.Frame(self, bg=win.cget("bg")); box.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=8, pady=(8, 0))
        self.tv = ttk.Treeview(box, columns=[c[0] for c in self.COLS], show="headings")
        for key, name, wd in self.COLS:
            self.tv.heading(key, text=name)
            self.tv.column(key, width=wd, anchor="w" if key in ("video", "sa_method", "warnings") else "center",
                           stretch=key in ("sa_method", "warnings"))
        sx = ttk.Scrollbar(box, orient=tk.HORIZONTAL, command=self.tv.xview)
        sy = ttk.Scrollbar(box, orient=tk.VERTICAL, command=self.tv.yview)
        self.tv.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        sy.pack(side=tk.RIGHT, fill=tk.Y)
        sx.pack(side=tk.BOTTOM, fill=tk.X)
        self.tv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.tv.tag_configure("bad", foreground="#BF360C")
        self.rows = []
        for k, (p, r, err) in enumerate(results):
            row = sa.batch_row(p, r, err)
            if err:
                row["warnings"] = "ERROR: " + err
            self.rows.append(row)
            self.tv.insert("", tk.END, iid=str(k), values=[row[c[0]] for c in self.COLS],
                           tags=("bad",) if (err or row["sa_deg"] == "") else ())
        self.tv.bind("<Double-1>", self.open_row)

    def open_row(self, _e=None):
        sel = self.tv.selection()
        if not sel:
            return
        p, r, err = self.results[int(sel[0])]
        if r is None:
            messagebox.showinfo("DropYod", "%s\n\n%s" % (os.path.basename(p), err), parent=self); return
        self.win.show_result(p, r)

    def save(self):
        first = self.results[0][0] if self.results else "videos"
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                         initialdir=os.path.dirname(first),
                                         initialfile="sliding_angles_%d_videos.csv" % len(self.results))
        if f:
            sa.write_batch_csv(self.results, f)
            self.win.log("saved " + f)

    def copy(self):
        lines = ["\t".join(sa.BATCH_COLS)]
        lines += ["\t".join(str(row[c]) for c in sa.BATCH_COLS) for row in self.rows]
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.win.log("table copied to the clipboard (paste into Excel)")
