import tkinter as tk
from tkinter import filedialog, messagebox, ttk, simpledialog
import cv2
import numpy as np
from PIL import Image, ImageTk, ImageGrab
import math
import os
import shutil
import tempfile
import io
import ctypes
import csv
import queue
import threading
from collections import deque
import customtkinter as ctk
import dropix_pd as cpd
import dropix_ca as cca
import dropix_theme as th
import dropix_lang as lang
from dropix_guide import load_setting, save_setting
from dropix_steps import MethodButton, StepRail

th.apply_look("Daylight")              # colours and font (the Likit look), before anything is built

try: ctypes.windll.shcore.SetProcessDpiAwareness(1)
except: pass
# DropIX's own taskbar button and icon: without it Windows groups every pythonw.exe window (DSA Camera too) under one
# button that shows whichever icon came first. Must be set before the first window.
try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BUU.Chemistry.DropIX")
except Exception: pass

# --- Theme ---
APP_VERSION = "1.1.7"
APP_TITLE = "DropIX — drop shape analysis software V." + APP_VERSION + " (contact angle · sliding angle · surface tension) (Copyright © 2026)"
CANVAS_W = 900
CANVAS_H = int(CANVAS_W * 3 / 4)

THEME = {                    # the Likit palette (dropix_theme): cream ground, navy ink, mode tints
    "bg_main": "#FAF6EC",
    "bg_panel": "#FFFFFF",
    "bg_vid":   "#EEF3F8",
    "bg_tool":  "#FFFFFF",
    "bg_info":  "#F2ECDD",
    "bg_calib": "#F2ECDD",
    "bg_st":    "#FFF6D6",
    "bg_ca":    "#E3F0FB",
    "bg_sa":    "#E4F4EA",
    "accent":   "#1E88E5",
    "line_de":  "#FF1744",    # bright red
    "line_ds":  "#FF6D00",    # bright orange
    "line_base": "#2979FF",   # bright blue
    "line_tan": "#7C4DFF",    # bright purple
    "line_fit": "#D50000",    # bright red (Fit Curve)
    "roi_box":  "#29B6F6",
    "text_res": "#263238"
}

# --- Physics ---
GRAVITY = 9.81
RHO_LIQUID = 997  
RHO_AIR = 1.2
DELTA_RHO = RHO_LIQUID - RHO_AIR

# Shown by 'How it is calculated' in the Results column


def create_inverted_canvas_text(canvas, x, y, text, font, tags, fill="white", outline="black", anchor="center"):
    text_ids = []
    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]:
        text_ids.append(canvas.create_text(x + dx, y + dy, text=text, fill=outline, font=font, tags=tags, anchor=anchor))
    text_ids.append(canvas.create_text(x, y, text=text, fill=fill, font=font, tags=tags, anchor=anchor))
    return text_ids

class DraggablePoint:
    def __init__(self, canvas, x, y, on_drag_callback=None, color='#E91E63', radius=6, tag="point", label="", label_offset_x=0, label_offset_y=-20, label_fill="#FF1744"):
        self.canvas = canvas
        self.x = x; self.y = y; self.r = radius
        self.callback = on_drag_callback
        self.tag = tag
        self.id_oval = canvas.create_oval(x-radius, y-radius, x+radius, y+radius, outline=color, width=2, tags=tag)
        self.id_fill = canvas.create_oval(x-2, y-2, x+2, y+2, fill=color, tags=tag)
        self.id_text = create_inverted_canvas_text(canvas, x+label_offset_x, y+label_offset_y, text=label, fill=label_fill, outline="black", font=("Arial", 12, "bold"), tags=tag) if label else []

    def move(self, x, y):
        dx = x - self.x; dy = y - self.y
        self.canvas.move(self.id_oval, dx, dy)
        self.canvas.move(self.id_fill, dx, dy)
        for text_id in self.id_text:
            self.canvas.move(text_id, dx, dy)
        self.x = x; self.y = y
        if self.callback: self.callback()

    def contains(self, x, y):
        return (self.x - self.r*3 <= x <= self.x + self.r*3) and (self.y - self.r*3 <= y <= self.y + self.r*3)

class DropIXApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1920x1080")
        try:
            self.root.state("zoomed")          # made for a full screen
        except tk.TclError:
            pass
        self.root.configure(bg=THEME["bg_main"])

        # Video State
        self.cap = None; self.temp_file = None
        self.total_frames=0; self.fps=30; self.is_playing=False
        self.original_frame = None; self.display_frame = None
        self.current_time_var = tk.StringVar(value="00:00:000")
        self.total_time_var = tk.StringVar(value="00:00:000")
        self.is_time_entry_editing = False
        self.current_frame_var = tk.StringVar(value="0")
        self.total_frame_var = tk.StringVar(value="0")
        self.is_frame_entry_editing = False
        
        # Image Params
        self.v_bright = tk.IntVar(value=0)
        self.v_contrast = tk.IntVar(value=0)
        self.v_sat = tk.DoubleVar(value=0.0)
        self.v_thresh = tk.IntVar(value=180)
        self.use_binary = False
        self.use_differential = False
        self.v_diff_thresh = tk.IntVar(value=15)
        self.edge_pts_global = None
        self.erase_mode = False
        self.pen_mode = False
        self.v_diff_frames = tk.IntVar(value=5)
        self.prev_frames_raw = deque(maxlen=10)
        
        # Analysis State
        self.crop_rect = None; self.drag_mode = None; self.start_xy = (0,0)
        self.cropped_img = None
        self.rotated_img = None
        self.total_rotation = 0.0
        
        # Calc State
        self.ca_roi = None; self.roi_drag = False; self.rotate_roi = None
        self.baseline_params = None
        self.drop_contour = None
        self.fit_params = None
        self.drawn_fit_points = None
        
        self.scale_factor = None
        self._scale_od = None              # the needle OD the scale was made with; None: set by hand
        self.real_mm = 1.0
        self.img_scale_right = 1.0
        self.offset_x=0; self.offset_y=0
        self.fit_method = tk.StringVar(value="Young-Laplace")
        self.ca_result = None; self.edge_edited = False
        
        self.export_data_st = {}
        self.export_data_ca = {}
        self.last_mode_calc = None
        self.pd_result = None; self.pd_prof = None
        self.last_crop_box = None; self.video_path = None
        self.all_frames = None          # the darkest value of every pixel over the video: all drops in one picture
        self.auto_box = None            # the box around the largest drop and its needle (px of the video)
        self.box_is_auto = False        # the box on the screen is that one, not one drawn by hand
        self.see_all = False            # the video shows all_frames now

        self.calib_points = []; self.baseline_points = []; self.auto_scale_rect = None
        self.mode = "NONE"
        self.btn_set_baseline = None  # Reference to Set Baseline Points button
        self.btn_set_2point = None  # Reference to Set 2-Point button
        self.btn_set_box = None  # Reference to Set Box (Auto) button
        self.btn_select_roi = None  # Reference to Select ROI of Only Drop button
        self.btn_select_drop_rot = None  # Reference to Select Drop button in Rotation
        self.btn_pen = None
        self.btn_erase = None

        self._init_ui()

    def _init_ui(self):
        """Full-screen window, four panels: the numbered steps of the method (left), the original video (middle, top),
        the picture being analysed (middle, bottom), the results (right). A whole-video analysis (sliding angle, every
        frame, compare fits, pendant batch) takes the whole middle — no pop-up windows."""
        th.setup(self.root, load_setting("zoom"))
        lang.install()
        lang.set_lang(load_setting("lang", "EN"), self.root)
        R = self.root
        R.grid_columnconfigure(1, weight=0)
        R.grid_columnconfigure(2, weight=1)
        R.grid_rowconfigure(1, weight=1)
        S = th.SZ

        # === top bar: the name ===
        bar = tk.Frame(R, bg=th.BAR); bar.grid(row=0, column=0, columnspan=3, sticky="ew")
        tk.Frame(bar, bg=th.LINE, height=1).pack(side=tk.BOTTOM, fill=tk.X)
        tk.Label(bar, text="DropIX", bg=th.BAR, fg=th.BAR_INK, font=(th._FAMILY[0], th.PT(18), "bold")).pack(side=tk.LEFT, padx=(18, 8), pady=8)
        tk.Label(bar, text="drop shape analysis", bg=th.BAR,
                 fg=th.BAR_SOFT, font=(th._FAMILY[0], th.PT(th.SZ["small"]))).pack(side=tk.LEFT, pady=(4, 0))
        th.LButton(bar, "ⓘ  About", self.show_about, "outline",
                   height=28).pack(side=tk.RIGHT, padx=(0, 14), pady=6)
        self.seg_lang = ctk.CTkSegmentedButton(bar, values=["TH", "EN"], command=self.set_language, height=28,
                                               corner_radius=14, font=th.F(S["small"], "bold"), fg_color=th.PARCHMENT,
                                               bg_color=th.BAR, selected_color=th.BLUE, selected_hover_color=th.BLUE,
                                               unselected_color=th.PARCHMENT, unselected_hover_color=th.LINE,
                                               text_color=th.INK)
        self.seg_lang.pack(side=tk.RIGHT, padx=(0, 10), pady=6)
        self.seg_lang.set(lang.LANG[0])
        self._lang_colors()
        # size of the contents: from the screen at first, then as chosen here
        th.LButton(bar, "A+", lambda: self.change_zoom(+1), "outline", height=28, width=38).pack(side=tk.RIGHT, padx=(0, 14), pady=6)
        self.lbl_zoom = th.LLabel(bar, text="", font=th.F(S["small"]), text_color=th.INK_SOFT, fg_color=th.BAR, width=44)
        self.lbl_zoom.pack(side=tk.RIGHT, padx=2)
        th.LButton(bar, "A−", lambda: self.change_zoom(-1), "outline", height=28, width=38).pack(side=tk.RIGHT, pady=6)
        self.lbl_zoom.configure(text="%d %%" % round(100 * th.ZOOM[0]))

        # === left: choose the method first (top), then its numbered steps ===
        self.rail_box = tk.Frame(R, bg=th.CREAM, width=th.PX(370))
        self.rail_box.grid(row=1, column=0, sticky="nsw", padx=(14, 6), pady=12)
        self.rail_box.grid_propagate(False); self.rail_box.pack_propagate(False)
        th.LLabel(self.rail_box, text="Method", font=th.F(S["title"], "bold"), text_color=th.INK,
                  anchor="w").pack(fill=tk.X, padx=4, pady=(0, 6))
        self.tabs = {}
        for k, sub in (("CA", "Sessile drop: θ on a surface"), ("ST", "Pendant drop: γ of a liquid"),
                       ("SA", "Tilting stage: angle the drop slides")):
            b = MethodButton(self.rail_box, k, sub, lambda k=k: self.set_method(k))
            b.pack(fill=tk.X, pady=(0, 6))
            self.tabs[k] = b
        tk.Frame(self.rail_box, bg=th.LINE, height=1).pack(fill=tk.X, padx=4, pady=(6, 10))
        self.rail_title = th.LLabel(self.rail_box, text="", font=th.F(S["title"], "bold"), text_color=th.INK, anchor="w")
        self.rail_title.pack(fill=tk.X, padx=4, pady=(0, 6))
        self.rails = {k: StepRail(self.rail_box, k) for k in ("CA", "ST", "SA")}
        self._build_rail_ca(self.rails["CA"])
        self._build_rail_st(self.rails["ST"])
        self._build_rail_sa(self.rails["SA"])

        # === middle: original video (top) and the picture being analysed (bottom) ===
        mid = self.mid = tk.Frame(R, bg=th.CREAM, width=th.PX(760))
        mid.grid(row=1, column=1, sticky="nsw", padx=6, pady=12)
        mid.grid_propagate(False); mid.pack_propagate(False)
        self.video_aspect = 4 / 3.0
        self.pics = tk.Frame(mid, bg=th.CREAM)
        self.pics.grid_columnconfigure(0, weight=1)
        self.pics.grid_rowconfigure(0, weight=1, uniform="p")
        self.pics.grid_rowconfigure(1, weight=1, uniform="p")
        self.pics.pack(fill=tk.BOTH, expand=True)

        vc = th.card(self.pics, th.WHITE)
        vc.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
        vh = tk.Frame(vc, bg=th.WHITE); vh.pack(fill=tk.X, padx=14, pady=(10, 4))
        th.tile(vh, "▶", th.INK, 22).pack(side=tk.LEFT)
        th.label(vh, "  Original video", S["title"], "bold").pack(side=tk.LEFT)
        self.lbl_file = th.LLabel(vh, text="  no video yet", font=th.F(S["small"]), text_color=th.INK_SOFT, anchor="w")
        self.lbl_scale_left = th.LLabel(vh, text="", font=th.F(S["small"], "bold"), text_color=th.INK_SOFT)
        self.lbl_scale_left.pack(side=tk.RIGHT)              # first: a long file name must not cut the scale
        self.lbl_file.pack(side=tk.LEFT, padx=6)
        # player under the picture (packed first so it stays visible)
        pl = tk.Frame(vc, bg=th.WHITE); pl.pack(side=tk.BOTTOM, fill=tk.X, padx=14, pady=(4, 10))
        th.LButton(pl, "‹", lambda: self.step_frame(-1), "quiet", width=36).pack(side=tk.LEFT)
        self.btn_play = th.LButton(pl, "▶", self.toggle_play, "quiet", width=36)
        self.btn_play.pack(side=tk.LEFT, padx=4)
        th.LButton(pl, "›", lambda: self.step_frame(1), "quiet", width=36).pack(side=tk.LEFT)
        # frame and time boxes on the right get their room first; the slider takes what is left (a narrow screen
        # used to cut off the total time)
        tbox = tk.Frame(pl, bg=th.WHITE); tbox.pack(side=tk.RIGHT)
        for var, total, w in ((self.current_frame_var, self.total_frame_var, 70), (self.current_time_var, self.total_time_var, 100)):
            ent = ctk.CTkEntry(tbox, width=w, textvariable=var, font=th.F(S["small"]), justify="center", height=30,
                               border_color=th.LINE, fg_color=th.PARCHMENT, text_color=th.INK)
            ent.pack(side=tk.LEFT)
            tk.Label(tbox, text="/", bg=th.WHITE, fg=th.INK_SOFT).pack(side=tk.LEFT, padx=2)
            tk.Label(tbox, textvariable=total, bg=th.WHITE, fg=th.INK_SOFT).pack(
                side=tk.LEFT, padx=(0, 12 if var is self.current_frame_var else 0))
            if var is self.current_frame_var:
                self.ent_frame = ent
            else:
                self.ent_time = ent
        self.sl_frame = ttk.Scale(pl, from_=0, to=100, command=self.on_seek)
        self.sl_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=12)
        for ent, jump, fin, fout, esc in ((self.ent_time, self.jump_to_time_from_entry, self.on_time_entry_focus_in,
                                          self.on_time_entry_focus_out, self.cancel_time_entry),
                                         (self.ent_frame, self.jump_to_frame_from_entry, self.on_frame_entry_focus_in,
                                          self.on_frame_entry_focus_out, self.cancel_frame_entry)):
            ent.bind("<Return>", jump); ent.bind("<KP_Enter>", jump); ent.bind("<FocusIn>", fin)
            ent.bind("<FocusOut>", fout); ent.bind("<Escape>", esc)
        self.cv_vid = tk.Canvas(vc, bg=th.PARCHMENT, cursor="cross", highlightthickness=0, width=200, height=150)
        self.cv_vid.pack(fill=tk.BOTH, expand=True, padx=14)
        self.cv_vid.bind("<Configure>", self.on_vid_canvas_configure)
        self.cv_vid.bind("<ButtonPress-1>", self.on_vid_click)
        self.cv_vid.bind("<B1-Motion>", self.on_vid_drag)
        self.cv_vid.bind("<ButtonRelease-1>", self.on_vid_release)

        ac = th.card(self.pics, th.WHITE)
        ac.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        ah = tk.Frame(ac, bg=th.WHITE); ah.pack(fill=tk.X, padx=14, pady=(10, 4))
        self.tile_mode = th.tile(ah, "◔", th.MODES["CA"]["tile"], 22)
        self.tile_mode.pack(side=tk.LEFT)
        th.label(ah, "  Analysed", S["title"], "bold").pack(side=tk.LEFT)
        
        th.LButton(ah, "Clear marks", self.clear_all, "quiet", height=30, width=110).pack(side=tk.RIGHT)
        self.cv_res = tk.Canvas(ac, bg=th.PARCHMENT, highlightthickness=0, width=200, height=150)
        self.cv_res.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 12))
        self.cv_res.bind("<ButtonPress-1>", self.on_res_click)
        self.cv_res.bind("<B1-Motion>", self.on_res_drag)
        self.cv_res.bind("<ButtonRelease-1>", self.on_res_release)

        # a whole-video panel takes the whole middle
        self.panel_area = th.card(mid, th.WHITE)
        ph = tk.Frame(self.panel_area, bg=th.WHITE); ph.pack(fill=tk.X, padx=14, pady=(10, 4))
        self.panel_tile = th.tile(ph, "◔", th.MODES["CA"]["tile"], 22)
        self.panel_tile.pack(side=tk.LEFT)
        self.lbl_view = th.LLabel(ph, text="", font=th.F(S["title"], "bold"), text_color=th.INK)
        self.lbl_view.pack(side=tk.LEFT, padx=10)
        self.btn_back = th.LButton(ph, "◀  Back", lambda: self.set_method(self.method), "outline", height=30)
        self.view_box = tk.Frame(self.panel_area, bg=th.WHITE)
        self.view_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.views = {"picture": self.pics}
        self.view_titles = {}

        # === right: results ===
        from dropix_results import ResultsPanel
        self.results = ResultsPanel(R, on_copy_image=self.copy_image_clip, on_save_png=self.save_png,
                                    on_append_csv=self.append_csv, on_guide_more=self.open_guide, width=340)
        self.results.grid(row=1, column=2, sticky="nsew", padx=(6, 14), pady=12)
        self.method = None
        self.set_method("CA")
        self._update_scale_label()
        R.after(200, self._fit_middle)

    def _fit_middle(self):
        """Width of the middle: just wide enough for the two pictures (stacked) at the shape of the video, so there is no
        empty band beside them; a whole-video panel gets more room. The results column takes the rest."""
        try:
            self.root.update_idletasks()
            h = self.mid.winfo_height()
            if h < 100:
                h = self.root.winfo_height() - th.PX(90)
            if getattr(self, "current_view", "picture") == "picture":
                img_h = h / 2.0 - th.PX(118)          # each picture: half the height less its title and player rows
                w = img_h * self.video_aspect + th.PX(64)
                w = max(th.PX(520), min(w, self.root.winfo_width() * 0.5))
            else:
                w = max(th.PX(760), self.root.winfo_width() - self.rail_box.winfo_width() - th.PX(560))
            self.mid.configure(width=int(w))
            self.root.update_idletasks()
            # the results column in two columns when it is wide enough
            self.results.set_wide(self.results.winfo_width() > th.PX(760))
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ the steps of each method
    def _step_btn(self, parent, text, cmd, mode=None, kind="outline", **kw):
        if mode:
            m = th.MODES[mode]
            b = th.LButton(parent, text, cmd, color=m.get("btn", m["tile"]), hover=m.get("btn_hover", m["hover"]),
                           on=m.get("btn_on", m.get("on")), height=28, **kw)
        else:
            b = th.LButton(parent, text, cmd, kind, height=24, **kw)
        b.pack(fill=tk.X, pady=3)
        return b

    def _note(self, parent, text):
        th.LLabel(parent, text=text, font=th.F(th.SZ["small"]), text_color=th.INK_SOFT, anchor="w", justify="left",
                  wraplength=250).pack(fill=tk.X, pady=(2, 4))

    def _entry(self, parent, label, value, width=80):
        r = tk.Frame(parent, bg=th.WHITE); r.pack(fill=tk.X, pady=2)
        th.label(r, label, th.SZ["body"], color=th.INK_SOFT).pack(side=tk.LEFT)
        e = ctk.CTkEntry(r, width=width, height=30, border_color=th.LINE, fg_color=th.PARCHMENT, text_color=th.INK,
                         font=th.F())
        e.insert(0, value); e.pack(side=tk.RIGHT)
        return e

    def _video_step(self, rail, hint):
        s = rail.add("video", "Open the video", hint)
        self._step_btn(s.body, "📂  Open video …", self.load_video, rail.mode)
        adj = self._fold(s.body, "Image adjustments", th.WHITE)
        if not hasattr(self, "btn_binary"):
            self._build_adjustments(adj)
        else:
            self._note(adj, "Set in the Contact angle steps; they apply to every method.")
        return s

    def _frame_step(self, rail, hint, optional=False):
        s = rail.add("frame", "Pick the frame", hint, optional=optional)
        self._note(s.body, "Slider under the video.")
        r = tk.Frame(s.body, bg=th.WHITE); r.pack(fill=tk.X)
        th.LButton(r, "‹ previous", lambda: self.step_frame(-1), "quiet", height=30).pack(side=tk.LEFT, expand=True, fill=tk.X)
        th.LButton(r, "next ›", lambda: self.step_frame(1), "quiet", height=30).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(6, 0))
        self._step_btn(s.body, "This frame ✓", lambda: rail.done("frame", self._frame_text()))
        return s

    def _save_step(self, rail):
        s = rail.add("save", "Save the results", "copy, picture, CSV")
        self._step_btn(s.body, "📋  Copy result", self.results_copy)
        self._step_btn(s.body, "💾  Picture (PNG) …", self.save_png)
        self._step_btn(s.body, "📑  Append to CSV …", self.append_csv)
        self._step_btn(s.body, "💾  Session (CSV) …", self.results_save)
        return s

    def _build_adjustments(self, adj):
        self.create_entry_slider(adj, "Brightness", self.v_bright, -100, 100, 0)
        self.create_entry_slider(adj, "Contrast", self.v_contrast, -50, 100, 1)
        self.btn_binary = th.LButton(adj, "Solid Black (Off)", self.toggle_binary, "quiet", height=28, width=120)
        self.btn_binary.grid(row=2, column=0, sticky="w", pady=2)
        ttk.Scale(adj, from_=0, to=255, variable=self.v_thresh, command=self._snap_int(self.v_thresh, self.on_live_adjust)).grid(row=2, column=1, sticky="ew", padx=6)
        self.btn_diff = th.LButton(adj, "Differential (Off)", self.toggle_differential, "quiet", height=28, width=120)
        self.btn_diff.grid(row=3, column=0, sticky="w", pady=2)
        ttk.Scale(adj, from_=0, to=100, variable=self.v_diff_thresh, command=self._snap_int(self.v_diff_thresh, self.on_live_adjust)).grid(row=3, column=1, sticky="ew", padx=6)
        th.label(adj, "Diff frames", th.SZ["small"]).grid(row=4, column=0, sticky="w")
        ttk.Scale(adj, from_=1, to=20, variable=self.v_diff_frames, command=self.on_diff_frames_change).grid(row=4, column=1, sticky="ew", padx=6)
        adj.grid_columnconfigure(1, weight=1)

    def _build_rail_ca(self, rail):
        self._video_step(rail, "a drop sitting on the sample")
        self._frame_step(rail, "the frame to measure")
        s = rail.add("measure", "Measure the angle", "Auto: baseline, edge, angle")
        self._step_btn(s.body, "⚡  Auto", self.auto_contact_angle, "CA")
        r = tk.Frame(s.body, bg=th.WHITE); r.pack(fill=tk.X, pady=(4, 0))
        th.label(r, "Fit", th.SZ["body"], color=th.INK_SOFT).pack(side=tk.LEFT)
        ctk.CTkOptionMenu(r, variable=self.fit_method, values=list(cca.METHODS), height=28, corner_radius=th.RAD,
                          fg_color=th.PARCHMENT, button_color=th.SAND, button_hover_color=th.TODO, text_color=th.INK,
                          dropdown_fg_color=th.WHITE, dropdown_text_color=th.INK, font=th.F()).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 0))
        self.lbl_fit_info = th.LLabel(s.body, text="", font=th.F(th.SZ["small"]), text_color=th.INK_SOFT, anchor="w",
                                      justify="left", wraplength=250)
        self.lbl_fit_info.pack(fill=tk.X, pady=(4, 0))
        self.fit_method.trace_add("write", lambda *a: self.lbl_fit_info.configure(text="Fit: " + cca.METHOD_INFO.get(self.fit_method.get(), "")))
        self.lbl_fit_info.configure(text="Fit: " + cca.METHOD_INFO.get(self.fit_method.get(), ""))
        cr = self._fold(s.body, "Crop first", th.WHITE)
        self._note(cr, "Drag a box on the video, then:")
        self._step_btn(cr, "✂  Crop", self.do_crop)
        man = self._fold(s.body, "By hand", th.WHITE)
        self.btn_set_baseline = self._step_btn(man, "1  Baseline: click B1, B2", self.start_baseline)
        self._step_btn(man, "2  Apply the baseline", self.apply_baseline)
        self.btn_select_roi = self._step_btn(man, "3  Select the drop", self.start_roi_ca)
        self._step_btn(man, "4  Find the edge", self.calc_drop_fit)
        r = tk.Frame(man, bg=th.WHITE); r.pack(fill=tk.X, pady=2)
        th.label(r, "edit points", th.SZ["small"], color=th.INK_SOFT).pack(side=tk.LEFT)
        self.btn_pen = th.LButton(r, "✏", self.toggle_pen_mode, "on", height=30, width=40)
        self.btn_pen.pack(side=tk.LEFT, padx=6)
        self.btn_erase = th.LButton(r, "🧹", self.toggle_erase_mode, "quiet", height=30, width=40)
        self.btn_erase.pack(side=tk.LEFT)
        self._step_btn(man, "5  Fit the edge", self.fit_edge)
        self._step_btn(man, "6  Calculate the angle", self.calc_contact_angle_final)
        s = rail.add("more", "Every frame · compare fits", "θ over time", optional=True)
        self._note(s.body, "θ over time runs by itself after a measurement. Every frame: more settings. "
                           "Compare fits: every fit on the frame shown, with the one recommended.")
        self._step_btn(s.body, "🎞  Every frame …", self.open_video_ca_window)
        self._step_btn(s.body, "⚖  Compare fits", self.compare_all_fits)
        self._save_step(rail)
        rail.point_next()

    def _build_rail_st(self, rail):
        self._video_step(rail, "a drop hanging from the needle")
        s = self._frame_step(rail, "chosen for you: the largest drop", optional=True)
        self._note(s.body, "One picture is measured, and the shape gives γ best when the drop is large, just before it "
                           "falls. DropIX looks for that frame when the video opens. Change it only if you want "
                           "another drop. Every drop and Batch do not use it.")
        s = rail.add("crop", "Crop the drop with the needle", "keep the needle in the box")
        self._note(s.body, "The video shows all its frames in one picture, so the largest drop is in it, and a box is "
                           "drawn for you. Check it, then press Crop.")
        self.btn_all_frames = self._step_btn(s.body, "🎞  All frames in one picture", self.toggle_all_frames)
        self._note(s.body, "To draw it yourself: drag a box around the drop AND the needle above it. Keep a piece of needle at "
                           "least as long as the needle is wide (2–3 times is better), and some white on both sides "
                           "and below.")
        self._note(s.body, "Why: the needle width gives the scale (px → mm), and the drop starts where the needle "
                           "ends. Without the needle γ is wrong.")
        self._step_btn(s.body, "✂  Crop", self.do_crop)
        rot = self._fold(s.body, "Turn to vertical", th.WHITE)
        self.btn_select_drop_rot = self._step_btn(rot, "Select the drop", self.start_rotate_roi)
        self._step_btn(rot, "Auto rotate", self.perform_auto_rotate)
        self._step_btn(rot, "Reset", self.reset_rotate)
        self.lbl_rot = th.LLabel(rot, text="Rotation angle: 0.0°", font=th.F(th.SZ["small"]), text_color=th.BLUE_INK, anchor="w")
        self.lbl_rot.pack(fill=tk.X)
        s = rail.add("setup", "Needle and liquid", "needle OD, Δρ")
        self.ent_needle_od = self._entry(s.body, "Needle OD (mm)", f"{cpd.NEEDLE_OD_MM:g}")
        self._note(s.body, "OD = outer diameter of the needle. Measure it: 1 % off here is 2 % off in γ.")
        self.ent_drho = self._entry(s.body, "Δρ (kg/m³)", "997.0")
        self._step_btn(s.body, "Scale from the needle width", self.auto_scale_needle)
        hand = self._fold(s.body, "Scale by hand", th.WHITE)
        self.ent_real = self._entry(hand, "Real distance (mm)", "1.0", 70)
        self.btn_set_2point = self._step_btn(hand, "Click 2 points", self.start_calib_manual)
        self.btn_set_box = self._step_btn(hand, "Box on the needle", self.start_calib_box)
        self._step_btn(hand, "Set the scale", self.calculate_final_scale)
        ab = self._fold(s.body, "Two-diameter constants", th.WHITE)
        self.cmb_const = ttk.Combobox(ab, state="readonly", values=["Exact fit (a 0.3136, b -2.636)", "Goy 2017 (a 0.345, b -2.5)", "Custom"])
        self.cmb_const.current(0); self.cmb_const.pack(fill=tk.X, pady=2); self.cmb_const.bind("<<ComboboxSelected>>", self.on_const_preset)
        self.ent_a = self._entry(ab, "a", "0.3136")
        self.ent_b = self._entry(ab, "b", "-2.636")
        s = rail.add("measure", "Measure the surface tension", "Young–Laplace fit")
        self._step_btn(s.body, "Fit Young–Laplace profile", self.calc_yl_fit, "ST")
        self._note(s.body, cpd.METHOD_INFO["Young–Laplace fit"])
        self._step_btn(s.body, "Two-diameter (DE, DS)", self.calc_st)
        self._note(s.body, cpd.METHOD_INFO["Two-diameter"])
        s = rail.add("every", "Every drop of the video", "mean ± s.d., γ over time", optional=True)
        self._note(s.body, cpd.METHOD_INFO["Every drop"] + " Uses the crop of step 3.")
        self.btn_st_every = self._step_btn(s.body, "💧  Every drop", self.st_every_frame, "ST")
        more = self._fold(s.body, "Settings", th.WHITE)
        self.ent_st_every = self._entry(more, "every n-th frame", "1", 70)
        self.v_st_whole = tk.BooleanVar(value=False)
        ctk.CTkSwitch(more, text="Also the rest of each drop", variable=self.v_st_whole, font=th.F(th.SZ["small"]),
                      text_color=th.INK, progress_color=th.MODES["ST"]["tile"]).pack(anchor="w", pady=4)
        self._note(more, "Fits all frames (slow): shows how γ changes while a drop grows. The result stays the same.")
        self._step_btn(s.body, "■  Stop", lambda: setattr(self, "_st_stop", True))
        self.lbl_st_every = th.LLabel(s.body, text="", font=th.F(th.SZ["small"]), text_color=th.INK_SOFT, anchor="w")
        self.lbl_st_every.pack(fill=tk.X)
        s = rail.add("batch", "Many videos → isotherm / CMC", "γ–ln c, CMC", optional=True)
        self._note(s.body, cpd.METHOD_INFO["Batch"])
        self._step_btn(s.body, "📊  Batch …", self.open_batch_window)
        self._save_step(rail)
        rail.point_next()

    def _build_rail_sa(self, rail):
        s = rail.add("video", "Open the video", "a drop on the tilting stage")
        self._step_btn(s.body, "📂  Open video …", self.load_video, "SA")
        
        s = rail.add("settings", "Settings", "contact line or brightness")
        self.v_sa_contact = tk.BooleanVar(value=True)
        ctk.CTkSwitch(s.body, text="Contact line (ISO 19403-7)",
                      variable=self.v_sa_contact, font=th.F(th.SZ["small"]), text_color=th.INK,
                      progress_color=th.MODES["SA"]["tile"]).pack(anchor="w", pady=4)
        import dropix_sa as sa
        how = th.LLabel(s.body, text="", font=th.F(th.SZ["small"]), text_color=th.INK_SOFT, anchor="w", justify="left",
                        wraplength=250)
        how.pack(fill=tk.X, pady=(2, 4))
        show_how = lambda *a: how.configure(text=sa.METHOD_INFO["contact" if self.v_sa_contact.get() else "brightness"])
        self.v_sa_contact.trace_add("write", show_how); show_how()
        self._note(s.body, "Tilt and more settings: top of the panel.")
        self._step_btn(s.body, "OK ✓", lambda: rail.done("settings", "contact line" if self.v_sa_contact.get() else "brightness only"))
        s = rail.add("find", "Find the sliding angle", "the tilt when the drop rolls off")
        self._step_btn(s.body, "▶  Find SA", self._sa_run, "SA")
        s = rail.add("many", "Several videos", "one table", optional=True)
        self._step_btn(s.body, "📚  Several videos …", lambda: self._sa_call("run_batch"))
        s = rail.add("save", "Save the results", "table, plot, frame")
        self._step_btn(s.body, "💾  Table (CSV) …", lambda: self._sa_call("save_csv"))
        self._step_btn(s.body, "🖼  Plot (PNG) …", lambda: self._sa_call("save_plot"))
        self._step_btn(s.body, "🖼  Frame (PNG) …", lambda: self._sa_call("save_frame"))
        self._step_btn(s.body, "💾  Session (CSV) …", self.results_save)
        rail.point_next()

    def _sa_call(self, name):
        self.open_sa_window()
        getattr(self.sa_window, name)()

    def _sa_run(self):
        self.open_sa_window()
        self.sa_window.v_contact.set(bool(self.v_sa_contact.get()))
        self.sa_window.run()

    def results_copy(self):
        self.results.copy_current()
        self.rails[self.method].done("save", "copied", go_next=False)

    def results_save(self):
        self.results.save_table()
        self.rails[self.method].done("save", "saved", go_next=False)

    def _frame_text(self):
        return f"frame {self.current_frame_var.get()} · {self.current_time_var.get()}"

    def _steps_video_loaded(self):
        name = os.path.basename(self.video_path) if self.video_path else ""
        for k, rail in self.rails.items():
            for key in rail.order[1:]:
                rail.reset(key)
            rail.done("video", name)
        self._auto_for = self._auto_k = None            # also when the same file is opened again
        self.all_frames = self.auto_box = None          # both belong to the video before
        if self.box_is_auto:
            self.crop_rect, self.box_is_auto = None, False
        self.show_all_frames(False)
        self._auto_frame()

    def _auto_frame(self):
        """Surface tension: look for the frame to measure in the background, once for each opened video."""
        if self.method != "ST" or not self.video_path or getattr(self, "_auto_for", None) == self.video_path:
            return
        self._auto_for = path = self.video_path
        self._auto_q = q = queue.Queue()
        rail = self.rails["ST"]
        if self.sl_frame.get() > 0:                     # a frame was chosen by hand already
            return
        rail.status("frame", "looking for the largest drop …")
        try:
            od = float(self.ent_needle_od.get())
        except ValueError:
            od = cpd.NEEDLE_OD_MM

        def work():
            try:
                stop = lambda: self._auto_q is not q
                scan = cpd.scan_video(path, stop=stop, max_frames=900, picture=True)
                q.put((cpd.best_frame(path, od, stop=stop, scan=scan), scan))
            except Exception:
                q.put((None, None))

        def poll():
            if self._auto_q is not q:                   # another video was opened
                return
            try:
                k, scan = q.get_nowait()
            except queue.Empty:
                self.root.after(150, poll)
                return
            if scan is not None and scan["picture"] is not None:
                self.all_frames = cv2.cvtColor(scan["picture"], cv2.COLOR_GRAY2RGB)
                self.auto_box = cpd.crop_box(scan, scan["picture"].shape)
            if self.sl_frame.get() > 0 or self.is_playing or rail.steps["crop"].state == "done":
                return                                  # the user was faster: keep what they chose
            if k is None:
                rail.status("frame", "not found by itself: move the slider under the video to a large drop")
                return
            self.sl_frame.set(k)
            self.set_frame(k)
            rail.done("frame", f"{self._frame_text()} · chosen for you", go_next=False)
            self._auto_k = k
            if self.crop_rect is None or self.box_is_auto:
                self.show_all_frames(True)
        threading.Thread(target=work, daemon=True).start()
        self.root.after(150, poll)

    def _steps_frame_moved(self):
        for k in ("CA", "ST"):
            rail = self.rails[k]
            if rail.steps["frame"].state != "done":
                rail.status("frame", self._frame_text())
            elif k == "ST" and getattr(self, "_auto_k", None) is not None:      # moved away from the chosen frame
                self._auto_k = None
                rail.done("frame", self._frame_text(), go_next=False)

    def _steps_measured(self, kind):
        rail = self.rails.get(kind)
        if rail is None:
            return
        if "frame" in rail.steps and rail.steps["frame"].state != "done":
            rail.done("frame", self._frame_text(), go_next=False)
        for key in ("crop", "setup"):
            if key in rail.steps and rail.steps[key].state != "done":
                rail.done(key, None, go_next=False)
        rail.done("measure", self.results.current["big"] if self.results.current else "done")

    def set_method(self, m):
        """Show the steps of a method and its work area (sliding angle: its panel; the others: the two pictures)."""
        self.method = m
        mode = th.MODES[m]
        for k, b in self.tabs.items():
            b.set_on(k == m)
        for k, r in self.rails.items():
            if k == m:
                r.pack(fill=tk.BOTH, expand=True)
            else:
                r.pack_forget()
        self.rail_title.configure(text=f"{mode['name']}: steps")
        self.tile_mode.configure(text=mode["icon"], fg_color=mode["tile"], text_color=mode.get("on", th.WHITE))
        self.results.guide.set_mode(m)
        self.panel_tile.configure(text=mode["icon"], fg_color=mode["tile"], text_color=mode.get("on", th.WHITE))
        if m == "SA":
            self.open_sa_window()
        else:
            self._show_view("picture")
        self._auto_frame()

    def _show_view(self, name):
        """The two pictures, or one whole-video panel across the middle."""
        for n, w in self.views.items():
            if n != "picture" and n != name:
                w.pack_forget()
        if name == "picture":
            self.panel_area.pack_forget()
            self.pics.pack(fill=tk.BOTH, expand=True)
            self.current_view = name
            self._fit_middle()
            if not self.cv_res.find_withtag("img"):
                self.root.after(30, self.show_res)
        else:
            self.pics.pack_forget()
            self.panel_area.pack(fill=tk.BOTH, expand=True)
            self.current_view = name
            self._fit_middle()
            self.views[name].pack(fill=tk.BOTH, expand=True)
            self.lbl_view.configure(text=self.view_titles.get(name, ""))
            if name == "sa":
                self.btn_back.pack_forget()
            else:
                self.btn_back.pack(side=tk.LEFT, padx=6)
        self.current_view = name

    def _set_panel(self, name, widget, title):
        """Put a whole-video panel into the middle in place of an older one of the same kind."""
        old = self.views.get(name)
        if old is not None and old is not widget:
            try:
                old.destroy()
            except tk.TclError:
                pass
        self.views[name] = widget
        self.view_titles[name] = title
        self._show_view(name)

    def _fold(self, parent, title, bg, open_=False):
        """A line that opens and closes the settings under it (needed only now and then). Returns their frame."""
        holder = tk.Frame(parent, bg=bg); holder.pack(fill=tk.X, pady=(4, 0))
        body = tk.Frame(holder, bg=bg)
        state = {"open": open_}
        btn = ctk.CTkButton(holder, text="", fg_color="transparent", hover_color=th.PARCHMENT, text_color=th.BLUE_INK,
                            anchor="w", height=26, font=th.F(th.SZ["small"], "bold"), corner_radius=th.RAD)

        def flip():
            state["open"] = not state["open"]
            btn.configure(text=("▾  " if state["open"] else "›  ") + title)
            if state["open"]:
                body.pack(fill=tk.X, padx=6, pady=(0, 6))
            else:
                body.pack_forget()
        btn.configure(text=("▾  " if open_ else "›  ") + title, command=flip)
        btn.pack(fill=tk.X)
        if open_:
            body.pack(fill=tk.X, padx=6, pady=(0, 6))
        return body

    def _update_scale_label(self):
        if not hasattr(self, "lbl_scale_left"):
            return
        if self.scale_factor:
            self.lbl_scale_left.config(text=f"Scale: {self.scale_factor:.2f} px/mm", fg="#2E7D32")
        else:
            self.lbl_scale_left.config(text="no scale", fg="#94A3B8")

    def _report(self, kind, big, sub="", details=(), warnings=(), value="", how="", data=None, note=""):
        """A result to the Results column (and its session table), with the video, frame and time shown now."""
        if not hasattr(self, "results"):
            return
        self.results.show(kind, big, sub, details, warnings, value=value, how=how,
                          video=os.path.basename(self.video_path) if self.video_path else "",
                          frame=self.current_frame_var.get(), t=self.current_time_var.get(), data=data, note=note)
        self._steps_measured(kind)

    # ------------------------------------------------------------------ values over time -> Results
    def series_ca(self, records, video=None, report=True):
        """Contact angle of every frame -> the Over time card (report: also the mean as the result)."""
        ok = [r for r in records if r.get("ok")]
        if not ok or not hasattr(self, "results"):
            return
        t = [r["t"] for r in ok]
        f = lambda v: "" if v is None or not np.isfinite(v) else round(float(v), 2)
        rows = [(r["frame"] + 1, round(r["t"], 3), f(r["left"]), f(r["right"]), f(r["mean"]),
                 f(r.get("width_px")), f(r.get("height_px"))) for r in records]
        name = os.path.basename(video or self.video_path or "")
        self.results.show_series("CA", f"contact angle of every frame · {name}", "time / s", t,
                                 [("left", [r["left"] for r in ok], th.MODES["CA"]["ink"], "."),
                                  ("right", [r["right"] for r in ok], "#F97316", "."),
                                  ("mean", [r["mean"] for r in ok], th.MODES["CA"]["tile"], "-")],
                                 ["frame", "t (s)", "θ left", "θ right", "θ mean", "base px", "height px"], rows,
                                 ylabel="θ / °")
        if not report:
            return
        a = np.array([r["mean"] for r in ok])
        self._report("CA", f"{a.mean():.1f}°", f"every frame: {len(ok)} of {len(records)} frames, s.d. {a.std():.2f}°",
                     [("first", f"{a[0]:.1f}°"), ("last", f"{a[-1]:.1f}°"), ("min / max", f"{a.min():.1f} / {a.max():.1f}°"),
                      ("frames", f"{len(ok)} / {len(records)}")], value=f"{a.mean():.1f}° (mean of {len(ok)} frames)",
                     how="every frame", note="Every frame: the same fit on each frame; the mean is shown.")
        self.rails["CA"].done("more", f"{len(ok)} frames", go_next=False)

    def series_st(self, records, title, xkey="t", xlabel="time / s"):
        """Surface tension against time (every frame) or drop age (batch) -> the Over time card."""
        ok = [r for r in records if r.get("ok", True) and np.isfinite(r.get("gamma", r.get("gamma_fit", np.nan)))]
        if not ok or not hasattr(self, "results"):
            return
        g = lambda r: r.get("gamma", r.get("gamma_fit"))
        x = [r[xkey] for r in ok]
        rows = []
        for r in records:
            gv = g(r)
            rows.append((r.get("frame", r.get("cycle_i", 0)) + 1, round(r[xkey], 3),
                         "" if gv is None or not np.isfinite(gv) else round(gv, 2),
                         "" if not np.isfinite(r.get("Bo", np.nan)) else round(r["Bo"], 4),
                         "" if not np.isfinite(r.get("rms_px", np.nan)) else round(r["rms_px"], 2),
                         r.get("note", "")))
        mk = ".-" if xkey == "t" else "o"          # a batch: points of many drops, not one line through them
        curves = [("γ", [g(r) for r in ok], th.MODES["ST"]["tile"], mk)]
        self.results.show_series("ST", title, xlabel, x, curves,
                                 ["frame" if xkey == "t" else "drop", "t (s)" if xkey == "t" else "age (s)", "γ (mN/m)",
                                  "Bo", "rms px", "note"], rows, ylabel="γ / mN m⁻¹")

    def series_drops(self, m, title):
        """Every drop of a video (dropix_pd.measure_drops) -> the Over time card: the length of the drop with the start
        and the end of each one, and under it, on the same time, γ."""
        recs, scan = m["records"], m["scan"]
        length, unit = (m["length_mm"], "drop length / mm") if m["length_mm"] is not None else (scan["tip"] / scan["scale"], "lowest point / px")
        spans = [(d["t0"], d["t1"], *[float(scan["t"][k]) for k in cpd.life_frames(d, scan["t"])[[0, -1]]], d["fell"])
                 for d in m["drops"]]
        num = lambda v, n: round(v, n) if np.isfinite(v) else ""
        rows = [(r["frame"] + 1, round(r["t"], 3), "" if r["drop"] is None else r["drop"] + 1, num(r["gamma"], 2), num(r["Bo"], 4),
                 num(r["rms_px"], 2), r["note"]) for r in recs]
        used, rest = [r for r in recs if r.get("used")], [r for r in recs if r["ok"] and not r.get("used")]
        ink, tile = th.MODES["ST"]["ink"], th.MODES["ST"]["tile"]
        self.results.show_drops("ST", title, (scan["t"], length, unit), spans,
                                [("in the result", [r["t"] for r in used], [r["gamma"] for r in used], ink)]
                                + ([("other frames", [r["t"] for r in rest], [r["gamma"] for r in rest], tile)] if rest else []),
                                (m["totals"]["mean"], m["totals"]["sd"]),
                                ["frame", "t (s)", "drop", "γ (mN/m)", "Bo", "rms px", "note"], rows)

    def st_every_frame(self):
        """Every drop of the video with the crop and turn of the main window: where each drop starts and falls, and the
        Young–Laplace fit at 75–95 % of its life. Runs in the background; the result goes to the Results column."""
        if not self.video_path or self.last_crop_box is None:
            messagebox.showinfo("DropIX", "Open the video and crop the drop with the needle at the top first (step 3)")
            return
        if getattr(self, "_st_worker", None) is not None and self._st_worker.is_alive():
            return
        try:
            every = max(1, int(float(self.ent_st_every.get() or 1)))
            od = float(self.ent_needle_od.get())
        except ValueError:
            messagebox.showerror("DropIX", "Every n-th frame and the needle OD must be numbers"); return
        self._needle_scale_follows_od(od)
        args = (self.video_path, self.last_crop_box, od, self.get_drho(), self.scale_factor or None, self.total_rotation, every,
                bool(self.v_st_whole.get()))
        self._st_stop = False
        self._st_q = q = queue.Queue()

        def work():
            try:
                q.put(("done", cpd.measure_drops(*args, stop=lambda: self._st_stop, progress=lambda p: q.put(("p", p)))))
            except Exception as e:
                q.put(("error", str(e)))

        self.lbl_st_every.configure(text="working …")
        self._st_worker = threading.Thread(target=work, daemon=True)
        self._st_worker.start()
        self.root.after(200, self._st_poll)

    def _st_poll(self):
        try:
            while True:
                kind, m = self._st_q.get_nowait()
                if kind == "p":
                    self.lbl_st_every.configure(text="working … %d %%" % (100 * m))
                elif kind == "error":
                    self.lbl_st_every.configure(text="Fit failed: " + m)
                    return
                else:
                    self._st_done(m)
                    return
        except queue.Empty:
            pass
        self.root.after(200, self._st_poll)

    def _st_done(self, m):
        recs, drops, tot = m["records"], m["results"], m["totals"]
        self.lbl_st_every.configure(text="%d of %d frames fitted" % (sum(r["ok"] for r in recs), len(recs)))
        if not drops:
            self.lbl_st_every.configure(text="No drop was measured: crop the drop with a piece of needle above it")
            return
        self.series_drops(m, f"every drop · {os.path.basename(self.video_path)}")
        nd, n, g = tot["nd"], tot["n"], [d["gamma"] for d in drops]
        life = "each at %d–%d %% of its life" % (100 * cpd.LIFE[0], 100 * cpd.LIFE[1])
        sd = f"{tot['sd']:.2f}" if nd > 1 else ""
        warn = []
        if m["stopped"]:
            warn.append("Stopped before the end: only the drops measured so far.")
        per = float(np.median([d["n"] for d in drops]))
        if per < 3:
            warn.append("Only %d frame%s of each drop can be used: feed slower (10 s per drop or more) or record more frames per second."
                        % (round(per), "" if round(per) == 1 else "s"))
        far = [d for d, keep in zip(drops, cpd.keep_mask(g)) if not keep]
        if far:
            warn.append("Far from the other drops, but still in the mean: " + ", ".join("drop %d (%.1f)" % (d["drop"] + 1, d["gamma"]) for d in far)
                        + ". Look at it in the video.")
        lost = len(m["drops"]) - nd
        if lost:
            warn.append("%d drops could not be fitted and are not in the mean." % lost)
        details = [("s.d. of the drops", f"± {sd} mN/m" if sd else "one drop only"), ("drops (nd)", str(nd)), ("frames (n)", str(n)),
                   ("mean of the frames", f"{tot['mean_frames']:.2f}" + (f" ± {tot['sd_frames']:.2f}" if n > 1 else "")),
                   ("lowest / highest drop", f"{min(g):.2f} / {max(g):.2f}")]
        if m["left_out"]:
            details.append(("small drops left out", str(m["left_out"])))
        self._report("ST", f"{tot['mean']:.2f} mN/m",
                     (f"mean of {nd} drops, s.d. {sd} mN/m, " if sd else "one drop, ") + life, details, warn,
                     value=f"{tot['mean']:.2f}{' ± ' + sd if sd else ''} mN/m (nd = {nd}, n = {n})", how="every drop",
                     data=dict(gamma=round(tot["mean"], 3), sd_drops=round(tot["sd"], 3) if sd else "", nd=nd, n_frames=n,
                               gamma_frames=round(tot["mean_frames"], 3), sd_frames=round(tot["sd_frames"], 3) if n > 1 else ""),
                     note=cpd.METHOD_INFO["Every drop"])
        self.rails["ST"].done("every", f"{tot['mean']:.2f} mN/m · {nd} drop{'' if nd == 1 else 's'}", go_next=False)

    def report_sa(self, res, add=True):
        """A sliding angle from the sliding angle window to the Results column."""
        if not hasattr(self, "results"):
            return
        import dropix_sa as sa
        if "sa" not in res:
            sa.reported_sa(res)
        ok = bool(np.isfinite(res["sa"]))
        c = res.get("contact") or {}
        f = res["fit"]
        big = f"{res['sa']:.2f}°" if ok else "none"
        details = [("tilt from", res["source"]), ("stage speed", f"{f['speed']:.3f} °/s")]
        if ok:
            k = res["sa_frame"]
            details.append((f"frame (t = {res['t'][k]:.2f} s)", f"{k + 1}"))
        num = lambda v: v is not None and np.isfinite(v)
        if c:
            if num(c.get("sa_rear")): details.append(("both lines move", f"{c['sa_rear']:.2f}°"))
            if num(c.get("sa_steady")) and c["onset"].get("steady") != c["onset"].get("rear"):
                details.append(("keeps sliding", f"{c['sa_steady']:.2f}°"))
            if "theta_adv" in c:
                details.append(("θ adv / rec", f"{c['theta_adv']:.1f}° / {c['theta_rec']:.1f}°  (hysteresis {c['cah']:.1f}°)"))
            if c.get("px_per_mm"):
                details.append(("scale", f"{c['px_per_mm']:.2f} px/mm, {c['scale_source']}"))
        if num(res.get("sa_bright")):
            details.append(("brightness jump", f"{res['sa_bright']:.2f}°"))
        how = "ISO 19403-7 roll-off" if "ISO" in res["sa_method"] else res["sa_method"].split(":")[0]
        self.results.show("SA" if ok else "SA_none", big, res["sa_method"], details, res["warnings"], value=big, how=how,
                          video=os.path.basename(res["path"]), frame=str(res["sa_frame"] + 1) if ok else "",
                          t=f"{res['t'][res['sa_frame']]:.2f} s" if ok else "", data=sa.batch_row(res["path"], res), add=add,
                          note=sa.method_note(res))
        rail = self.rails["SA"]
        rail.done("video", os.path.basename(res["path"]), go_next=False)       # the video the panel analysed
        if add:
            fr = res["fit"]
            rows = []
            byf = {q["frame"]: q for q in c.get("recs", [])} if c else {}
            for i in range(res["n"]):
                q = byf.get(i)
                fmt = lambda v: "" if v is None or not np.isfinite(v) else round(float(v), 2)
                rows.append((i + 1, round(float(res["t"][i]), 3), fmt(res["theta"][i]),
                             fmt(q["x_left"]) if q and q["ok"] else "", fmt(q["x_right"]) if q and q["ok"] else "",
                             fmt(q["left"]) if q and q["ok"] else "", fmt(q["right"]) if q and q["ok"] else ""))
            curves = [("tilt", list(res["theta"]), th.MODES["SA"]["tile"], ".")]
            if ok:
                curves.append(("SA", [res["sa"]], th.BURGUNDY, "s"))
            x = list(res["t"])
            self.results.show_series("SA", f"tilt of every frame · {os.path.basename(res['path'])}", "time / s", x,
                                     [curves[0]], ["frame", "t (s)", "tilt (°)", "x left px", "x right px", "θ left", "θ right"],
                                     rows, ylabel="tilt / °")
            if ok and self.results._series_fig is not None:
                ax = self.results._series_fig.axes[0]
                ax.axhline(res["sa"], color=th.BURGUNDY, lw=1, ls="--")
                ax.axvline(res["t"][res["sa_frame"]], color=th.BURGUNDY, lw=1, ls="--")
                ax.text(res["t"][res["sa_frame"]], res["sa"], f"  SA {res['sa']:.2f}°", color=th.BURGUNDY, fontsize=7, va="bottom")
                self.results._series_fig.canvas.draw_idle()
        if rail.steps["settings"].state != "done":
            rail.done("settings", "contact line" if res.get("contact") else "brightness only", go_next=False)
        rail.done("find", big)

    def create_entry_slider(self, p, lbl, var, vmin, vmax, r):
        th.label(p, lbl, 10).grid(row=r, column=0, sticky="w")
        ttk.Scale(p, from_=vmin, to=vmax, variable=var, command=self._snap_int(var, self.on_live_adjust)).grid(row=r, column=1, sticky="ew", padx=6)
        e = ctk.CTkEntry(p, textvariable=var, width=50, height=26, border_color=th.LINE, fg_color=th.WHITE, text_color=th.INK)
        e.grid(row=r, column=2, pady=2)
        e.bind("<Return>", lambda ev: self.update_view()); e.bind("<FocusOut>", lambda ev: self.update_view())

    def _snap_int(self, var, callback=None):
        def _cmd(v):
            var.set(int(round(float(v))))
            if callback:
                callback()
        return _cmd

    def _step_var(self, var, delta, vmin, vmax, integer=True, callback=None):
        try:
            cur = int(round(float(var.get())))
        except Exception:
            cur = 0
        new_val = max(vmin, min(vmax, cur + delta))
        var.set(new_val)
        if callback:
            callback()
        else:
            self.on_live_adjust()

    # --- VIDEO ENGINE ---
    def load_video(self):
        path = filedialog.askopenfilename()
        if not path: return
        if path != self.video_path and self.scale_factor:
            # a scale belongs to the picture it was measured on: one left over from another video (a pendant drop at
            # 200 px/mm) went silently into the every-frame and sliding-angle analyses of the next video
            self.scale_factor = None
            self._update_scale_label()
        self.video_path = path
        self.lbl_file.config(text=f"Loading: {os.path.basename(path)}...")
        self.root.update()
        if self.temp_file and os.path.exists(self.temp_file):
            try: os.remove(self.temp_file)
            except: pass
        try:
            temp_dir = tempfile.gettempdir(); ext = os.path.splitext(path)[1] or ".mp4"
            safe_path = os.path.join(temp_dir, f"da_temp{ext}"); shutil.copy2(path, safe_path); self.temp_file = safe_path
            if self.cap: self.cap.release()
            self.cap = cv2.VideoCapture(self.temp_file)
            if not self.cap.isOpened(): messagebox.showerror("Error", "Failed"); return
            self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)); self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
            self.sl_frame.config(to=max(0, self.total_frames-1)); self.sl_frame.set(0); self.set_frame(0)
            self.lbl_file.config(text=f"📄 {os.path.basename(path)}")
            vw, vh = self.cap.get(cv2.CAP_PROP_FRAME_WIDTH), self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
            if vw > 0 and vh > 0:
                self.video_aspect = vw / vh
                self._fit_middle()
            self._steps_video_loaded()
        except Exception as e: messagebox.showerror("Error", str(e))

    def get_previous_frames(self, idx, count):
        if not self.cap or idx <= 0 or count <= 0:
            return deque(maxlen=max(1, count))
        refs = deque(maxlen=max(1, count))
        start = max(0, idx - count)
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, start)
        for _ in range(start, idx):
            ret, frame = self.cap.read()
            if not ret:
                break
            refs.append(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        return refs

    def set_frame(self, idx):
        if not self.cap: return
        frame_idx = int(idx)
        diff_count = max(1, min(20, int(self.v_diff_frames.get())))
        self.prev_frames_raw = self.get_previous_frames(frame_idx, diff_count)
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx); ret, frame = self.cap.read()
        if ret:
            self.original_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self.see_all = False                        # moving the slider goes back to the frames
            self.update_view()
            self.update_time_display(frame_idx=frame_idx)
            if hasattr(self, "rails"):
                self._steps_frame_moved()

    def fmt_time(self, ms): s,ms=divmod(ms,1000); m,s=divmod(s,60); return f"{int(m):02}:{int(s):02}:{int(ms):03}"
    def parse_time_to_ms(self, text):
        parts = text.strip().split(":")
        if len(parts) != 3:
            raise ValueError("Time must be in mm:ss:ms format")
        minutes, seconds, milliseconds = [int(part) for part in parts]
        if minutes < 0 or not 0 <= seconds < 60 or not 0 <= milliseconds < 1000:
            raise ValueError("Time is out of range")
        return ((minutes * 60) + seconds) * 1000 + milliseconds

    def update_time_display(self, frame_idx=None, force=False):
        if frame_idx is None:
            frame_idx = int(round(self.sl_frame.get())) if self.cap else 0
        current_ms = (frame_idx / self.fps) * 1000 if self.fps else 0
        total_ms = (self.total_frames / self.fps) * 1000 if self.fps else 0
        if force or not self.is_time_entry_editing:
            self.current_time_var.set(self.fmt_time(current_ms))
        self.total_time_var.set(self.fmt_time(total_ms))
        self.update_frame_display(frame_idx=frame_idx, force=force)

    def update_frame_display(self, frame_idx=None, force=False):
        if frame_idx is None:
            frame_idx = int(round(self.sl_frame.get())) if self.cap else 0
        current_frame = frame_idx + 1 if self.total_frames > 0 else 0
        if force or not self.is_frame_entry_editing:
            self.current_frame_var.set(str(current_frame))
        self.total_frame_var.set(str(self.total_frames))

    def on_time_entry_focus_in(self, _event=None):
        self.is_time_entry_editing = True

    def on_time_entry_focus_out(self, _event=None):
        self.is_time_entry_editing = False
        self.update_time_display(force=True)

    def cancel_time_entry(self, _event=None):
        self.is_time_entry_editing = False
        self.update_time_display(force=True)
        return "break"

    def on_frame_entry_focus_in(self, _event=None):
        self.is_frame_entry_editing = True

    def on_frame_entry_focus_out(self, _event=None):
        self.is_frame_entry_editing = False
        self.update_frame_display(force=True)

    def cancel_frame_entry(self, _event=None):
        self.is_frame_entry_editing = False
        self.update_frame_display(force=True)
        return "break"

    def jump_to_time_from_entry(self, _event=None):
        if not self.cap or self.total_frames <= 0:
            return "break"
        try:
            target_ms = self.parse_time_to_ms(self.current_time_var.get())
        except Exception:
            messagebox.showwarning("Invalid Time", "Please enter time in mm:ss:ms format, for example 00:07:000")
            self.update_time_display(force=True)
            return "break"
        total_ms = (self.total_frames / self.fps) * 1000 if self.fps else 0
        target_ms = max(0, min(target_ms, total_ms))
        frame_idx = int(round((target_ms / 1000.0) * self.fps)) if self.fps else 0
        frame_idx = max(0, min(self.total_frames - 1, frame_idx))
        self.is_time_entry_editing = False
        self.sl_frame.set(frame_idx)
        self.set_frame(frame_idx)
        return "break"

    def jump_to_frame_from_entry(self, _event=None):
        if not self.cap or self.total_frames <= 0:
            return "break"
        try:
            target_frame = int(self.current_frame_var.get())
        except Exception:
            messagebox.showwarning("Invalid Frame", "Please enter a frame number such as 1, 25, or 300")
            self.update_frame_display(force=True)
            return "break"
        target_frame = max(1, min(self.total_frames, target_frame))
        frame_idx = target_frame - 1
        self.is_frame_entry_editing = False
        self.sl_frame.set(frame_idx)
        self.set_frame(frame_idx)
        return "break"

    def on_seek(self, v): self.set_frame(float(v))
    def step_frame(self, s):
        c = self.sl_frame.get()
        target = c + s
        if 0 <= target < self.total_frames:
            self.sl_frame.set(target)
            self.set_frame(target)

    def toggle_play(self): self.is_playing = not self.is_playing; self.btn_play.config(text="⏸" if self.is_playing else "▶"); self.run_play() if self.is_playing else None
    def run_play(self): 
        if self.is_playing and self.cap:
            c=self.sl_frame.get()
            if c<self.total_frames-1: 
                self.sl_frame.set(c+1); self.set_frame(c+1); self.root.after(33, self.run_play)
            else: self.is_playing=False; self.btn_play.config(text="▶")

    def toggle_binary(self):
        self.use_binary = not self.use_binary
        self.btn_binary.config(text="Solid Black (ON)" if self.use_binary else "Solid Black (Off)", bg=THEME["accent"] if self.use_binary else THEME["bg_tool"], fg="white" if self.use_binary else "black")
        self.update_view()

    def on_live_adjust(self, _=None):
        if self.original_frame is not None:
            self.update_view()

    def on_diff_frames_change(self, value=None):
        if value is not None and not hasattr(value, "widget"):
            frame_count = int(round(float(value)))
        else:
            frame_count = int(round(float(self.v_diff_frames.get())))
        self.v_diff_frames.set(max(1, min(20, frame_count)))
        if self.original_frame is not None:
            self.update_view()

    def toggle_differential(self):
        self.use_differential = not self.use_differential
        self.btn_diff.config(
            text="Differential (ON)" if self.use_differential else "Differential (Off)",
            bg=THEME["accent"] if self.use_differential else THEME["bg_tool"],
            fg="white" if self.use_differential else "black"
        )
        if self.use_differential and self.original_frame is None:
            messagebox.showwarning("Differential Mode", "No reference frame found.\nPlease load a video first.")
            self.use_differential = False
            self.btn_diff.config(text="Differential (Off)", bg=THEME["bg_tool"], fg="black")
            return
        if self.cap and self.total_frames > 0:
            if self.use_differential:
                current_frame = int(round(self.sl_frame.get()))
                min_diff_frame = min(max(0, int(self.v_diff_frames.get()) - 1), self.total_frames - 1)
                target_frame = min_diff_frame if current_frame < min_diff_frame else current_frame
            else:
                target_frame = 0
            self.sl_frame.set(target_frame)
            self.set_frame(target_frame)
        else:
            self.update_view()

    def update_view(self):
        if self.original_frame is None: return
        img = self.original_frame.copy()
        alpha = 1.0 + (self.v_contrast.get()/100.0); beta = self.v_bright.get()
        img = cv2.convertScaleAbs(img, alpha=alpha, beta=beta)
        if self.use_differential:
            frame_idx = int(self.sl_frame.get()) if self.cap else 0
            diff_count = max(1, min(20, int(self.v_diff_frames.get())))
            self.prev_frames_raw = self.get_previous_frames(frame_idx, diff_count)
            if self.prev_frames_raw:
                diff_stack = []
                for ref_frame in self.prev_frames_raw:
                    ref_adj = cv2.convertScaleAbs(ref_frame.copy(), alpha=alpha, beta=beta)
                    diff_stack.append(cv2.cvtColor(cv2.absdiff(img, ref_adj), cv2.COLOR_RGB2GRAY))
                gray_diff = np.max(np.stack(diff_stack, axis=0), axis=0)
            else:
                gray_diff = np.zeros(img.shape[:2], dtype=np.uint8)
            thr = int(self.v_diff_thresh.get())
            result = np.full(gray_diff.shape, 255, dtype=np.uint8)
            mask = gray_diff >= thr
            result[mask] = np.clip(255 - gray_diff[mask], 0, 255)
            img = cv2.cvtColor(result, cv2.COLOR_GRAY2RGB)
        if self.use_binary:
            gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
            _, thresh = cv2.threshold(gray, self.v_thresh.get(), 255, cv2.THRESH_BINARY)
            img = cv2.cvtColor(thresh, cv2.COLOR_GRAY2RGB)
        self.display_frame = img                        # what is cropped and measured: always the one frame
        if self.see_all and self.all_frames is not None and self.all_frames.shape == img.shape:
            img = self.all_frames
        canvas_w, canvas_h = self.get_vid_canvas_size()
        h,w = img.shape[:2]; r = min(canvas_w/w, canvas_h/h); nw,nh = int(w*r), int(h*r); self.img_scale_left = r
        self.vid_off = ((canvas_w - nw) // 2, (canvas_h - nh) // 2)      # the picture is centred in its panel
        tk_img = ImageTk.PhotoImage(image=Image.fromarray(cv2.resize(img,(nw,nh))))
        self.cv_vid.delete("img"); self.cv_vid.create_image(*self.vid_off, image=tk_img, anchor=tk.NW, tags="img"); self.cv_vid.image = tk_img
        self.cv_vid.tag_lower("img")
        if self.box_is_auto and self.auto_box:          # follows the size of the window
            ox, oy = self.vid_off
            self.crop_rect = [self.auto_box[0] * r + ox, self.auto_box[1] * r + oy, self.auto_box[2] * r + ox, self.auto_box[3] * r + oy]
        self.cv_vid.delete("all_frames")
        if img is self.all_frames:
            self.cv_vid.create_text(self.vid_off[0] + 10, self.vid_off[1] + nh - 10, text="All frames in one picture", anchor=tk.SW,
                                    fill=THEME["accent"], font=th.F(th.SZ["small"], "bold"), tags="all_frames")
        self.draw_crop()

    def show_all_frames(self, on, box=True):
        """All frames of the video in one picture (on the left only; the frame that is measured stays the same), with the
        box around the largest drop and its needle unless one was drawn by hand."""
        self.see_all = bool(on) and self.all_frames is not None
        if self.see_all and box and self.auto_box and (self.crop_rect is None or self.box_is_auto):
            self.box_is_auto = True
        if self.original_frame is not None:
            self.update_view()

    def toggle_all_frames(self):
        if self.all_frames is None:
            messagebox.showinfo("DropIX", "Open the video first; the picture is ready a few seconds later")
            return
        if not self.see_all:                            # asked for: also a new box, in place of the old one
            self.crop_rect = None
        self.show_all_frames(not self.see_all)

    def get_vid_canvas_size(self):
        canvas_w = max(1, self.cv_vid.winfo_width())
        canvas_h = max(1, self.cv_vid.winfo_height())
        if canvas_w <= 1 or canvas_h <= 1:
            return CANVAS_W, CANVAS_H
        return canvas_w, canvas_h

    def on_vid_canvas_configure(self, event):
        # the video fills its panel (the picture keeps its shape inside it; the crop box is in canvas pixels)
        if self.original_frame is not None:
            self.update_view()

    # --- Crop ---
    def on_vid_click(self,e):
        x,y=e.x,e.y
        self.box_is_auto = False
        if not self.crop_rect: self.crop_rect=[x,y,x,y]; self.drag_mode='new'; self.start_xy=(x,y)
        else:
            x1,y1,x2,y2=self.crop_rect; th=15
            if abs(x-x1)<th and abs(y-y1)<th: self.drag_mode='nw'
            elif abs(x-x2)<th and abs(y-y2)<th: self.drag_mode='se'
            elif x1<x<x2 and y1<y<y2: self.drag_mode='move'; self.start_xy=(x,y)
            else: self.crop_rect=[x,y,x,y]; self.drag_mode='new'; self.start_xy=(x,y)
    def on_vid_drag(self,e):
        canvas_w, canvas_h = self.get_vid_canvas_size()
        mx,my = max(0,min(canvas_w,e.x)), max(0,min(canvas_h,e.y))
        if self.drag_mode=='new': self.crop_rect=[min(self.start_xy[0],mx),min(self.start_xy[1],my),max(self.start_xy[0],mx),max(self.start_xy[1],my)]
        elif self.drag_mode=='nw': self.crop_rect=[mx,my,self.crop_rect[2],self.crop_rect[3]]
        elif self.drag_mode=='se': self.crop_rect=[self.crop_rect[0],self.crop_rect[1],mx,my]
        elif self.drag_mode=='move': dx=mx-self.start_xy[0]; dy=my-self.start_xy[1]; x1,y1,x2,y2=self.crop_rect; self.crop_rect=[x1+dx,y1+dy,x2+dx,y2+dy]; self.start_xy=(mx,my)
        self.draw_crop()
    def on_vid_release(self,e): self.drag_mode=None
    def draw_crop(self):
        self.cv_vid.delete("crop")
        if self.crop_rect: self.cv_vid.create_rectangle(self.crop_rect, outline=THEME["accent"], width=2, tags="crop")

    def do_crop(self):
        if self.display_frame is None or not self.crop_rect: return
        ox, oy = getattr(self, "vid_off", (0, 0))
        cx1, cy1, cx2, cy2 = self.crop_rect
        x1, y1, x2, y2 = [int(v / self.img_scale_left) for v in (cx1 - ox, cy1 - oy, cx2 - ox, cy2 - oy)]
        h,w = self.display_frame.shape[:2]; x1=max(0,x1); y1=max(0,y1); x2=min(w,x2); y2=min(h,y2)
        if x2-x1<5: return
        self.cropped_img = self.display_frame[y1:y2, x1:x2].copy()
        self.last_crop_box = (x1, y1, x2, y2)
        self.rotated_img = self.cropped_img.copy()
        self.clear_all()
        if self.see_all:                                # back to the frame that was cropped
            self.show_all_frames(False)
        if hasattr(self, "rails"):
            wrong = cpd.needle_in_crop(self._gray_work_image()) if self.method == "ST" else ""
            if wrong:
                self.rails["ST"].reset("crop", f"⚠ {wrong}: crop again, with the needle in the box")
                self.rails["ST"].point_next()
            else:
                self.rails["ST"].done("crop", f"{x2 - x1} × {y2 - y1} px", go_next=self.method == "ST")

    def clear_all(self):
        self.mode = "NONE"
        self.roi_drag = False
        self.drag_pt = None
        self.calib_points=[]; self.baseline_points=[]; self.ca_roi=None; self.auto_scale_rect=None; self.rotate_roi=None
        self.baseline_params = None; self.drop_contour = None; self.fit_params = None
        self.drawn_fit_points = None; self.edge_pts_global = None
        self.ca_result = None; self.edge_edited = False
        self.scale_factor=None
        self.total_rotation = 0.0
        self.last_mode_calc = None
        self.export_data_st={}; self.export_data_ca={}
        self.pen_mode = False
        self.erase_mode = False
        if self.btn_pen: self.btn_pen.config(bg="#00C853", fg="white")
        self.btn_erase.config(bg=THEME["bg_tool"], fg="black")
        self.cv_res.config(cursor="")
        self.lbl_rot.config(text="Rot: 0.0°")
        if self.btn_set_2point: self.btn_set_2point.configure(style='Accent.TButton')
        if self.btn_set_box: self.btn_set_box.configure(style='Accent.TButton')
        if self.btn_set_baseline: self.btn_set_baseline.configure(style='Accent.TButton')
        if self.btn_select_roi: self.btn_select_roi.configure(style='Accent.TButton')
        if self.btn_select_drop_rot: self.btn_select_drop_rot.configure(style='Accent.TButton')
        if self.cropped_img is not None: self.rotated_img = self.cropped_img.copy()
        self.cv_res.delete("all")
        self.show_res()

    def show_res(self):
        self._update_scale_label()
        if self.rotated_img is None: return
        cw,ch = self.cv_res.winfo_width(), self.cv_res.winfo_height()
        if cw<10: cw,ch=500,500
        h,w = self.rotated_img.shape[:2]
        r = min(cw/w, ch/h)
        self.img_scale_right = r
        nw,nh = int(w*r), int(h*r)
        self.tk_res = ImageTk.PhotoImage(image=Image.fromarray(cv2.resize(self.rotated_img,(nw,nh))))
        self.cv_res.delete("img"); self.cv_res.create_image(cw//2, ch//2, image=self.tk_res, tags="img")
        self.cv_res.image = self.tk_res
        self.offset_x=(cw-nw)//2; self.offset_y=(ch-nh)//2
        self.cv_res.delete("ui_ov_scale")       # the scale is shown under the picture on the left

    # --- Interactive ---
    def start_calib_manual(self): 
        self.mode="CALIB_MANUAL"; self.calib_points=[]
        self.cv_res.delete("ui"); self.clear_ov()
        self.btn_set_2point.configure(style='Waiting.TButton')
        self.root.update()
    
    def start_calib_box(self): 
        self.mode="CALIB_BOX"; self.auto_scale_rect=None
        self.cv_res.delete("ui"); self.clear_ov()
        self.btn_set_box.configure(style='Waiting.TButton')
        self.root.update()
    
    def start_baseline(self): 
        self.mode="BASE"; self.baseline_points=[]
        self.cv_res.delete("ui_base"); self.cv_res.delete("base_line")
        # เปลี่ยนสีปุ่มเป็นสีเหลืองสว่าง
        self.btn_set_baseline.configure(style='Waiting.TButton')
        self.root.update()
        
    def start_roi_ca(self): 
        self.mode="ROI"; self.ca_roi=None
        self.cv_res.delete("ui_roi"); self.cv_res.delete("fit_curve"); self.cv_res.delete("tangent"); self.cv_res.delete("ov_ca")
        self.btn_select_roi.configure(style='Waiting.TButton')
        self.root.update()

    def start_draw_edge(self):
        self.calc_drop_fit()
        
    def start_rotate_roi(self): 
        self.mode="ROTATE_ROI"; self.rotate_roi=None
        self.cv_res.delete("ui_rot")
        self.btn_select_drop_rot.configure(style='Waiting.TButton')
        self.root.update()
    def clear_ov(self): self.cv_res.delete("ui_scale_box"); self.cv_res.delete("ui_scale_final"); self.cv_res.delete("ui_line")

    def on_res_click(self,e):
        if self.rotated_img is None: return
        if self.pen_mode:
            self._do_add_point_at(e.x, e.y)
            return
        if self.erase_mode:
            self._do_erase_at(e.x, e.y)
            return
        if self.mode in ["ROI", "CALIB_BOX", "ROTATE_ROI"]: self.roi_start=(e.x,e.y); self.roi_drag=True; return
        pts = self.calib_points if self.mode=="CALIB_MANUAL" else self.baseline_points
        for p in pts:
            if p.contains(e.x,e.y): self.drag_pt=p; return
        if self.mode in ["CALIB_MANUAL","BASE"] and len(pts)<2:
            lbl = f"B{len(pts)+1}" if self.mode=="BASE" else ""
            # ปรับตำแหน่ง label ตาม B1 หรือ B2
            if lbl == "B1":
                pts.append(DraggablePoint(self.cv_res,e.x,e.y,lambda:self.upd_ui(pts),label=lbl,tag="ui", label_offset_x=-25, label_offset_y=-30))
            elif lbl == "B2":
                pts.append(DraggablePoint(self.cv_res,e.x,e.y,lambda:self.upd_ui(pts),label=lbl,tag="ui", label_offset_x=25, label_offset_y=-30))
            else:
                pts.append(DraggablePoint(self.cv_res,e.x,e.y,lambda:self.upd_ui(pts),label=lbl,tag="ui"))
            self.upd_ui(pts)
            # เปลี่ยนสีปุ่มกลับเมื่อจุด B1 และ B2 ถูกสร้างแล้ว
            if self.mode=="BASE" and len(self.baseline_points)==2:
                self.btn_set_baseline.configure(style='Accent.TButton')

    def on_res_drag(self,e):
        if self.pen_mode:
            self._do_add_point_at(e.x, e.y)
            return
        if self.erase_mode:
            self._do_erase_at(e.x, e.y)
            return
        if self.mode in ["ROI", "CALIB_BOX", "ROTATE_ROI"] and self.roi_drag:
            c=[min(self.roi_start[0],e.x), min(self.roi_start[1],e.y), max(self.roi_start[0],e.x), max(self.roi_start[1],e.y)]
            tag_map = {"ROI":"ui_roi", "CALIB_BOX":"ui_scale_box", "ROTATE_ROI":"ui_rot"}
            col_map = {"ROI":THEME["roi_box"], "CALIB_BOX":"red", "ROTATE_ROI":"blue"}
            tag=tag_map[self.mode]; col=col_map[self.mode]
            self.cv_res.delete(tag)
            self.cv_res.create_rectangle(c, outline=col, width=2, tags=tag)
            if self.mode=="ROI": self.ca_roi=c
            elif self.mode=="CALIB_BOX": self.auto_scale_rect=c
            else: self.rotate_roi=c
            return
        if hasattr(self,'drag_pt') and self.drag_pt: self.drag_pt.move(e.x,e.y)

    def on_res_release(self,e):
        # For CALIB_BOX: keep the drawn box and waiting button state
        if self.mode=="ROTATE_ROI" and self.roi_drag:
            # Select Drop waiting-state -> revert style
            self.btn_select_drop_rot.configure(style='Accent.TButton')
        elif self.mode=="ROI" and self.roi_drag:
            self.btn_select_roi.configure(style='Accent.TButton')
        self.drag_pt=None; self.roi_drag=False

    def upd_ui(self, pts):
        if self.mode == "BASE": return # Don't auto draw line for base, wait for apply
        self.cv_res.delete("ui_line")
        if len(pts)==2:
            self.cv_res.create_line(pts[0].x,pts[0].y,pts[1].x,pts[1].y, fill="red", dash=(4,2), tags="ui_line")

    def calculate_final_scale(self):
        try: self.real_mm = float(self.ent_real.get())
        except: return
        # If user drew a calibration box (Select Needle), compute scale now
        if self.auto_scale_rect is not None:
            self.calc_auto_scale()
            return
        if self.mode=="CALIB_MANUAL" and len(self.calib_points)==2:
             p1,p2 = self.calib_points
             dist = math.hypot(p1.x-p2.x, p1.y-p2.y) / self.img_scale_right
             self.scale_factor = dist/self.real_mm; self._scale_od = None
             self.cv_res.delete("ui"); self.calib_points=[]
             self.cv_res.delete("ui_scale_final")
             self.cv_res.create_line(p1.x, p1.y, p2.x, p2.y, fill="red", width=2, tags="ui_scale_final")
             self.draw_ref(p1.x, p1.y, p2.x, p2.y)
             self.mode="NONE"
             self.btn_set_2point.configure(style='Accent.TButton')
             self.show_res()

    def calc_auto_scale(self):
        if not self.auto_scale_rect or self.rotated_img is None: return
        sc,ox,oy = self.img_scale_right, self.offset_x, self.offset_y
        x1,y1,x2,y2 = self.auto_scale_rect
        rx1=int((x1-ox)/sc); ry1=int((y1-oy)/sc); rx2=int((x2-ox)/sc); ry2=int((y2-oy)/sc)
        h,w = self.rotated_img.shape[:2]
        rx1=max(0,rx1); ry1=max(0,ry1); rx2=min(w,rx2); ry2=min(h,ry2)
        if rx2-rx1<2: return
        roi = self.rotated_img[ry1:ry2, rx1:rx2]
        gray = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)
        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)
        cnts, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts: messagebox.showerror("Err","No object found"); return
        c = max(cnts, key=cv2.contourArea)
        bx, by, bw, bh = cv2.boundingRect(c)
        try: self.real_mm = float(self.ent_real.get())
        except: return
        self.scale_factor = bw / self.real_mm; self._scale_od = None
        
        cy = by + bh//2
        lx = (bx+rx1)*sc + ox; ly = (cy+ry1)*sc + oy
        rx = (bx+bw+rx1)*sc + ox; ry = (cy+ry1)*sc + oy
        self.cv_res.delete("ui_scale_box"); self.cv_res.delete("ui_scale_final")
        self.cv_res.create_line(lx,ly,rx,ry, fill="red", width=2, tags="ui_scale_final")
        self.draw_ref(lx,ly,rx,ry)
        self.mode="NONE"
        self.btn_set_box.configure(style='Accent.TButton')
        self.show_res()

    def draw_ref(self, x1, y1, x2, y2):
        left_x = min(x1, x2)
        # Reference text removed per user request (was: "Ref: xx mm")
        return

    # --- Rotation ---
    def perform_auto_rotate(self):
        if not self.rotate_roi or self.rotated_img is None: return
        sc,ox,oy = self.img_scale_right, self.offset_x, self.offset_y
        x1,y1,x2,y2 = self.rotate_roi
        rx1=int((x1-ox)/sc); ry1=int((y1-oy)/sc); rx2=int((x2-ox)/sc); ry2=int((y2-oy)/sc)
        h,w = self.rotated_img.shape[:2]
        rx1=max(0,rx1); ry1=max(0,ry1); rx2=min(w,rx2); ry2=min(h,ry2)
        if rx2-rx1<5: return
        roi = self.rotated_img[ry1:ry2, rx1:rx2]
        gray = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)
        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)
        cnts, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts: return
        c = max(cnts, key=cv2.contourArea)
        if len(c) >= 5:
            (xc,yc), (MA,ma), angle = cv2.fitEllipse(c)
            rot_deg = 0
            if angle > 90: rot_deg = 180 - angle
            else: rot_deg = -angle
            self.total_rotation += rot_deg
            M = cv2.getRotationMatrix2D((w/2, h/2), rot_deg, 1)
            self.rotated_img = cv2.warpAffine(self.rotated_img, M, (w,h), borderMode=cv2.BORDER_REPLICATE)
            self.cv_res.delete("ui_rot")
            self.show_res()
            self.lbl_rot.config(text=f"Rotation angle: {self.total_rotation:.1f}°")
            self.mode="NONE"
            self.btn_select_drop_rot.configure(style='Accent.TButton')

    def reset_rotate(self):
        if self.cropped_img is not None:
            self.rotated_img = self.cropped_img.copy()
            self.total_rotation = 0.0
            self.lbl_rot.config(text="Rotation angle: 0.0°")
            self.btn_select_drop_rot.configure(style='Accent.TButton')
            self.clear_all()

    # --- ST ---
    def calc_st(self):
        if not self.scale_factor: messagebox.showerror("Err","Set Scale!"); return
        self.cv_res.delete("ov_st")
        self.cv_res.delete("ui_ov_scale") # Clear old scale text
        self.last_mode_calc = "ST"
        if self._calc_st_subpixel():
            return

        gray = cv2.cvtColor(self.rotated_img, cv2.COLOR_RGB2GRAY)
        blur = cv2.GaussianBlur(gray,(5,5),0)
        _, thresh = cv2.threshold(blur,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)
        cnts, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts: return
        c = max(cnts, key=cv2.contourArea)
        
        pts=c[:,0,:]; apex=pts[np.argmax(pts[:,1])]
        mask=np.zeros_like(gray); cv2.drawContours(mask,[c],-1,255,-1)
        y,x,h,w = cv2.boundingRect(c)
        
        max_w=0; de_y=apex[1]; de_x1=apex[0]; de_x2=apex[0]
        for r in range(y, apex[1] + 1):
            row=mask[r,:]
            idx=np.where(row>0)[0]
            if len(idx)>0:
                wid=idx[-1]-idx[0]
                if wid>max_w: max_w=wid; de_y=r; de_x1=idx[0]; de_x2=idx[-1]
        de_px=max_w
        
        ds_y=int(apex[1]-de_px); ds_px=0; ds_x1=0; ds_x2=0
        if 0<=ds_y<gray.shape[0]:
            row=mask[ds_y,:]
            idx=np.where(row>0)[0]
            if len(idx)>0: ds_px=idx[-1]-idx[0]; ds_x1=idx[0]; ds_x2=idx[-1]
        if ds_px==0: return
        
        try: val_a=float(self.ent_a.get()); val_b=float(self.ent_b.get())
        except: val_a=0.345; val_b=-2.5
        S=ds_px/de_px; inv_H=val_a*(S**val_b)
        de_m = (de_px/self.scale_factor)/1000.0
        drho = self.get_drho()
        gamma = (drho * GRAVITY * de_m**2) * inv_H * 1000
        self.pd_result = None
        
        self.export_data_st = {"Scale":f"{self.scale_factor:.2f}", "Ds":f"{(ds_px/self.scale_factor):.3f}", "De":f"{(de_px/self.scale_factor):.3f}", "ST":f"{gamma:.2f}",
                               "S": f"{S:.4f}", "a": f"{val_a}", "b": f"{val_b}", "route": "A"}
        
        sc,ox,oy = self.img_scale_right, self.offset_x, self.offset_y
        def to_c(x,y): return x*sc+ox, y*sc+oy
        w_can = self.cv_res.winfo_width()
        
        # Draw De (width=3)
        tx1,ty1=to_c(de_x1,de_y); tx2,ty2=to_c(de_x2,de_y)
        self.cv_res.create_line(tx1,ty1,tx2,ty2, fill=THEME["line_de"], width=3, tags="ov_st")
        
        # Vertical De (width=3)
        # Start at the bottom-most point of the drop and center on the De horizontal line.
        # Vertical length equals De (scaled).
        center_x_img = (de_x1 + de_x2) / 2.0
        base_x_canvas, base_y_canvas = to_c(center_x_img, apex[1])
        # length in canvas coordinates = de_px * scale
        length_canvas = de_px * sc
        top_y_canvas = base_y_canvas - length_canvas
        self.cv_res.create_line(base_x_canvas, base_y_canvas, base_x_canvas, top_y_canvas, fill=THEME["line_de"], dash=(4,4), width=3, tags="ov_st")
        
        # Draw Ds (width=3)
        sx1,sy1=to_c(ds_x1,ds_y); sx2,sy2=to_c(ds_x2,ds_y)
        self.cv_res.create_line(sx1,sy1,sx2,sy2, fill=THEME["line_ds"], width=3, tags="ov_st")
        
        self._report("ST", f"{gamma:.2f} mN/m", "two-diameter (DE, DS), outline from the threshold",
                     [("De", f"{de_px / self.scale_factor:.3f} mm"), ("Ds", f"{ds_px / self.scale_factor:.3f} mm"),
                      ("S = Ds/De", f"{S:.4f}"), ("1/H", f"{val_a}·S^{val_b}"), ("Δρ", f"{drho:g} kg/m³"),
                      ("scale", f"{self.scale_factor:.2f} px/mm")],
                     value=f"{gamma:.2f} mN/m", how="two-diameter", data=self.export_data_st,
                     note=cpd.METHOD_INFO["Two-diameter"])

    # --- CA ---
    def apply_baseline(self):
        if len(self.baseline_points)!=2: messagebox.showerror("Err","Set 2 points first"); return
        p1,p2 = self.baseline_points
        if p2.x != p1.x:
            m = (p2.y - p1.y) / (p2.x - p1.x)
            c_val = p1.y - m * p1.x
            w = self.cv_res.winfo_width()
            self.cv_res.delete("base_line")
            self.cv_res.create_line(0, c_val, w, m*w+c_val, fill=THEME["line_base"], width=3, tags="base_line")
            self.cv_res.tag_raise("base_line")
            
            sc, ox, oy = self.img_scale_right, self.offset_x, self.offset_y
            ix1, iy1 = (p1.x - ox) / sc, (p1.y - oy) / sc
            ix2, iy2 = (p2.x - ox) / sc, (p2.y - oy) / sc
            m_img = (iy2 - iy1) / (ix2 - ix1)
            c_img = iy1 - m_img * ix1
            self.baseline_params = (m_img, c_img)
        else: self.baseline_params = (1e9, (p1.x - self.offset_x)/self.img_scale_right)
        self.ca_result = None

    def _extract_drop_contour_from_roi_thresh(self, thresh):
        if thresh is None or thresh.size == 0:
            return None, None, None

        work = thresh.copy()

        # 1) Row sums of foreground (drop = 255)
        row_sums = np.sum(work == 255, axis=1)

        # 2) Surface spike detection (robust)
        surface_y = work.shape[0] - 1
        rs = row_sums.astype(np.float32)
        rs_smooth = cv2.GaussianBlur(rs.reshape(-1, 1), (1, 11), 0).ravel()
        diff = np.diff(rs_smooth, prepend=rs_smooth[0])
        strong_jump = np.percentile(diff, 90) if len(diff) > 10 else 0
        h = work.shape[0]
        candidates = np.where((rs_smooth > 50) & (diff > strong_jump) & (np.arange(len(rs_smooth)) > int(0.25 * h)))[0]
        if len(candidates) > 0:
            surface_y = int(candidates[0])
        else:
            surface_y = int(np.argmax(diff)) if len(diff) > 0 else work.shape[0] - 1

        # 3) Remove region below surface
        if 0 <= surface_y < work.shape[0]:
            work[surface_y:, :] = 0

        # Connect nearby pixels to improve contour continuity
        kernel = np.ones((3, 3), np.uint8)
        work = cv2.morphologyEx(work, cv2.MORPH_CLOSE, kernel, iterations=1)

        # 4) Use connected component that contains lowest foreground point
        ys, xs = np.where(work == 255)
        if len(ys) > 0:
            lowest_idx = int(np.argmax(ys))
            seed_x = int(xs[lowest_idx])
            seed_y = int(ys[lowest_idx])

            num_labels, labels, stats, _ = cv2.connectedComponentsWithStats((work > 0).astype(np.uint8), connectivity=8)
            if num_labels > 1:
                target_label = labels[seed_y, seed_x]
                if target_label > 0:
                    component = np.zeros_like(work)
                    component[labels == target_label] = 255
                    component_filled = self._fill_holes(component)
                    cnts, _ = cv2.findContours(component_filled, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    if cnts:
                        return max(cnts, key=cv2.contourArea), component_filled, surface_y

        # 5) Fallback: largest external contour
        cnts, _ = cv2.findContours(work, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if cnts:
            best = max(cnts, key=cv2.contourArea)
            component = np.zeros_like(work)
            cv2.drawContours(component, [best], -1, 255, -1)
            component_filled = self._fill_holes(component)
            cnts2, _ = cv2.findContours(component_filled, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if cnts2:
                return max(cnts2, key=cv2.contourArea), component_filled, surface_y
            return best, component_filled, surface_y
        return None, None, surface_y

    def _fill_holes(self, mask):
        if mask is None or mask.size == 0:
            return mask
        h, w = mask.shape[:2]
        flood = mask.copy()
        ff_mask = np.zeros((h + 2, w + 2), np.uint8)
        cv2.floodFill(flood, ff_mask, (0, 0), 255)
        holes = cv2.bitwise_not(flood)
        return cv2.bitwise_or(mask, holes)

    def _mask_below_baseline_in_roi(self, mask, rx1, ry1, baseline_params, margin_px=2.0):
        if mask is None or mask.size == 0 or baseline_params is None:
            return mask
        m, c0 = baseline_params
        work = mask.copy()
        h, w = work.shape[:2]
        yy, xx = np.indices((h, w), dtype=np.float32)
        x_global = xx + float(rx1)
        y_global = yy + float(ry1)
        if abs(m) > 1e8:
            return work
        baseline_y = m * x_global + c0 + float(margin_px)
        work[y_global > baseline_y] = 0
        return work

    def _build_diff_outer_edge_mask(self, gray, rx1, ry1):
        if gray is None or gray.size == 0:
            return np.zeros((0, 0), dtype=np.uint8)
        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        _, dark_mask = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        dark_mask = self._mask_below_baseline_in_roi(dark_mask, rx1, ry1, self.baseline_params, margin_px=3.0)

        # Remove isolated substrate speckles while preserving the thin outer rim.
        dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8), iterations=1)
        dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
        return dark_mask

    def _ordered_upper_edge_from_contour(self, points):
        if points is None or len(points) == 0:
            return np.empty((0, 2), dtype=np.float32)
        pts = np.asarray(points, dtype=np.float32)
        row_map = {}
        for p in pts:
            x = int(round(float(p[0])))
            y = float(p[1])
            if x not in row_map or y < row_map[x]:
                row_map[x] = y
        if not row_map:
            return np.empty((0, 2), dtype=np.float32)
        xs = sorted(row_map.keys())
        ys = np.array([row_map[x] for x in xs], dtype=np.float32)
        if len(ys) >= 7:
            ys = cv2.GaussianBlur(ys.reshape(-1, 1), (1, 7), 0).ravel()
        out = np.array([[float(x), float(y)] for x, y in zip(xs, ys)], dtype=np.float32)
        return out

    def _filter_points_above_baseline(self, points, baseline_params, tol_px=2.0):
        if points is None or len(points) == 0 or baseline_params is None:
            return points
        m, c0 = baseline_params
        if abs(m) > 1e8:
            return points
        vals = m * points[:, 0] - points[:, 1] + c0
        keep = vals >= -tol_px
        filtered = points[keep]
        if len(filtered) >= 5:
            return filtered
        return points

    def _trim_points_near_baseline(self, points, baseline_params, trim_ratio=0.10, min_keep=12):
        if points is None or len(points) == 0 or baseline_params is None:
            return points
        m, c0 = baseline_params
        if abs(m) > 1e8:
            return points
        pts = np.asarray(points, dtype=np.float32)
        # Vertical height above baseline: y_baseline(x) - y = (m*x + c0) - y
        # Positive value means the point is above (inside) the baseline (image y increases downward)
        vert_heights = (m * pts[:, 0] + c0) - pts[:, 1]
        positive = vert_heights[vert_heights > 0]
        if len(positive) == 0:
            return points
        drop_height = float(np.max(positive))
        cutoff = drop_height * float(trim_ratio)
        # Keep points where vertical height above baseline >= cutoff
        # Equivalent to shifting the slanted baseline upward by (trim_ratio * drop_height)
        # keeping same slope: y_new(x) = m*x + c0 - cutoff
        keep = vert_heights >= cutoff
        trimmed = pts[keep]
        if len(trimmed) >= int(min_keep):
            return trimmed
        return points

    def _top_edge_points_from_mask(self, mask):
        if mask is None or mask.size == 0:
            return np.empty((0, 2), dtype=np.float32)
        xs = np.where(np.any(mask == 255, axis=0))[0]
        pts = []
        for x in xs:
            ys = np.where(mask[:, x] == 255)[0]
            if len(ys) > 0:
                pts.append([float(x), float(ys[0])])
        if not pts:
            return np.empty((0, 2), dtype=np.float32)
        pts = np.array(pts, dtype=np.float32)
        order = np.argsort(pts[:, 0])
        return pts[order]

    def _clean_upper_edge_points(self, points, smooth_ksize=9, max_dev=4.0, keep_edge_ratio=0.15):
        if points is None or len(points) == 0:
            return np.empty((0, 2), dtype=np.float32)
        pts = np.asarray(points, dtype=np.float32)
        order = np.argsort(pts[:, 0])
        pts = pts[order]

        ys = pts[:, 1].copy()
        k = int(smooth_ksize)
        if k < 3:
            k = 3
        if k % 2 == 0:
            k += 1

        if len(ys) >= k:
            ys_smooth = cv2.GaussianBlur(ys.reshape(-1, 1), (1, k), 0).ravel()
            keep = np.abs(ys - ys_smooth) <= float(max_dev)

            # Preserve side-edge regions (near B1/B2) to avoid over-filtering steep slopes.
            n = len(ys)
            edge_n = max(3, int(n * float(keep_edge_ratio)))
            keep[:edge_n] = True
            keep[n-edge_n:] = True

            pts = pts[keep]

        if len(pts) == 0:
            return np.empty((0, 2), dtype=np.float32)

        # Deduplicate by integer x and keep only top-most y
        x_map = {}
        for p in pts:
            x = int(round(float(p[0])))
            y = float(p[1])
            if x not in x_map or y < x_map[x]:
                x_map[x] = y

        xs = sorted(x_map.keys())
        return np.array([[float(x), float(x_map[x])] for x in xs], dtype=np.float32)

    def _bridge_edge_gaps(self, points, max_gap=12):
        if points is None or len(points) < 2:
            return np.asarray(points, dtype=np.float32) if points is not None else np.empty((0, 2), dtype=np.float32)
        pts = np.asarray(points, dtype=np.float32)
        order = np.argsort(pts[:, 0])
        pts = pts[order]
        out = [pts[0]]
        for idx in range(1, len(pts)):
            prev = pts[idx - 1]
            cur = pts[idx]
            gap = int(round(cur[0] - prev[0]))
            if 1 < gap <= int(max_gap):
                for step in range(1, gap):
                    t = step / float(gap)
                    out.append(np.array([
                        prev[0] + step,
                        prev[1] + t * (cur[1] - prev[1])
                    ], dtype=np.float32))
            out.append(cur)
        return np.array(out, dtype=np.float32)

    def _contour_from_upper_edge_and_baseline(self, upper_pts_global, anchor_pts):
        if upper_pts_global is None or len(upper_pts_global) < 2:
            return None
        upper = np.asarray(upper_pts_global, dtype=np.float32)
        poly = upper.tolist()
        if anchor_pts is not None and len(anchor_pts) == 2:
            anchors = np.asarray(anchor_pts, dtype=np.float32)
            anchors = anchors[np.argsort(anchors[:, 0])]
            poly.append([float(anchors[-1][0]), float(anchors[-1][1])])
            poly.append([float(anchors[0][0]), float(anchors[0][1])])
        else:
            base_y = float(np.max(upper[:, 1]))
            poly.append([float(upper[-1][0]), base_y])
            poly.append([float(upper[0][0]), base_y])
        return np.array(poly, dtype=np.int32).reshape(-1, 1, 2)

    def draw_edge_scatter(self, points, sc, ox, oy):
        self.cv_res.delete("edge_curve")
        if points is None or len(points) == 0:
            return
        step = max(1, len(points) // 1200)
        for p in points[::step]:
            cx = p[0] * sc + ox
            cy = p[1] * sc + oy
            self.cv_res.create_oval(cx-2.2, cy-2.2, cx+2.2, cy+2.2, fill="#00C853", outline="", tags="edge_curve")

    def _robust_polyfit_irls(self, x, y, degree, base_x=None, base_y=None, anchor_weight=10.0, iters=6):
        x = np.asarray(x, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64)
        if len(x) < degree + 1:
            raise ValueError("Not enough points for polynomial fit")

        x_all = x.copy(); y_all = y.copy(); w_all = np.ones_like(x, dtype=np.float64)
        if base_x is not None and base_y is not None and len(base_x) > 0:
            bx = np.asarray(base_x, dtype=np.float64)
            by = np.asarray(base_y, dtype=np.float64)
            x_all = np.concatenate([x_all, bx])
            y_all = np.concatenate([y_all, by])
            w_all = np.concatenate([w_all, np.full(len(bx), float(anchor_weight), dtype=np.float64)])

        coeffs = np.polyfit(x_all, y_all, degree, w=w_all)
        for _ in range(max(1, int(iters))):
            y_hat = np.polyval(coeffs, x)
            resid = y - y_hat
            mad = np.median(np.abs(resid - np.median(resid)))
            scale = max(1e-6, 1.4826 * mad)
            u = resid / (4.685 * scale)
            robust_w = np.where(np.abs(u) < 1.0, (1.0 - u*u)**2, 0.06)
            robust_w = np.clip(robust_w, 0.06, 1.0)

            x_all = x.copy(); y_all = y.copy(); w_all = robust_w.astype(np.float64)
            if base_x is not None and base_y is not None and len(base_x) > 0:
                bx = np.asarray(base_x, dtype=np.float64)
                by = np.asarray(base_y, dtype=np.float64)
                x_all = np.concatenate([x_all, bx])
                y_all = np.concatenate([y_all, by])
                w_all = np.concatenate([w_all, np.full(len(bx), float(anchor_weight), dtype=np.float64)])
            coeffs = np.polyfit(x_all, y_all, degree, w=w_all)
        return coeffs

    def _poly_real_roots_for_baseline(self, coeffs, y_base, imag_tol=1e-6):
        c = np.array(coeffs, dtype=np.float64).copy()
        c[-1] -= float(y_base)
        roots = np.roots(c)
        return sorted([float(r.real) for r in roots if abs(r.imag) <= imag_tol])

    def _get_baseline_anchor_points_image(self):
        if len(self.baseline_points) != 2:
            return np.empty((0, 2), dtype=np.float32)
        sc, ox, oy = self.img_scale_right, self.offset_x, self.offset_y
        if sc <= 0:
            return np.empty((0, 2), dtype=np.float32)
        anchors = []
        for p in self.baseline_points:
            ix = (p.x - ox) / sc
            iy = (p.y - oy) / sc
            anchors.append([float(ix), float(iy)])
        return np.array(anchors, dtype=np.float32)

    # --- CA with the dropix_ca engine (automatic edge, all fits) ---
    def _work_gray_ca(self):
        return cv2.cvtColor(self.rotated_img, cv2.COLOR_RGB2GRAY)

    def _ca_baseline(self):
        """(y at the middle of the picture, slope) from B1, B2 after Apply Baseline, or None."""
        if self.baseline_params is None or self.rotated_img is None:
            return None
        m, c = self.baseline_params
        if abs(m) > 1e8:
            return None
        w = self.rotated_img.shape[1]
        return (m * w / 2.0 + c, m)

    def _ca_roi(self, baseline):
        """The drop box (Select Drop) in picture coordinates, made to reach below the baseline."""
        if not self.ca_roi or self.rotated_img is None:
            return None
        sc, ox, oy = self.img_scale_right, self.offset_x, self.offset_y
        x1, y1, x2, y2 = self.ca_roi
        h, w = self.rotated_img.shape[:2]
        rx1, ry1 = max(0, int((x1 - ox) / sc)), max(0, int((y1 - oy) / sc))
        rx2, ry2 = min(w, int((x2 - ox) / sc)), min(h, int((y2 - oy) / sc))
        if rx2 - rx1 < 10 or ry2 - ry1 < 5:
            return None
        if baseline is not None:
            m, c = cca.baseline_line(baseline, w)
            ry2 = min(h, max(ry2, int(max(m * rx1 + c, m * rx2 + c)) + 12))
        return (rx1, ry1, rx2, ry2)

    def _ca_run(self):
        """Edge, fit and angle of the current picture with the chosen fit; returns the result dict (dropix_ca)."""
        gray = self._work_gray_ca()
        base = self._ca_baseline()
        if base is None:
            base = cca.find_surface(gray)
        roi = self._ca_roi(base)
        hint = (roi[0] + roi[2]) / 2.0 if roi else None
        return cca.measure(gray, base, self.fit_method.get(), x_hint=hint, roi=roi)

    def _ca_set_baseline(self, r):
        """Show the baseline the engine used, with B1, B2 on the contact points (drag them and Apply to change)."""
        if not r.get("baseline"):
            return
        self.baseline_params = tuple(r["baseline"])
        m, c = self.baseline_params
        self.cv_res.delete("ui_base"); self.cv_res.delete("base_line"); self.cv_res.delete("ui")
        self.baseline_points = []
        w = self.rotated_img.shape[1]
        p1 = r.get("contact_left") or (0.1 * w, m * 0.1 * w + c)
        p2 = r.get("contact_right") or (0.9 * w, m * 0.9 * w + c)
        for (x, y), lbl, dx in ((p1, "B1", -25), (p2, "B2", 25)):
            cx, cy = self._to_canvas(x, y)
            self.baseline_points.append(DraggablePoint(self.cv_res, cx, cy, None, label=lbl, tag="ui",
                                                       label_offset_x=dx, label_offset_y=-30))
        x0, y0 = self._to_canvas(0, c); x1, y1 = self._to_canvas(w, m * w + c)
        self.cv_res.create_line(x0, y0, x1, y1, fill=THEME["line_base"], width=3, tags="base_line")
        self.cv_res.tag_raise("base_line")

    def calc_drop_fit(self):
        """Cal Drop Edge: sub-pixel edge points of the drop (baseline from B1, B2 or found automatically)."""
        if self.rotated_img is None: messagebox.showerror("Err", "Load a video and crop first"); return
        self.cv_res.delete("fit_curve"); self.cv_res.delete("edge_curve"); self.cv_res.delete("ui_roi")
        self.cv_res.delete("tangent"); self.cv_res.delete("ov_ca")
        self.fit_params = None; self.drawn_fit_points = None; self.edge_pts_global = None; self.ca_result = None
        r = self._ca_run()
        if len(r["edge"]) == 0:
            messagebox.showerror("Err", "Cannot detect the drop edge: " + r["message"]); return
        if self.baseline_params is None:
            self._ca_set_baseline(r)
        self.edge_pts_global = np.asarray(r["edge"], dtype=np.float32)
        self.edge_edited = False
        self.drop_contour = None
        self.draw_edge_scatter(self.edge_pts_global, self.img_scale_right, self.offset_x, self.offset_y)

    def fit_edge(self):
        """Fit Edge: the chosen fit through the edge points (also after editing them with ✏ / 🧹)."""
        if self.edge_pts_global is None or len(self.edge_pts_global) == 0:
            messagebox.showerror("Err", "Run Cal Drop Edge first"); return
        if self.baseline_params is None:
            messagebox.showerror("Err", "Apply Baseline first"); return
        self.cv_res.delete("fit_curve"); self.cv_res.delete("tangent"); self.cv_res.delete("ov_ca")
        if self.edge_edited:
            r = cca.measure_points(self.edge_pts_global, self.baseline_params, self.fit_method.get())
            r["baseline"] = self.baseline_params
        else:
            r = self._ca_run()
        self._ca_show_fit(r)
        if not r["ok"]:
            messagebox.showwarning("DropIX", "Fit: " + (r["message"] or "no angle"))

    def _ca_show_fit(self, r):
        self.ca_result = r
        self.fit_params = ("engine", self.fit_method.get())
        curves = [np.asarray(cc) for cc in r.get("curves", []) if len(cc) > 1]
        for cc in curves:
            self.draw_fit_curve(cc, self.img_scale_right, self.offset_x, self.offset_y)
        self.drawn_fit_points = np.vstack(curves) if curves else None

    def auto_contact_angle(self):
        """⚡ Auto: baseline, edge, fit and angle in one step on the current (cropped) picture."""
        if self.rotated_img is None:
            if self.display_frame is None:
                messagebox.showerror("DropIX", "Open a video first"); return
            h, w = self.display_frame.shape[:2]          # no crop yet: use the whole frame
            self.cropped_img = self.display_frame.copy(); self.last_crop_box = (0, 0, w, h)
            self.rotated_img = self.cropped_img.copy()
            self.clear_all()
            self.root.update_idletasks()
            self.show_res()
        elif self.display_frame is not None and self.last_crop_box is not None:
            x1, y1, x2, y2 = self.last_crop_box           # the frame shown now, with the same crop and turn
            img = self.display_frame[y1:y2, x1:x2].copy()
            if img.shape[:2] == self.cropped_img.shape[:2]:
                self.cropped_img = img
                if abs(self.total_rotation) > 1e-9:
                    h, w = img.shape[:2]
                    M = cv2.getRotationMatrix2D((w / 2, h / 2), self.total_rotation, 1)
                    img = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
                self.rotated_img = img
                self.show_res()
        keep = self._ca_baseline() is not None
        self.cv_res.delete("fit_curve"); self.cv_res.delete("edge_curve"); self.cv_res.delete("tangent"); self.cv_res.delete("ov_ca")
        r = self._ca_run()
        if not keep:
            self._ca_set_baseline(r)
        if len(r["edge"]) == 0:
            messagebox.showerror("DropIX", "No drop found: " + r["message"]); return
        self.edge_pts_global = np.asarray(r["edge"], dtype=np.float32); self.edge_edited = False
        self.draw_edge_scatter(self.edge_pts_global, self.img_scale_right, self.offset_x, self.offset_y)
        self._ca_show_fit(r)
        self.calc_contact_angle_final()
        self.ca_over_time()

    CA_TIME_FRAMES = 120          # θ over time measures at most about this many frames of a video (every n-th)

    def _ca_prep(self):
        """Frame (BGR) -> gray picture as in the main window: brightness / contrast, crop and turn."""
        alpha = 1.0 + self.v_contrast.get() / 100.0
        beta = self.v_bright.get()
        box = self.last_crop_box
        rot = float(getattr(self, "total_rotation", 0.0) or 0.0)

        def prep(f):
            img = cv2.convertScaleAbs(f, alpha=alpha, beta=beta)
            if box is not None:
                x1, y1, x2, y2 = box
                img = img[y1:y2, x1:x2]
            if abs(rot) > 1e-9:
                h, w = img.shape[:2]
                img = cv2.warpAffine(img, cv2.getRotationMatrix2D((w / 2, h / 2), rot, 1), (w, h),
                                     borderMode=cv2.BORDER_REPLICATE)
            return cca.to_gray(img)
        return prep

    def ca_over_time(self):
        """θ against time: the contact angle of every n-th frame of the video with the crop, turn, baseline, drop box
        and fit of the main window, in the background. The Over time card shows it; the result of the frame
        measured stays the result. Not run again for the same video and settings."""
        if not self.video_path or self.rotated_img is None:
            return
        n = int(getattr(self, "total_frames", 0) or 0)
        if n < 2:
            return
        base = self._ca_baseline()
        roi = self._ca_roi(base) if base is not None else None
        method = self.fit_method.get()
        key = (self.video_path, tuple(self.last_crop_box or ()), round(float(self.total_rotation or 0), 4), method,
               None if base is None else (round(base[0], 1), round(base[1], 5)), roi,
               self.v_contrast.get(), self.v_bright.get())
        if key == getattr(self, "_ca_time_key", None):
            return
        self._ca_time_key = key
        self._ca_time_gen = getattr(self, "_ca_time_gen", 0) + 1        # an older run still going is ignored
        gen, every, prep = self._ca_time_gen, max(1, -(-n // self.CA_TIME_FRAMES)), self._ca_prep()
        path, video = (self.temp_file or self.video_path), self.video_path     # the copy the main window reads
        q = queue.Queue()
        stop = lambda: gen != self._ca_time_gen

        def work():
            try:
                recs, _info = cca.analyse_video(path, method, every, 0, None, base, prep, roi=roi, stop=stop,
                                                progress=lambda p: q.put(("p", p)))
                q.put(("done", recs))
            except Exception as e:
                q.put(("error", str(e)))

        def poll():
            if gen != self._ca_time_gen:
                return
            try:
                while True:
                    m = q.get_nowait()
                    if m[0] == "p":
                        self.rails["CA"].status("more", "θ over time: working … %d %%" % (100 * m[1]))
                    elif m[0] == "error":
                        self.rails["CA"].status("more", "θ over time: " + m[1][:60])
                        return
                    else:
                        ok = [r for r in m[1] if r["ok"]]
                        if ok:
                            self.series_ca(m[1], video, report=False)
                            self.rails["CA"].status("more", "θ over time: %d of %d frames" % (len(ok), len(m[1])))
                        else:
                            self.rails["CA"].status("more", "θ over time: no angle in the other frames")
                        return
            except queue.Empty:
                pass
            self.root.after(200, poll)

        self.rails["CA"].status("more", "θ over time: working …")
        threading.Thread(target=work, daemon=True).start()
        self.root.after(200, poll)

    def compare_all_fits(self):
        """⚖ Every fit on the drop shown (or on the edge points edited with ✏ / 🧹), with the recommended one."""
        if self.rotated_img is None:
            self.auto_contact_angle()                 # sets up the frame, baseline and edge first
            if self.rotated_img is None:
                return
        self.root.config(cursor="watch"); self.root.update_idletasks()
        try:
            if self.edge_edited and self.edge_pts_global is not None and self.baseline_params is not None:
                rows, summ = cca.compare_methods(pts=self.edge_pts_global, baseline_mc=self.baseline_params)
                title = "Compare all fits (edited edge points)"
            else:
                gray = self._work_gray_ca()
                base = self._ca_baseline()
                if base is None:
                    base = cca.find_surface(gray)
                roi = self._ca_roi(base)
                hint = (roi[0] + roi[2]) / 2.0 if roi else None
                rows, summ = cca.compare_methods(gray, base, hint, None, roi)
                title = "Compare all fits"
        finally:
            self.root.config(cursor="")
        self.compare_rows = rows

        def use(method):
            self.fit_method.set(method)
            r = next((x["result"] for x in rows if x["method"] == method), None)
            if r is None:
                return
            if self.edge_edited:
                r = dict(r); r["baseline"] = self.baseline_params
            self.cv_res.delete("fit_curve"); self.cv_res.delete("tangent"); self.cv_res.delete("ov_ca")
            if len(r.get("edge", [])) and not self.edge_edited:
                self.edge_pts_global = np.asarray(r["edge"], dtype=np.float32)
                self.cv_res.delete("edge_curve")
                self.draw_edge_scatter(self.edge_pts_global, self.img_scale_right, self.offset_x, self.offset_y)
                if self.baseline_params is None:
                    self._ca_set_baseline(r)
            self._ca_show_fit(r)
            if r["ok"]:
                self.calc_contact_angle_final()
        from dropix_video import CompareFitsWindow

        def use_and_back(method):
            self._show_view("picture")
            self.root.update_idletasks()
            use(method)
        self.compare_window = CompareFitsWindow(self.view_box, rows, summ, on_use=use_and_back, title=title,
                                                on_close=lambda: self._show_view("picture"))
        self._set_panel("compare", self.compare_window, title)

    def open_sa_window(self):
        """The sliding angle panel in the work area (made once; it follows the video opened in the main window)."""
        from dropix_slide import SlidingAngleWindow
        w = getattr(self, "sa_window", None)
        if w is None or not w.winfo_exists():
            w = self.sa_window = SlidingAngleWindow(self.view_box, app=self, theme=th.PANEL_THEME,
                                                    on_close=lambda: self.set_method("CA"))
            self.views["sa"] = w
            self.view_titles["sa"] = "Sliding angle of a tilting-stage video"
        elif (self.video_path and w.path != self.video_path and w.worker is None and w.res is None):
            w.path = self.video_path          # a new video in the main window, nothing analysed here yet
            w._open_video()
        self._show_view("sa")

    def _lang_colors(self):
        """White letters on the chosen side only (the widget has one text colour for both)."""
        for k, b in self.seg_lang._buttons_dict.items():
            b.configure(text_color=th.WHITE if k == self.seg_lang.get() else th.INK_SOFT)

    def change_zoom(self, step):
        """A− / A+: one size down or up, at once and for the next start."""
        k = min(max(th.ZOOMS.index(th.ZOOM[0]) + step, 0), len(th.ZOOMS) - 1)
        if th.ZOOMS[k] == th.ZOOM[0]:
            return
        th.set_zoom(self.root, th.ZOOMS[k])
        th.style_fonts(self.root, lang.LANG[0] == "TH")
        lang.rescale(self.root)
        self.rail_box.configure(width=th.PX(370))
        self._fit_middle()
        self.lbl_zoom.configure(text="%d %%" % round(100 * th.ZOOM[0]))
        save_setting("zoom", th.ZOOM[0])

    def set_language(self, code):
        """TH / EN beside About: the texts of the whole window change at once, the work goes on as it was."""
        lang.set_lang(code, self.root)
        save_setting("lang", lang.LANG[0])
        self._lang_colors()

    def show_about(self):
        """About DropIX: the name (Drop Image eXplorer), version, what it measures, history, author and licence."""
        old = getattr(self, "_about", None)
        if old is not None and old.winfo_exists():
            old.lift(); old.focus_force(); return
        w = self._about = tk.Toplevel(self.root, bg=th.WHITE)
        w.title(lang.tr("About DropIX")); w.resizable(False, False); w.transient(self.root)
        fam = th._FAMILY[0]
        box = tk.Frame(w, bg=th.WHITE); box.pack(padx=th.PX(28), pady=(th.PX(22), th.PX(16)))
        tk.Label(box, text="DropIX", bg=th.WHITE, fg=th.BRAND, font=(fam, th.PT(26), "bold")).pack(anchor="w")
        # the name: Drop Image eXplorer, with the I and the X of the name standing out
        row = tk.Frame(box, bg=th.WHITE); row.pack(anchor="w", pady=(0, th.PX(10)))
        for txt, hi in (("Drop ", False), ("I", True), ("mage e", False), ("X", True), ("plorer", False)):
            tk.Label(row, text=txt, bg=th.WHITE, fg=th.BRAND if hi else th.INK, bd=0, padx=0,
                     font=(fam, th.PT(16), "bold" if hi else "normal")).pack(side=tk.LEFT)
        lines = [
            ("drop shape analysis software  ·  version %s" % APP_VERSION, th.INK, "normal"),
            ("Contact angle  ·  sliding angle  ·  surface tension, from pictures and videos of drops", th.INK, "normal"),
            ("", None, None),
            ("Formerly DropYod / YodYod; the successor of CASTA v2 (Contact Angle & Surface Tension Analyzer).",
             th.INK_SOFT, "normal"),
            ("", None, None),
            ("Copyright © 2026 Teeranan Nongnual", th.INK, "bold"),
            ("Department of Chemistry, Faculty of Science, Burapha University, Thailand", th.INK_SOFT, "normal"),
            ("Software: PolyForm Noncommercial 1.0.0  ·  documentation and images: CC BY-NC 4.0", th.INK_SOFT, "normal"),
            ("If you use DropIX in your work, please cite it (CITATION.cff).", th.INK_SOFT, "normal"),
        ]
        for txt, fg, wt in lines:
            if not txt:
                tk.Frame(box, bg=th.WHITE, height=th.PX(6)).pack(); continue
            tk.Label(box, text=txt, bg=th.WHITE, fg=fg, font=(fam, th.PT(th.SZ["body"]), wt),
                     justify=tk.LEFT).pack(anchor="w")
        th.LButton(w, "Close", w.destroy, "outline", height=30, width=110).pack(pady=(0, th.PX(18)))
        w.bind("<Escape>", lambda e: w.destroy())
        w.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - w.winfo_height()) // 3
        w.geometry("+%d+%d" % (max(0, x), max(0, y)))
        w.focus_force()

    def open_guide(self, mode):
        """Read more: the page of how a method works, in the middle (Back returns to the method's own view)."""
        from dropix_guide import GuidePage
        page = GuidePage(self.view_box, mode)
        self._set_panel("guide", page, "How it works: " + th.MODES[mode]["name"])

    def open_video_ca_window(self):
        if not self.video_path:
            messagebox.showinfo("DropIX", "Open a video first (and crop the drop with some of the sample below it)"); return
        from dropix_video import VideoCAWindow
        self.video_ca_window = VideoCAWindow(self.view_box, app=self, theme=th.PANEL_THEME)
        self._set_panel("frames", self.video_ca_window, "Contact angle of every frame")

    def toggle_erase_mode(self):
        if self.pen_mode:
            self.pen_mode = False
            if self.btn_pen:
                self.btn_pen.config(bg="#00C853", fg="white")
        self.erase_mode = not self.erase_mode
        if self.erase_mode:
            self.btn_erase.config(bg="#FF5722", fg="white")
            self.cv_res.config(cursor="dotbox")
        else:
            self.btn_erase.config(bg=THEME["bg_tool"], fg="black")
            self.cv_res.config(cursor="")

    def toggle_pen_mode(self):
        if self.erase_mode:
            self.erase_mode = False
            self.btn_erase.config(bg=THEME["bg_tool"], fg="black")
        self.pen_mode = not self.pen_mode
        if self.pen_mode:
            self.btn_pen.config(bg="#00A844", fg="white")
            self.cv_res.config(cursor="pencil")
        else:
            self.btn_pen.config(bg="#00C853", fg="white")
            self.cv_res.config(cursor="")

    def _do_add_point_at(self, cx, cy):
        if self.rotated_img is None:
            return
        sc, ox, oy = self.img_scale_right, self.offset_x, self.offset_y
        if sc <= 0:
            return
        ix = (cx - ox) / sc
        iy = (cy - oy) / sc
        h, w = self.rotated_img.shape[:2]
        if ix < 0 or iy < 0 or ix >= w or iy >= h:
            return

        new_pt = np.array([[float(ix), float(iy)]], dtype=np.float32)
        if self.edge_pts_global is None or len(self.edge_pts_global) == 0:
            self.edge_pts_global = new_pt
        else:
            pts = np.asarray(self.edge_pts_global, dtype=np.float32)
            d2 = np.sum((pts - new_pt[0]) ** 2, axis=1)
            if np.min(d2) < 4.0:
                return
            self.edge_pts_global = np.vstack([pts, new_pt])

        self.fit_params = None
        self.drawn_fit_points = None
        self.ca_result = None; self.edge_edited = True
        self.cv_res.delete("fit_curve")
        self.cv_res.delete("tangent")
        self.cv_res.delete("ov_ca")
        self.draw_edge_scatter(self.edge_pts_global, sc, ox, oy)

    def _do_erase_at(self, cx, cy):
        if self.edge_pts_global is None or len(self.edge_pts_global) == 0:
            return
        sc, ox, oy = self.img_scale_right, self.offset_x, self.offset_y
        if sc <= 0: return
        ix = (cx - ox) / sc
        iy = (cy - oy) / sc
        erase_r = 15.0 / sc
        pts = self.edge_pts_global
        dx = pts[:, 0] - ix; dy = pts[:, 1] - iy
        keep = (dx*dx + dy*dy) > (erase_r * erase_r)
        self.edge_pts_global = pts[keep]
        if not keep.all():
            self.edge_edited = True; self.ca_result = None
        self.draw_edge_scatter(self.edge_pts_global, sc, ox, oy)

    def draw_fit_curve(self, points, sc, ox, oy):
        draw_pts = []
        for p in points: draw_pts.extend([p[0]*sc+ox, p[1]*sc+oy])
        self.cv_res.create_line(draw_pts, fill=THEME["line_fit"], width=2, tags="fit_curve")
        self.drawn_fit_points = points # Save for intersection

    def _ellipse_intersections_with_baseline(self, box, baseline_params):
        (h, k), (axis_major, axis_minor), angle_deg = box
        a = axis_major / 2.0
        b = axis_minor / 2.0
        if a <= 1e-9 or b <= 1e-9:
            return []

        phi = math.radians(angle_deg)
        cp = math.cos(phi)
        sp = math.sin(phi)
        m, c0 = baseline_params
        pts = []

        if abs(m) > 1e8:
            x0 = c0
            pu = sp
            qu = cp * (x0 - h) - sp * k
            pv = cp
            qv = -sp * (x0 - h) - cp * k
            A = (pu * pu) / (a * a) + (pv * pv) / (b * b)
            B = 2.0 * ((pu * qu) / (a * a) + (pv * qv) / (b * b))
            C = (qu * qu) / (a * a) + (qv * qv) / (b * b) - 1.0
            D = B * B - 4.0 * A * C
            if D < 0:
                return []
            D = max(0.0, D)
            sqrt_D = math.sqrt(D)
            y_roots = [(-B - sqrt_D) / (2.0 * A), (-B + sqrt_D) / (2.0 * A)]
            for yy in y_roots:
                pts.append((x0, yy))
            return pts

        p = cp + sp * m
        q = sp * (c0 - k) - cp * h
        r = -sp + cp * m
        s = cp * (c0 - k) + sp * h
        A = (p * p) / (a * a) + (r * r) / (b * b)
        B = 2.0 * ((p * q) / (a * a) + (r * s) / (b * b))
        C = (q * q) / (a * a) + (s * s) / (b * b) - 1.0
        D = B * B - 4.0 * A * C
        if D < 0:
            return []
        D = max(0.0, D)
        sqrt_D = math.sqrt(D)
        x_roots = [(-B - sqrt_D) / (2.0 * A), (-B + sqrt_D) / (2.0 * A)]
        for xx in x_roots:
            yy = m * xx + c0
            pts.append((xx, yy))
        return pts

    def _polyline_intersections_with_baseline(self, poly, m, c0, tol=1.0):
        pts = np.asarray(poly, dtype=np.float64)
        if len(pts) < 2:
            return []

        vals = m * pts[:, 0] - pts[:, 1] + c0
        candidates = []

        # Accept points already on/very near baseline.
        for i in range(len(pts)):
            if abs(vals[i]) <= tol:
                candidates.append((float(pts[i, 0]), float(pts[i, 1])))

        # Segment-wise crossing (also covers one endpoint very close to baseline).
        for i in range(len(pts) - 1):
            p1 = pts[i]; p2 = pts[i + 1]
            v1 = vals[i]; v2 = vals[i + 1]

            if (v1 < -tol and v2 > tol) or (v1 > tol and v2 < -tol) or (abs(v1) <= tol < abs(v2)) or (abs(v2) <= tol < abs(v1)):
                denom = (v1 - v2)
                if abs(denom) < 1e-12:
                    continue
                t = v1 / denom
                if 0.0 <= t <= 1.0:
                    ix = p1[0] + t * (p2[0] - p1[0])
                    iy = p1[1] + t * (p2[1] - p1[1])
                    candidates.append((float(ix), float(iy)))

        # Deduplicate close points.
        uniq = []
        for p in sorted(candidates, key=lambda q: q[0]):
            if not uniq:
                uniq.append(p)
                continue
            if math.hypot(p[0] - uniq[-1][0], p[1] - uniq[-1][1]) > 1.2:
                uniq.append(p)
        return uniq

    def _poly_model_intersections_with_baseline(self, fit_params, poly_points=None):
        if fit_params is None or len(fit_params) < 3:
            return []
        fit_kind = fit_params[0]
        if fit_kind not in ("Parabola", "Robust"):
            return []

        coeffs = np.asarray(fit_params[1], dtype=np.float64)
        ang = float(fit_params[2])
        anchor_pts = self._get_baseline_anchor_points_image()
        if len(anchor_pts) == 2:
            cos_a = math.cos(-ang); sin_a = math.sin(-ang)
            rot_anchor = []
            for p in anchor_pts:
                rot_anchor.append([p[0]*cos_a - p[1]*sin_a, p[0]*sin_a + p[1]*cos_a])
            rot_anchor = np.array(rot_anchor, dtype=np.float64)
            y_base_rot = float(np.mean(rot_anchor[:, 1]))
        else:
            y_base_rot = 0.0

        roots = self._poly_real_roots_for_baseline(coeffs, y_base_rot)
        if len(roots) == 0:
            return []

        inv_cos = math.cos(ang); inv_sin = math.sin(ang)
        pts = []
        for xr in roots:
            yr = float(np.polyval(coeffs, xr))
            xg = xr * inv_cos - yr * inv_sin
            yg = xr * inv_sin + yr * inv_cos
            pts.append((float(xg), float(yg)))

        # Keep roots near drawn fit span to avoid remote polynomial branches.
        if poly_points is not None and len(poly_points) >= 2:
            poly = np.asarray(poly_points, dtype=np.float64)
            x_min = float(np.min(poly[:, 0])); x_max = float(np.max(poly[:, 0]))
            span = max(1.0, x_max - x_min)
            lo = x_min - 0.5 * span
            hi = x_max + 0.5 * span
            pts = [p for p in pts if lo <= p[0] <= hi]
        return pts

    def _select_i1_i2(self, intersections, poly_points=None):
        if intersections is None or len(intersections) < 2:
            return None, None
        pts = sorted([(float(p[0]), float(p[1])) for p in intersections], key=lambda p: p[0])
        dedup = []
        for p in pts:
            if not dedup or math.hypot(p[0] - dedup[-1][0], p[1] - dedup[-1][1]) > 1.2:
                dedup.append(p)
        pts = dedup
        if len(pts) < 2:
            return None, None

        anchor_pts = self._get_baseline_anchor_points_image()
        if len(anchor_pts) == 2:
            anchors = sorted(anchor_pts.tolist(), key=lambda p: p[0])
            left_anchor_x = float(anchors[0][0])
            right_anchor_x = float(anchors[1][0])
            split_x = 0.5 * (left_anchor_x + right_anchor_x)
        elif poly_points is not None and len(poly_points) > 0:
            poly = np.asarray(poly_points, dtype=np.float64)
            split_x = float(np.median(poly[:, 0]))
            left_anchor_x = float(np.min(poly[:, 0]))
            right_anchor_x = float(np.max(poly[:, 0]))
        else:
            split_x = 0.5 * (pts[0][0] + pts[-1][0])
            left_anchor_x = pts[0][0]
            right_anchor_x = pts[-1][0]

        left_candidates = [p for p in pts if p[0] <= split_x]
        right_candidates = [p for p in pts if p[0] >= split_x]

        if len(left_candidates) == 0:
            left_candidates = pts
        if len(right_candidates) == 0:
            right_candidates = pts

        i1 = min(left_candidates, key=lambda p: abs(p[0] - left_anchor_x))
        i2 = min(right_candidates, key=lambda p: abs(p[0] - right_anchor_x))

        if i1[0] > i2[0]:
            i1, i2 = i2, i1
        if math.hypot(i1[0] - i2[0], i1[1] - i2[1]) < 1e-6:
            i1 = pts[0]
            i2 = pts[-1]
        return i1, i2

    def _ellipse_tangent_vector(self, box, x, y):
        (h, k), (axis_major, axis_minor), angle_deg = box
        a = axis_major / 2.0
        b = axis_minor / 2.0
        phi = math.radians(angle_deg)
        cp = math.cos(phi)
        sp = math.sin(phi)

        xp = cp * (x - h) + sp * (y - k)
        yp = -sp * (x - h) + cp * (y - k)

        fx = 2.0 * (xp / (a * a)) * cp + 2.0 * (yp / (b * b)) * (-sp)
        fy = 2.0 * (xp / (a * a)) * sp + 2.0 * (yp / (b * b)) * cp

        tx = -fy
        ty = fx
        norm = math.hypot(tx, ty)
        if norm < 1e-12:
            return (1.0, 0.0)
        return (tx / norm, ty / norm)

    def _line_direction_from_slope(self, m):
        if abs(m) > 1e8:
            return (0.0, 1.0)
        n = math.hypot(1.0, m)
        return (1.0 / n, m / n)

    def _normalize_vec(self, vx, vy):
        norm = math.hypot(vx, vy)
        if norm < 1e-12:
            return (1.0, 0.0)
        return (vx / norm, vy / norm)

    def _angle_between_vectors_0_180(self, v1, v2):
        v1n = self._normalize_vec(v1[0], v1[1])
        v2n = self._normalize_vec(v2[0], v2[1])
        dot = v1n[0] * v2n[0] + v1n[1] * v2n[1]
        dot = max(-1.0, min(1.0, dot))
        return math.degrees(math.acos(dot))

    def _acute_angle_between_vectors(self, v1, v2):
        dot = abs(v1[0] * v2[0] + v1[1] * v2[1])
        dot = max(-1.0, min(1.0, dot))
        return math.degrees(math.acos(dot))

    def calc_contact_angle_final(self):
        """Contact points, tangents and angles of the last fit (fits now if needed)."""
        if self.ca_result is None:
            if self.edge_pts_global is None or len(self.edge_pts_global) == 0:
                self.calc_drop_fit()
                if self.edge_pts_global is None:
                    return
            self.fit_edge()
        r = self.ca_result
        if r is None:
            return
        self.cv_res.delete("ov_ca"); self.cv_res.delete("tangent")
        self.last_mode_calc = "CA"
        if not r["ok"]:
            messagebox.showerror("DropIX", "No contact angle: " + (r["message"] or "fit failed")); return
        L, R = r["left"], r["right"]
        Avg = (L + R) / 2
        size = 0.25 * max(40.0, r.get("width_px") or 100.0) * self.img_scale_right
        for i, side in enumerate(("left", "right")):
            (px, py), (vx, vy) = r["contact_" + side], r["tan_" + side]
            tx, ty = self._to_canvas(px, py)
            create_inverted_canvas_text(self.cv_res, tx + (20 if i == 0 else -20), ty + 25, text=f"I{i+1}", fill="yellow", outline="black", font=("Arial", 12, "bold"), tags="ov_ca")
            self.cv_res.create_oval(tx - 4, ty - 4, tx + 4, ty + 4, fill="yellow", outline="black", tags="ov_ca")
            l = max(60.0, size)
            self.cv_res.create_line(tx, ty, tx + vx * l, ty + vy * l, fill=THEME["line_tan"], width=3, arrow=tk.LAST, arrowshape=(16, 20, 8), tags="tangent")
        method = self.fit_params[1] if self.fit_params else self.fit_method.get()
        rms = max(r.get("rms_left", float("nan")), r.get("rms_right", float("nan")))
        wpx, hpx = r.get("width_px", float("nan")), r.get("height_px", float("nan"))
        self.export_data_ca = {"L": f"{L:.2f}", "R": f"{R:.2f}", "Avg": f"{Avg:.2f}", "method": method, "rms_px": f"{rms:.3f}",
                               "base_px": f"{wpx:.2f}", "height_px": f"{hpx:.2f}"}
        if self.scale_factor:
            self.export_data_ca["base_mm"] = f"{wpx / self.scale_factor:.4f}"
            self.export_data_ca["height_mm"] = f"{hpx / self.scale_factor:.4f}"
        mm = (lambda v: f"{v:.1f} px = {v / self.scale_factor:.3f} mm") if self.scale_factor else (lambda v: f"{v:.1f} px")
        details = [("fit", method), ("fit rms", f"{rms:.2f} px"), ("base", mm(wpx)), ("height", mm(hpx))]
        self._report("CA", f"{Avg:.1f}°", f"left {L:.1f}°    right {R:.1f}°", details,
                     [r["message"]] if r.get("message") else [], value=f"{Avg:.1f}° (L {L:.1f}, R {R:.1f})", how=method,
                     data=self.export_data_ca, note=f"{method}: " + cca.METHOD_INFO.get(method, ""))

    # --- EXPORT ---
    # --- DropIX: needle scale, Young–Laplace fit, batch, CSV ---
    def _needle_scale_follows_od(self, od):
        """A scale taken from the needle belongs to the OD it was made with: with another OD now, measure it again
        (it used to stay, so correcting a wrong OD changed nothing). A scale set by hand stays."""
        if self.scale_factor and self._scale_od and abs(self._scale_od - od) > 1e-9:
            self.scale_factor *= self._scale_od / od
            self._scale_od = od

    def get_drho(self):
        try: return float(self.ent_drho.get())
        except: return DELTA_RHO

    def on_const_preset(self, _=None):
        i = self.cmb_const.current()
        if i == 0: a, b = cpd.A_EXACT, cpd.B_EXACT
        elif i == 1: a, b = cpd.A_GOY, cpd.B_GOY
        else: return
        self.ent_a.delete(0, tk.END); self.ent_a.insert(0, str(a)); self.ent_b.delete(0, tk.END); self.ent_b.insert(0, str(b))

    def _gray_work_image(self):
        if self.rotated_img is None: return None
        return cv2.cvtColor(self.rotated_img, cv2.COLOR_RGB2GRAY)

    def _to_canvas(self, x, y):
        sc, ox, oy = self.img_scale_right, self.offset_x, self.offset_y
        return x * sc + ox, y * sc + oy

    def auto_scale_needle(self):
        gray = self._gray_work_image()
        if gray is None: messagebox.showerror("DropIX", "Load a video and crop the drop (needle at the top of the crop) first."); return
        try: od = float(self.ent_needle_od.get())
        except: messagebox.showerror("DropIX", "Needle OD must be a number (mm)"); return
        try:
            ns = cpd.needle_scale(gray, od)
        except Exception as e:
            messagebox.showerror("DropIX", f"Needle not found: {e}\nCrop so that the needle enters from the top on a bright background."); return
        self.scale_factor = ns["px_per_mm"]; self.real_mm = od; self._scale_od = od
        self.cv_res.delete("ui_scale_box"); self.cv_res.delete("ui_scale_final"); self.cv_res.delete("ui")
        ya, yb = ns["rows"]; ym = (ya + yb) / 2
        x1, y1 = self._to_canvas(ns["xl"] - 2, ym); x2, y2 = self._to_canvas(ns["xr"] + 2, ym)
        self.cv_res.create_line(x1, y1, x2, y2, fill="red", width=2, tags="ui_scale_final")
        self.cv_res.create_text(x1 - 6, y1, text=f"needle {ns['needle_w_px']:.1f} px = {od} mm", anchor="e", fill="red", font=("Arial", 10, "bold"), tags=("ui_scale_final", "ui_scale_txt"))
        self.mode = "NONE"; self.show_res()

    def calc_yl_fit(self):
        gray = self._gray_work_image()
        if gray is None: messagebox.showerror("DropIX", "Load a video and crop the drop first."); return
        try: od = float(self.ent_needle_od.get())
        except ValueError: messagebox.showerror("DropIX", "Needle OD must be a number (mm)"); return
        drho = self.get_drho()
        self._needle_scale_follows_od(od)
        try:
            res, prof = cpd.analyse_image(gray, od, drho, px_per_mm=self.scale_factor if self.scale_factor else None)
        except Exception as e:
            messagebox.showerror("DropIX", f"Fit failed: {e}"); return
        self.pd_result, self.pd_prof = res, prof
        self.last_mode_calc = "ST"
        if not self.scale_factor: self.scale_factor = res["px_per_mm"]; self._scale_od = od
        self.cv_res.delete("ov_st"); self.cv_res.delete("ui_ov_scale")
        ov = cpd.overlay_points(prof, res, step=2)
        n = len(ov["edges"]) // 2
        for seg in (ov["edges"][:n], ov["edges"][n:]):
            pts = [c for x, y in seg for c in self._to_canvas(x, y)]
            if len(pts) >= 4: self.cv_res.create_line(*pts, fill="#00C853", width=2, tags="ov_st")
        for seg in ov["skipped"]:
            self.cv_res.create_line(*[c for x, y in seg for c in self._to_canvas(x, y)], fill="#FF9100", width=5, tags="ov_st")
        pts = [c for x, y in ov["fit"] for c in self._to_canvas(x, y)]
        if len(pts) >= 4: self.cv_res.create_line(*pts, fill=THEME["line_fit"], width=2, dash=(6, 3), tags="ov_st")
        x1, y1, x2, y2 = ov["de"]; a = self._to_canvas(x1, y1); b = self._to_canvas(x2, y2)
        self.cv_res.create_line(*a, *b, fill=THEME["line_de"], width=2, tags="ov_st")
        if ov["ds"]:
            x1, y1, x2, y2 = ov["ds"]; a = self._to_canvas(x1, y1); b = self._to_canvas(x2, y2)
            self.cv_res.create_line(*a, *b, fill=THEME["line_ds"], width=2, tags="ov_st")
        self.cv_res.delete("ui_scale_txt")
        self._update_scale_label()
        self.export_data_st = {"Scale": f"{res['px_per_mm']:.2f}", "De": f"{res['DE_mm']:.4f}", "Ds": f"{res['DS_mm']:.4f}", "S": f"{res['S']:.4f}",
                               "ST": f"{res['gamma_fit']:.3f}", "Bo": f"{res['Bo']:.4f}", "R0": f"{res['R0_mm']:.4f}", "rms": f"{res['rms_px']:.3f}", "skipped": f"{res['skipped']:.3f}",
                               "ST_A_exact": f"{res['gamma_A_exact']:.3f}", "ST_A_goy": f"{res['gamma_A_goy']:.3f}", "route": "B"}
        self._report("ST", f"{res['gamma_fit']:.2f} mN/m", "Young–Laplace fit",
                     [("Bo", f"{res['Bo']:.4f}"), ("R0", f"{res['R0_mm']:.4f} mm"), ("fit rms", f"{res['rms_px']:.2f} px"),
                      ("edge left out (glare)", f"{100 * res['skipped']:.0f} %"),
                      ("De / Ds / S", f"{res['DE_mm']:.3f} / {res['DS_mm']:.3f} mm / {res['S']:.3f}"),
                      ("two-diameter", f"{res['gamma_A_exact']:.2f} (exact a, b), {res['gamma_A_goy']:.2f} (Goy 2017) mN/m"),
                      ("Δρ", f"{drho:g} kg/m³"), ("scale", f"{res['px_per_mm']:.2f} px/mm (needle {od:g} mm)")],
                     value=f"{res['gamma_fit']:.2f} mN/m", how="Young–Laplace fit", data=self.export_data_st,
                     note=cpd.METHOD_INFO["Young–Laplace fit"])

    def _result_block(self, lines, size=10, gap=None):
        """Result text at the top right of the result canvas, on a white panel so that it stays readable over the image."""
        import tkinter.font as tkfont
        if gap is None: gap = tkfont.Font(family="Arial", size=size, weight="bold").metrics("linespace") + 3
        w_can = self.cv_res.winfo_width(); y = 10 + gap // 2
        for txt, col in lines:
            self.cv_res.create_text(w_can - 16, y, text=txt, anchor="e", fill=col, font=("Arial", size, "bold"), tags=("ov_st", "ov_st_txt")); y += gap
        bb = self.cv_res.bbox("ov_st_txt")
        if bb:
            self.cv_res.create_rectangle(bb[0] - 8, bb[1] - 5, bb[2] + 8, bb[3] + 5, fill="white", outline="#B0B0B0", tags=("ov_st", "ov_st_bg"))
            self.cv_res.tag_raise("ov_st_txt", "ov_st_bg")

    def _calc_st_subpixel(self):
        """Route A with the sub-pixel contour of the engine (needle located automatically).
        Returns False to fall back to the legacy contour method."""
        gray = self._gray_work_image()
        if gray is None: return False
        try: od = float(self.ent_needle_od.get())
        except ValueError: messagebox.showerror("DropIX", "Needle OD must be a number (mm)"); return True
        self._needle_scale_follows_od(od)
        try:
            prof = cpd.profile(gray, od, px_per_mm=self.scale_factor)
        except Exception:
            return False
        try: val_a = float(self.ent_a.get()); val_b = float(self.ent_b.get())
        except: val_a, val_b = cpd.A_EXACT, cpd.B_EXACT
        y, xl, xr = prof["y"], prof["xl"], prof["xr"]
        r = (xr - xl) / 2
        i_eq = int(np.argmax(r)); DE_px = 2 * r[i_eq]
        y_ds = prof["y_apex"] - DE_px
        if y_ds <= y.min(): return False
        DS_px = 2 * float(np.interp(y_ds, y, r))
        S = DS_px / DE_px; inv_H = val_a * S ** val_b
        DE_mm = DE_px / self.scale_factor; DS_mm = DS_px / self.scale_factor
        drho = self.get_drho()
        gamma = drho * GRAVITY * (DE_mm * 1e-3) ** 2 * inv_H * 1e3
        self.pd_result = None
        a = self._to_canvas(xl[i_eq], y[i_eq]); b = self._to_canvas(xr[i_eq], y[i_eq])
        self.cv_res.create_line(*a, *b, fill=THEME["line_de"], width=3, tags="ov_st")
        cx = (xl[i_eq] + xr[i_eq]) / 2
        a = self._to_canvas(cx, prof["y_apex"]); b = self._to_canvas(cx, prof["y_apex"] - DE_px)
        self.cv_res.create_line(*a, *b, fill=THEME["line_de"], dash=(4, 4), width=3, tags="ov_st")
        a = self._to_canvas(float(np.interp(y_ds, y, xl)), y_ds); b = self._to_canvas(float(np.interp(y_ds, y, xr)), y_ds)
        self.cv_res.create_line(*a, *b, fill=THEME["line_ds"], width=3, tags="ov_st")
        self.cv_res.delete("ui_scale_txt"); self.cv_res.delete("ui_ov_scale")
        self.export_data_st = {"Scale": f"{self.scale_factor:.2f}", "Ds": f"{DS_mm:.4f}", "De": f"{DE_mm:.4f}", "ST": f"{gamma:.3f}",
                               "S": f"{S:.4f}", "a": f"{val_a}", "b": f"{val_b}", "route": "A"}
        self._report("ST", f"{gamma:.2f} mN/m", "two-diameter (DE, DS), sub-pixel outline",
                     [("De", f"{DE_mm:.3f} mm"), ("Ds", f"{DS_mm:.3f} mm"), ("S = Ds/De", f"{S:.4f}"),
                      ("1/H", f"{val_a}·S^{val_b}"), ("Δρ", f"{drho:g} kg/m³"), ("scale", f"{self.scale_factor:.2f} px/mm")],
                     value=f"{gamma:.2f} mN/m", how="two-diameter", data=self.export_data_st,
                     note=cpd.METHOD_INFO["Two-diameter"])
        return True

    def append_csv(self):
        if not self.export_data_st and not self.export_data_ca:
            messagebox.showwarning("DropIX", "No results to save."); return
        f = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile="dropix_results.csv", confirmoverwrite=False)
        if not f: return
        row = {"video": os.path.basename(self.video_path) if self.video_path else "", "frame": self.current_frame_var.get(), "time": self.current_time_var.get()}
        if self.last_mode_calc == "ST": row.update(self.export_data_st)
        elif self.last_mode_calc == "CA": row.update(self.export_data_ca)
        new = not os.path.exists(f) or os.path.getsize(f) == 0
        with open(f, "a", newline="", encoding="utf8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(row.keys()))
            if new: w.writeheader()
            w.writerow(row)
        messagebox.showinfo("DropIX", f"Row appended to {os.path.basename(f)}")

    def open_batch_window(self):
        """The pendant-drop batch (isotherm / CMC) in the work area; made once, so its list of videos is kept."""
        from dropix_batch import BatchWindow
        w = getattr(self, "batch_window", None)
        if w is None or not w.winfo_exists():
            w = self.batch_window = BatchWindow(self.view_box, app=self, theme=th.PANEL_THEME)
            self.views["batch"] = w
            self.view_titles["batch"] = "Batch pendant drop → isotherm / CMC"
        od = self.ent_needle_od.get().strip()
        if od != getattr(self, "_batch_od", None):      # the needle of step 4, unless it was changed in the batch only
            self._batch_od = od
            w.v_od.set(od)
        self._show_view("batch")

    def copy_results(self):
        txt = ""
        if self.last_mode_calc == "ST" and self.export_data_st:
            d = self.export_data_st
            if d.get("route") == "B":
                txt = ("Scale (px/mm)\tDe (mm)\tDs (mm)\tS\tgamma fit (mN/m)\tBo\tR0 (mm)\trms (px)\tgamma A exact\tgamma A Goy\n"
                       f"{d['Scale']}\t{d['De']}\t{d['Ds']}\t{d['S']}\t{d['ST']}\t{d['Bo']}\t{d['R0']}\t{d['rms']}\t{d['ST_A_exact']}\t{d['ST_A_goy']}")
            else:
                txt = f"Scale (px/mm)\tDs (mm)\tDe (mm)\tS\tSurface Tension (mN/m)\n{d['Scale']}\t{d['Ds']}\t{d['De']}\t{d.get('S','')}\t{d['ST']}"
        elif self.last_mode_calc == "CA" and self.export_data_ca:
            d = self.export_data_ca
            txt = f"Contact angle (L)\tContact angle (R)\tContact angle (av)\tfit\trms (px)\n{d['L']}\t{d['R']}\t{d['Avg']}\t{d.get('method', '')}\t{d.get('rms_px', '')}"
        
        if txt:
            self.root.clipboard_clear(); self.root.clipboard_append(txt)
            messagebox.showinfo("Success", "Copied to clipboard.")
        else: messagebox.showwarning("Warning", "No results.")

    def copy_image_clip(self):
        try:
            self.root.update()
            x = self.cv_res.winfo_rootx(); y = self.cv_res.winfo_rooty()
            w = self.cv_res.winfo_width(); h = self.cv_res.winfo_height()
            img = ImageGrab.grab(bbox=(x, y, x+w, y+h))
            output = io.BytesIO()
            img.convert("RGB").save(output, "BMP")
            data = output.getvalue()[14:]
            output.close()
            import win32clipboard
            win32clipboard.OpenClipboard()
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_DIB, data)
            win32clipboard.CloseClipboard()
            messagebox.showinfo("Success", "Image copied.")
        except Exception as e: messagebox.showerror("Error", f"Copy failed: {e}")

    def save_png(self):
        f = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG","*.png")])
        if f:
            self.root.update()
            x = self.cv_res.winfo_rootx(); y = self.cv_res.winfo_rooty()
            w = self.cv_res.winfo_width(); h = self.cv_res.winfo_height()
            ImageGrab.grab(bbox=(x, y, x+w, y+h)).save(f)

    def __del__(self):
        if self.temp_file and os.path.exists(self.temp_file):
            try: os.remove(self.temp_file)
            except: pass

if __name__ == "__main__":
    root = tk.Tk()
    app = DropIXApp(root)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        try:
            root.destroy()
        except:
            pass