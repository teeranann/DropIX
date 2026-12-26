"""
dropix_pd.py — pendant-drop engine for DropIX
===============================================
Full axisymmetric Young–Laplace (Bashforth–Adams) fitting of a pendant-drop image, automatic
scale from the needle width, drop-cycle detection in a video and batch processing.

Image convention: grayscale uint8, dark drop + dark needle on a bright background, needle
entering from the top of the image (crop the frame so that the needle and the whole drop are
inside and nothing else dark touches them).

Public API (used by dropix.py)
  needle_scale(gray, od_mm)                  -> dict(px_per_mm, xl, xr, rows)
  analyse_image(gray, od_mm, drho, px_per_mm=None) -> (res, prof)
  overlay_points(prof, res)                  -> dict(edges=[(x,y)...], fit=[(x,y)...], de=(...), ds=(...),
                                                     skipped=[[(x,y)...]...])
  VideoReader(path)                          -> .n, .fps, .w, .h, .frame(i) (gray), .iter_small(width)
  detect_cycles(path, width, crop, progress) -> dict(times, apex, cycles=[(t0,t1)...], needle)
  batch_video(path, od_mm, drho, frac, max_cycles, crop, progress, label, conc) -> list of per-drop dicts
  two_line_cmc(conc, gamma, split=None)      -> dict(cmc, slope, intercept, slope2, intercept2, plateau, Gmax, Amin, ...)
                                                two lines with free slopes; points within 10 % of the CMC not fitted
Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropIX).
"""
from __future__ import annotations
import functools
import math
import numpy as np
import cv2
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

# what each way of measuring the surface tension is (shown in the window next to it and on the result)
METHOD_INFO = {
    "Young–Laplace fit": "Fits the whole outline of the hanging drop to the Young–Laplace equation: γ and the Bond "
                         "number. Pieces of the edge with reflected light are left out (orange). Scale from the "
                         "needle in the same picture. Recommended.",
    "Two-diameter": "γ from two widths: the widest (DE) and the one DE above the bottom (DS), with the Bashforth–Adams "
                    "table fit. A quick check; needs a scale.",
    "Every drop": "Finds where each drop starts and falls from the position of its lowest point, and fits only the "
                  "frames at 75–95 % of its life, when it is large and still at rest. The result is the mean of the "
                  "drops ± s.d. (nd = drops, n = frames).",
    "Batch": "Every drop in many videos at one drop age; γ against ln c gives the CMC and the surface excess.",
}

NEEDLE_OD_MM = 0.5                     # what the "Needle OD" boxes start with (the DSA needle of the lab)
G = 9.81
R_GAS = 8.314
N_A = 6.022e23
A_EXACT, B_EXACT = 0.3136, -2.636      # fitted to the exact Bashforth–Adams shape factor, 0.60 < S < 0.95
A_GOY, B_GOY = 0.345, -2.5             # constants transcribed in the teaching literature


# ----------------------------------------------------------------------------- masks and needle
def dark_mask(img, blur=5):
    g = cv2.GaussianBlur(img, (blur, blur), 0) if blur > 1 else img
    thr, _ = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return (g < thr).astype(np.uint8), thr, g


def roi_rows(mask, band_frac=0.5, margin=0.02):
    """Rows between dark bands at the top/bottom (black bars, needle hub, stage)."""
    h = mask.shape[0]
    rf = mask.mean(axis=1)
    y0 = 0
    while y0 < h and rf[y0] > band_frac:
        y0 += 1
    y1 = h - 1
    while y1 > y0 and rf[y1] > band_frac:
        y1 -= 1
    m = int(margin * h)
    return min(y0 + m, h - 2), max(y1 - m, y0 + 3)


def find_needle(mask):
    """Needle = dark vertical bar in the upper quarter of the region of interest. Returns (xl, xr, y0, y1)."""
    y0, y1 = roi_rows(mask)
    top = mask[y0: y0 + max(5, (y1 - y0) // 4)]
    colfrac = top.mean(axis=0)
    cols = np.where(colfrac > 0.9)[0]
    if len(cols) == 0:
        cols = np.where(colfrac > 0.6)[0]
    if len(cols) == 0:
        raise RuntimeError("needle not found (no dark vertical bar in the upper part of the image)")
    runs = np.split(cols, np.where(np.diff(cols) > 1)[0] + 1)
    run = max(runs, key=len)
    return int(run[0]), int(run[-1]), int(y0), int(y1)


def refine_needle(filled, xl, xr, y0, n_rows=25):
    """Needle edges from the filled drop+needle component on the rows just below y0
    (find_needle can under-estimate the width when the needle has a bright reflection stripe)."""
    xs0, xs1 = [], []
    for y in range(y0, min(filled.shape[0], y0 + n_rows)):
        idx = np.where(filled[y] > 0)[0]
        if len(idx):
            xs0.append(idx[0]); xs1.append(idx[-1])
    if len(xs0) < 5:
        return xl, xr
    nl, nr = int(np.median(xs0)), int(np.median(xs1))
    return (nl, nr) if nr - nl >= xr - xl else (xl, xr)


def needle_rows(y0, y_tip, needle_w):
    """Rows on which the needle width is measured: away from the top edge and at least
    0.75 needle widths above the tip (the wetted tip looks wider). Raises if too little needle is visible."""
    ya = y0 + 5
    yb = y_tip - max(40, int(0.75 * needle_w))
    if yb - ya < 10:
        raise RuntimeError("too little needle above the drop: include at least one needle diameter of needle in the crop")
    return ya, yb


def needle_width_subpix(gray, xl, xr, thr, rows, filled=None):
    """Sub-pixel needle width on the given rows: threshold crossings just outside the dark run
    (run taken from `filled` when given, else from the gray line around xl..xr)."""
    ws = []
    pad = max(5, (xr - xl) // 2)
    w = gray.shape[1]
    for y in rows:
        if filled is not None:
            idx = np.where(filled[y] > 0)[0]
            if len(idx) < 3:
                continue
            i0, i1 = int(idx[0]), int(idx[-1])
            if i0 <= 0 or i1 >= w - 1:
                continue
            line = gray[y].astype(float)
            a, b = line[i0 - 1], line[i0]
            xlft = (i0 - 1) + ((a - thr) / (a - b) if a != b else 0.5)
            a, b = line[i1], line[i1 + 1]
            xrgt = i1 + ((a - thr) / (a - b) if a != b else 0.5)
            ws.append(xrgt - xlft)
            continue
        x0 = max(0, xl - pad)
        line = gray[y, x0: xr + pad + 1].astype(float)
        below = line < thr
        if below.sum() < 3:
            continue
        idx = np.where(below)[0]
        i0, i1 = idx[0], idx[-1]
        if i0 == 0 or i1 >= len(line) - 1:
            continue
        xlft = x0 + (i0 - 1) + (line[i0 - 1] - thr) / (line[i0 - 1] - line[i0])
        xrgt = x0 + i1 + (line[i1] - thr) / (line[i1] - line[i1 + 1])
        ws.append(xrgt - xlft)
    return float(np.median(ws)) if ws else float("nan")


def drop_component(mask, xl, xr, y0=None, y1=None):
    """Connected dark component (inside rows y0..y1) that contains the needle axis; holes filled."""
    h, w = mask.shape
    if y0 is None:
        y0, y1 = roi_rows(mask)
    m = np.zeros_like(mask)
    m[y0:y1 + 1] = mask[y0:y1 + 1]
    n, lab = cv2.connectedComponents(m, connectivity=8)
    xc = (xl + xr) // 2
    ys = np.where(m[:, xc] > 0)[0]
    if len(ys) == 0:
        raise RuntimeError("no dark pixel on the needle axis")
    comp = (lab == lab[ys[0], xc]).astype(np.uint8)
    inv = 1 - comp
    ff = inv.copy()
    msk = np.zeros((h + 2, w + 2), np.uint8)
    cv2.floodFill(ff, msk, (0, 0), 0)
    return (comp | ff).astype(np.uint8)


def extent_signal(mask_small, xl, xr, y0=None, y1=None):
    filled = drop_component(mask_small, xl, xr, y0, y1)
    rows = np.where(filled.any(axis=1))[0]
    if len(rows) == 0:
        return np.nan, np.nan
    return rows[-1], filled.sum(axis=1).max()


def needle_scale(gray, od_mm, blur=5):
    """Scale (pixel/mm) from the sub-pixel needle width measured on rows above the drop."""
    mask, thr, g = dark_mask(gray, blur)
    xl, xr, y0, y1 = find_needle(mask)
    filled = drop_component(mask, xl, xr, y0, y1)
    rows_all = np.where(filled.any(axis=1))[0]
    y0 = max(y0, int(rows_all[0]))
    xl, xr = refine_needle(filled, xl, xr, y0)
    widths = filled.sum(axis=1)
    needle_w = xr - xl + 1
    y_apex = rows_all[-1]
    y_tip = None
    for y in range(y0, y_apex):
        if widths[y] > 1.25 * needle_w and widths[y + 1] > 1.25 * needle_w:
            y_tip = y
            break
    if y_tip is None:
        y_tip = y_apex
    ya, yb = needle_rows(y0, y_tip, needle_w)
    rows = list(range(ya, yb, max(1, (yb - ya) // 30)))
    nw = needle_width_subpix(g, xl, xr, thr, rows, filled)
    if not np.isfinite(nw):
        raise RuntimeError("needle width could not be measured")
    return dict(px_per_mm=nw / od_mm, needle_w_px=nw, xl=xl, xr=xr, rows=(ya, yb), y_tip=y_tip)


# ----------------------------------------------------------------------------- profile extraction
def profile(img, needle_od_mm=1.239, blur=5, px_per_mm=None):
    """Sub-pixel left/right drop edges per row below the needle tip.
    If px_per_mm is given it is used instead of the needle width (manual calibration)."""
    mask, thr, g = dark_mask(img, blur)
    h, w = img.shape
    nl, nr, y0, y1 = find_needle(mask)
    filled = drop_component(mask, nl, nr, y0, y1)
    rows = np.where(filled.any(axis=1))[0]
    y0 = max(y0, int(rows[0]))
    nl, nr = refine_needle(filled, nl, nr, y0)
    y_apex = rows[-1]
    widths = filled.sum(axis=1)
    needle_w = nr - nl + 1
    y_tip = None
    for y in range(y0, y_apex):
        if widths[y] > 1.25 * needle_w and widths[y + 1] > 1.25 * needle_w:
            y_tip = y
            break
    if y_tip is None:
        raise RuntimeError("no drop found below the needle")
    ya, yb = needle_rows(y0, y_tip, needle_w)
    nrows = list(range(ya, yb, max(1, (yb - ya) // 30)))
    nw = needle_width_subpix(g, nl, nr, thr, nrows, filled)
    if px_per_mm is None:
        if not np.isfinite(nw):
            raise RuntimeError("needle width could not be measured; set the scale manually")
        px_per_mm = nw / needle_od_mm
    ys, XL, XR = [], [], []
    for y in range(y_tip, y_apex):
        idx = np.where(filled[y] > 0)[0]
        if len(idx) == 0:
            continue
        i0, i1 = idx[0], idx[-1]
        line = g[y].astype(float)
        if i0 <= 0 or i1 >= w - 1:
            continue
        a, b = line[i0 - 1], line[i0]
        xlft = (i0 - 1) + ((a - thr) / (a - b) if a != b else 0.5)
        a, b = line[i1], line[i1 + 1]
        xrgt = i1 + ((a - thr) / (a - b) if a != b else 0.5)
        ys.append(y); XL.append(xlft); XR.append(xrgt)
    if len(ys) < 20:
        raise RuntimeError("drop too small (fewer than 20 contour rows)")
    return dict(y=np.array(ys, float), xl=np.array(XL), xr=np.array(XR), px_per_mm=px_per_mm,
                needle_w_px=nw, needle_x=(nl, nr), thr=thr, y_tip=y_tip, y_apex=y_apex)


@functools.lru_cache(maxsize=256)
def ba_profile(bo, s_max=12.0):
    """Outline of a hanging drop (x, z in units of R0, from the apex up) for the Bond number bo.

    The fit asks for the same bo several times in a row (R0 and the apex row do not change the outline), so the
    last outlines are kept; they are read-only. DOP853 with dense output takes far fewer steps than RK45 held at
    0.01 (1.1.2 and older), which made one fit last 6-9 s on the instrument PC. Points are closer near the apex,
    where the outline is steepest in z."""
    def rhs(s, y):
        x, z, phi = y
        sn = math.sin(phi)
        return (math.cos(phi), sn, 2.0 - bo * z - (1.0 if x < 1e-9 else sn / x))

    def stop(s, y):
        return y[2] - math.radians(179.0)
    stop.terminal = True
    s0 = 1e-4
    sol = solve_ivp(rhs, (s0, s_max), [s0, 0.5 * s0 ** 2, s0], method="DOP853", dense_output=True, events=stop,
                    rtol=1e-9, atol=1e-11)
    x, z, _phi = sol.sol(s0 + (sol.t[-1] - s0) * np.linspace(0.0, 1.0, 1501) ** 2)
    x.setflags(write=False); z.setflags(write=False)
    return x, z


BO_STEP = 0.01


def outline(bo):
    """ba_profile(bo), from the outlines at the four nearest multiples of BO_STEP (cubic in bo; within 1e-6 R0, and
    3e-4 R0 in the sharp neck of a small drop). These are kept, so the many frames of a video share them instead of solving the equation some 50 times each."""
    k = int(math.floor(bo / BO_STEP))
    if k < 3:
        return ba_profile(bo)
    near = [ba_profile(round(j * BO_STEP, 6)) for j in (k - 1, k, k + 1, k + 2)]
    ends = [z[-1] for _x, z in near]
    if max(ends) - min(ends) > 0.1 * max(ends):           # an outline that closes next to one that does not
        return ba_profile(bo)
    u = bo / BO_STEP - k
    w = (-u * (u - 1) * (u - 2) / 6, (u + 1) * (u - 1) * (u - 2) / 2, -(u + 1) * u * (u - 2) / 2, (u + 1) * u * (u - 1) / 6)
    return sum(a * x for a, (x, _z) in zip(w, near)), sum(a * z for a, (_x, z) in zip(w, near))


GLARE_PX = 0.25          # an edge point closer to the fit than this is never left out


def fit_profile(prof, drho=997.0, exclude_top_frac=0.08):
    """Least-squares fit of the Bashforth–Adams outline to the left and the right edge: R0 (px), Bo, apex row, and the
    axis (its column and a small slope).

    Light reflected at the edge of a drop makes a notch in it, always at the same place, often on one side only. Up to
    1.1.6 the half width was fitted, so a notch pulled the whole fit: γ was up to several mN/m off. Now the edge points
    that lie far from the fit (3 robust s.d., at least GLARE_PX) are left out and the others are fitted again. When
    this would take more than 40 % of the edge, the picture is bad, not the light: then all points stay, and the rms
    shows it. prof gets used_l / used_r (which rows counted); res["skipped"] is the part of the edge left out."""
    y, xl, xr = prof["y"], prof["xl"], prof["xr"]
    r = (xr - xl) / 2
    n = len(y)
    top = int(exclude_top_frac * n)
    yk, L, R = y[top:], xl[top:], xr[top:]
    nk, ym = len(yk), float(yk.mean())
    DE0 = 2 * r.max()
    apex0, axis0 = prof["y_apex"] + 0.5, float(np.median((xl + xr) / 2))

    def radius(p):
        """Half width of the fitted outline in each row; nan above its end."""
        xz, zz = outline(p[1])
        z = (p[2] - yk) / p[0]
        return np.where(z <= zz.max(), np.interp(z, zz, xz) * p[0], np.nan)

    def off(p):
        """How far each edge point is outside the fit (px): the left rows, then the right rows."""
        rad, mid = radius(p), p[3] + p[4] * (yk - ym) / 100
        return np.nan_to_num(np.r_[(mid - rad) - L, R - (mid + rad)], nan=50.0)

    def fit(p, use, **kw):
        return least_squares(lambda q: off(q)[use], p, x_scale=[DE0, 0.1, 1.0, 1.0, 1.0], max_nfev=200,
                             bounds=([DE0 * 0.3, 0.005, apex0 - 30, axis0 - 20, -5], [DE0 * 3, 2.0, apex0 + 30, axis0 + 20, 5]), **kw)

    every = np.ones(2 * nk, bool)
    use = every
    sol = fit([DE0 / 2 * 1.05, 0.25, apex0, axis0, 0.0], every, loss="soft_l1", f_scale=0.15, ftol=1e-3)      # rough; notches pull less
    near = np.ones(2 * max(1, int(round(0.012 * nk))) + 1)                # a notch is a little wider than what sticks out
    for k in range(6):
        e = off(sol.x)
        med = np.median(e[use])
        far = np.abs(e - med) > max(3 * 1.4826 * np.median(np.abs(e[use] - med)), GLARE_PX)
        keep = np.r_[np.convolve(far[:nk], near, "same") < 0.5, np.convolve(far[nk:], near, "same") < 0.5]
        if keep.mean() < 0.6:
            use = every
            sol = fit(sol.x, use)
            break
        if k and (keep == use).all():
            break
        use = keep
        sol = fit(sol.x, use, ftol=1e-6)
    R0, bo, apex, axis, slope = sol.x
    rms = math.sqrt(np.mean(sol.fun ** 2))
    both = np.r_[np.ones(top, bool), use[:nk] & use[nk:]]
    prof["used_l"], prof["used_r"] = np.r_[np.ones(top, bool), use[:nk]], np.r_[np.ones(top, bool), use[nk:]]
    # the two widths, with the fit where the edge has a notch
    rad = np.r_[r[:top], radius(sol.x)]
    r = np.where(both | ~np.isfinite(rad), r, rad)
    DE_px = 2 * r.max()
    y_ds = prof["y_apex"] - DE_px
    DS_px = 2 * np.interp(y_ds, y, r) if y_ds > y.min() else np.nan
    S = DS_px / DE_px if np.isfinite(DS_px) else np.nan
    pxmm = prof["px_per_mm"]
    R0_m = R0 / pxmm * 1e-3
    gamma = drho * G * R0_m ** 2 / bo * 1e3
    DE_mm = DE_px / pxmm
    out = dict(gamma_fit=gamma, R0_mm=R0_m * 1e3, Bo=bo, rms_px=rms, DE_mm=DE_mm,
               DS_mm=DS_px / pxmm if np.isfinite(DS_px) else np.nan, S=S, px_per_mm=pxmm, axis_px=float(axis),
               axis_slope=float(slope) / 100, axis_row=ym, skipped=float(1 - use.mean()),
               n_rows=int(nk), apex_fit=apex, DE_px=DE_px, DS_px=DS_px, y_ds=y_ds,
               cap_len_mm=math.sqrt(gamma * 1e-3 / (drho * G)) * 1e3)
    out["gamma_A_goy"] = two_diameter(DE_mm, S, drho, A_GOY, B_GOY) if np.isfinite(S) else np.nan
    out["gamma_A_exact"] = two_diameter(DE_mm, S, drho, A_EXACT, B_EXACT) if np.isfinite(S) else np.nan
    return out, sol


def two_diameter(DE_mm, S, drho=997.0, a=A_EXACT, b=B_EXACT):
    """Route A: gamma = drho g DE^2 / H with 1/H = a S^b. Returns mN/m."""
    inv_H = a * S ** b
    return drho * G * (DE_mm * 1e-3) ** 2 * inv_H * 1e3


def analyse_image(img, needle_od_mm=1.239, drho=997.0, px_per_mm=None):
    prof = profile(img, needle_od_mm, px_per_mm=px_per_mm)
    res, sol = fit_profile(prof, drho)
    res["needle_w_px"] = prof["needle_w_px"]; res["y_tip"] = prof["y_tip"]; res["y_apex"] = prof["y_apex"]
    return res, prof


def overlay_points(prof, res, step=1):
    """Points (image coordinates) for drawing: contour edges, fitted profile, DE and DS segments."""
    edges = [(float(a), float(y)) for y, a in zip(prof["y"][::step], prof["xl"][::step])] + \
            [(float(b), float(y)) for y, b in zip(prof["y"][::step], prof["xr"][::step])]
    xz, zz = ba_profile(res["Bo"])
    R0 = res["R0_mm"] * res["px_per_mm"]
    left, right = [], []
    for xx, z in zip(xz[::5], zz[::5]):
        yy = res["apex_fit"] - z * R0
        if yy < prof["y_tip"]:
            break
        mid = res["axis_px"] + res["axis_slope"] * (yy - res["axis_row"])
        left.append((mid - xx * R0, yy)); right.append((mid + xx * R0, yy))
    fit = left[::-1] + right
    y, xl, xr = prof["y"], prof["xl"], prof["xr"]
    i_eq = int(np.argmax(xr - xl))
    de = (float(xl[i_eq]), float(y[i_eq]), float(xr[i_eq]), float(y[i_eq]))
    ds = None
    if np.isfinite(res["DS_px"]):
        yd = res["y_ds"]
        ds = (float(np.interp(yd, y, xl)), float(yd), float(np.interp(yd, y, xr)), float(yd))
    skipped = []                                   # pieces of the edge the fit left out (reflected light)
    for x, used in ((xl, prof["used_l"]), (xr, prof["used_r"])):
        k = np.where(~used)[0]
        for run in np.split(k, np.where(np.diff(k) > 1)[0] + 1):
            if len(run) > 1:
                skipped.append([(float(x[i]), float(y[i])) for i in run])
    return dict(edges=edges, fit=fit, de=de, ds=ds, skipped=skipped)


def needle_in_crop(gray, blur=5):
    """Is there enough needle above the drop in this crop? The scale comes from the needle width, and the drop is
    taken to start where the needle ends. Returns "" when it is fine, else what is wrong."""
    try:
        mask, _thr, _g = dark_mask(gray, blur)
        xl, xr, y0, y1 = find_needle(mask)
        filled = drop_component(mask, xl, xr, y0, y1)
        rows = np.where(filled.any(axis=1))[0]
        y0 = max(y0, int(rows[0]))
        xl, xr = refine_needle(filled, xl, xr, y0)
    except RuntimeError:
        return "no needle at the top of the box"
    if xl <= 0 or xr >= gray.shape[1] - 1:
        return "the box cuts the needle or the drop at the side"
    widths, needle_w = filled.sum(axis=1), xr - xl + 1
    y = y0
    while y < rows[-1] and widths[y] <= 1.25 * needle_w:
        y += 1
    if y - y0 < 0.5 * needle_w:
        return "too little needle above the drop"
    return ""


# ----------------------------------------------------------------------------- video
class VideoReader:
    """Thin OpenCV wrapper (auto-rotates phone video)."""

    def __init__(self, path):
        self.cap = cv2.VideoCapture(path)
        if not self.cap.isOpened():
            raise RuntimeError("cannot open video: %s" % path)
        self.path = path
        self.n = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
        self.w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)); self.h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    def frame(self, i, gray=True):
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, f = self.cap.read()
        if not ok:
            raise RuntimeError("cannot read frame %d" % i)
        return cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) if gray else f

    def iter_small(self, width=270, crop=None, start=0):
        """Yield (index, small_gray) for every frame from start."""
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, int(start))
        i = int(start)
        while True:
            ok, f = self.cap.read()
            if not ok:
                break
            g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
            if crop is not None:
                x1, y1, x2, y2 = crop
                g = g[y1:y2, x1:x2]
            h = max(2, int(round(g.shape[0] * width / g.shape[1])))
            yield i, cv2.resize(g, (width, h), interpolation=cv2.INTER_AREA)
            i += 1

    def close(self):
        self.cap.release()


def find_cycles(times, apex, min_len_s=0.5, max_len_s=120.0, merge_s=0.3, jump_frac=0.3):
    """Detachments = apex row jumps up by more than jump_frac of the apex range."""
    a = np.array(apex, float)
    for i in range(1, len(a)):
        if np.isnan(a[i]):
            a[i] = a[i - 1]
    if np.all(np.isnan(a)):
        return [], 0.0
    rng = np.nanpercentile(a, 98) - np.nanpercentile(a, 2)
    d = np.diff(a)
    det = np.where(d < -jump_frac * rng)[0] + 1
    merged = []
    for i in det:
        if not merged or times[i] - times[merged[-1]] > merge_s:
            merged.append(i)
    cyc = []
    for s, e in zip(merged[:-1], merged[1:]):
        t0, t1 = times[s], times[e - 1]
        if min_len_s <= t1 - t0 <= max_len_s:
            cyc.append((float(t0), float(t1)))
    return cyc, float(rng)


def _ffmpeg_small_frames(path, w_out, h_out, w_small, crop=None):
    """Fast path: let ffmpeg decode, crop and down-scale (3-4x faster than OpenCV for 4K HEVC)."""
    import shutil, subprocess
    exe = shutil.which("ffmpeg")
    if exe is None:
        return None
    vf = []
    if crop is not None:
        x1, y1, x2, y2 = crop
        vf.append("crop=%d:%d:%d:%d" % (x2 - x1, y2 - y1, x1, y1))
        w_out, h_out = x2 - x1, y2 - y1
    h_small = max(2, int(round(h_out * w_small / w_out))); h_small -= h_small % 2
    vf.append("scale=%d:%d" % (w_small, h_small))
    cmd = [exe, "-v", "error", "-i", path, "-vf", ",".join(vf), "-vsync", "passthrough", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    nbytes = w_small * h_small

    def gen():
        i = 0
        while True:
            buf = p.stdout.read(nbytes)
            if len(buf) < nbytes:
                break
            yield i, np.frombuffer(buf, np.uint8).reshape(h_small, w_small)
            i += 1
        p.wait()
    return gen()


def detect_cycles(path, width=270, crop=None, progress=None, stop=None, use_ffmpeg=True):
    """Stream the whole video (down-scaled) and locate every detachment."""
    vr = VideoReader(path)
    apex, needle = [], None
    src = _ffmpeg_small_frames(path, vr.w, vr.h, width, crop) if use_ffmpeg else None
    if src is None:
        src = vr.iter_small(width, crop)
    for i, f in src:
        m, thr, g = dark_mask(f, blur=3)
        if needle is None:
            try:
                needle = find_needle(m)
            except RuntimeError:
                apex.append(np.nan)
                continue
        xl, xr, y0, y1 = needle
        try:
            a, w = extent_signal(m, xl, xr, y0, y1)
        except RuntimeError:
            a = np.nan
        apex.append(a)
        if progress and i % 60 == 0:
            progress(i / max(1, vr.n))
        if stop and stop():
            break
    times = np.arange(len(apex)) / vr.fps
    cyc, rng = find_cycles(times, apex)
    vr.close()
    return dict(times=times.tolist(), apex=[float(x) for x in apex], cycles=cyc, needle=needle, fps=vr.fps, n=vr.n, apex_range=rng)


def turned(gray, angle):
    """The picture turned about its middle by angle (degrees), as the main window does it."""
    if abs(angle) < 1e-9:
        return gray
    h, w = gray.shape[:2]
    return cv2.warpAffine(gray, cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1), (w, h), borderMode=cv2.BORDER_REPLICATE)


SCAN_W = 270             # the width the pictures are made smaller to when only the lowest point of the drop is needed


def scan_video(path, crop=None, angle=0.0, stop=None, progress=None, max_frames=None, picture=False):
    """One pass over the video, without any fit. For each frame looked at: the row of the lowest point of the drop.
    Returns a dict: idx (frame numbers), t (s), tip (rows, NaN when there is no drop or no light), boxes (left, right,
    lowest row of needle + drop, or None), scale (size here / size in the video), needle_w (px here), fps, n and, when
    asked for, picture: the darkest value of every pixel over the video, so all sizes of the drops are in one picture.
    Frames in which the light was blocked are not in it: one of them would make the whole picture black."""
    vr = VideoReader(path)
    try:
        step = max(1, int(math.ceil(vr.n / max_frames))) if max_frames else 1
        idx, tip, boxes, needle, i = [], [], [], None, 0
        pic, pic_light, levels, outside, scale = None, 0.0, [], [], 1.0
        while not (stop and stop()):
            if i % step:
                if not vr.cap.grab():
                    break
                i += 1
                continue
            ok, f = vr.cap.read()
            if not ok:
                break
            full = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
            if crop is not None:
                x1, y1, x2, y2 = crop
                full = turned(full[y1:y2, x1:x2], angle)
            scale = min(1.0, SCAN_W / float(full.shape[1]))
            f = full if scale == 1.0 else cv2.resize(full, (SCAN_W, max(2, int(round(full.shape[0] * scale)))), interpolation=cv2.INTER_AREA)
            a, box = np.nan, None
            # Half way between the drop and the background, not Otsu: the light is uneven, and Otsu would split the
            # background of a whole picture. A drop that is letting go (a pale double image at a long exposure) is
            # then not dark any more. A crop has less background, so its light level is read higher up.
            dark, light = np.percentile(f, 0.5), np.percentile(f, 75 if crop is None else 90)
            lit = light >= 0.75 * np.median(levels) if len(levels) >= 3 else True
            levels.append(light)
            m = (cv2.GaussianBlur(f, (3, 3), 0) < (dark + light) / 2).astype(np.uint8)
            out = 0.0
            if lit and light - dark >= 40:
                try:
                    if needle is None:
                        needle = find_needle(m)
                    filled = drop_component(m, *needle)
                    rows, cols = np.where(filled.any(axis=1))[0], np.where(filled.any(axis=0))[0]
                    a, box = float(rows[-1]), (int(cols[0]), int(cols[-1]), int(rows[-1]))
                    out = float(m.mean() - (m & filled).mean())              # dark, but not the needle or the drop
                    outside.append(out)
                except RuntimeError:
                    pass
            if picture and lit and out <= (np.median(outside) if outside else 0.0) + 0.03:
                if pic is None or light > 1.4 * pic_light:                   # the light was turned on or up: start again
                    pic, pic_light = full.copy(), light
                else:
                    np.minimum(pic, full, out=pic)
            idx.append(i); tip.append(a); boxes.append(box); i += 1
            if progress and len(idx) % 20 == 0:
                progress(min(1.0, i / max(1, vr.n)))
        return dict(idx=np.array(idx, int), t=np.array(idx, float) / vr.fps, tip=np.array(tip, float), boxes=boxes, scale=scale,
                    needle_w=None if needle is None else needle[1] - needle[0] + 1, picture=pic, fps=vr.fps, n=vr.n)
    finally:
        vr.close()


def crop_box(scan, shape):
    """The box (x1, y1, x2, y2; px of the video) around the largest drop, with white at the sides and below and a piece
    of needle above. None when no drop was seen. shape: of the pictures of the video."""
    bx = [b for b in scan["boxes"] if b is not None]
    if not bx or not scan["needle_w"]:
        return None
    k, h, w = scan["scale"], shape[0], shape[1]
    b = np.array(bx, float) / k
    x0, x1 = np.percentile(b[:, 0], 2), np.percentile(b[:, 1], 98)
    lowest, highest = np.percentile(b[:, 2], 98), np.percentile(b[:, 2], 2)     # large drop | bare needle or small drop
    pad = 0.3 * (x1 - x0) + 8
    top = max(0.0, highest - 5.0 * scan["needle_w"] / k)
    return int(max(0, x0 - pad)), int(top), int(min(w, x1 + pad)), int(min(h, lowest + pad))


def cut_drops(t, tip, min_range=4.0):
    """Where each drop starts and ends, from the row of its lowest point: the row goes down while the drop grows and
    jumps back up when it falls. Returns (drops, left_out). Drops: dicts with i0, i1 (first and last index), t0, t1 and
    fell (False: still hanging at the end of the video). The time a bare needle waits before a drop is not part of
    its life. Left out (counted): drops that end while they are still small, such as the last one of a video."""
    t, a = np.asarray(t, float), np.array(tip, float)
    ok = np.where(np.isfinite(a))[0]
    if len(ok) < 3:
        return [], 0
    a = a[ok[np.maximum(np.searchsorted(ok, np.arange(len(a)), side="right") - 1, 0)]]      # no drop seen: as before it
    lo, hi = np.percentile(a, 2), np.percentile(a, 98)
    rng = hi - lo
    if rng < min_range:                                                     # one drop that hangs still
        return [dict(i0=int(ok[0]), i1=int(ok[-1]), t0=float(t[ok[0]]), t1=float(t[ok[-1]]), fell=False)], 0
    falls = np.where(np.diff(a) < -0.3 * rng)[0]                            # the last frame of each drop
    segs = []
    for b, e, fell in zip(np.r_[0, falls + 1], np.r_[falls, len(a) - 1], [True] * len(falls) + [False]):
        if e - b < 2:                                                       # a stray frame while a drop falls
            continue
        s = a[b:e + 1]
        top = int(np.argmax(s))
        low = np.where(s[:top + 1] <= s[:top + 1].min() + 0.05 * rng)[0]    # the last moment before it grows
        i0 = b + int(low[-1])
        segs.append(dict(i0=int(i0), i1=int(e), t0=float(t[i0]), t1=float(t[e]), fell=bool(fell), size=float(s.max() - lo)))
    done = [d["size"] for d in segs if d["fell"]]
    need = 0.8 * np.median(done) if done else 0.5 * rng
    drops = [d for d in segs if d["size"] >= need and d["i1"] - d["i0"] >= 2]
    # a bare needle after the last drop is not a drop that was left out
    return drops, sum(1 for d in segs if d not in drops and d["size"] > 0.15 * rng)


LIFE = (0.75, 0.95)      # the part of a drop's life that counts: large, but not letting go yet


def life_frames(drop, t, life=LIFE):
    """The indices of the frames of a drop (from cut_drops) that count: at 75–95 % of its life, at least one."""
    k = np.arange(drop["i0"], drop["i1"] + 1)
    age = (np.asarray(t, float)[k] - drop["t0"]) / max(drop["t1"] - drop["t0"], 1e-9)
    use = k[(age >= life[0] - 1e-9) & (age <= life[1] + 1e-9)]
    return use if len(use) else k[[int(np.argmin(np.abs(age - sum(life) / 2)))]]


def drop_results(records, drops):
    """γ of each drop: the median of its frames that count. records: the fits (dicts with drop = number of the drop or
    None, ok, gamma, DE_mm, Bo). Returns (one dict for each drop with a good fit: drop, gamma, n, used = indices into
    records; totals). Totals: mean and sd between the drops with nd, and over all frames with n. The s.d. to report is
    the one between the drops: the frames of one drop are not separate measurements."""
    out = []
    for j, d in enumerate(drops):
        used = [i for i, r in enumerate(records) if r.get("drop") == j and r.get("ok") and np.isfinite(r["gamma"])]
        if used:
            med = lambda k: float(np.median([records[i][k] for i in used]))
            out.append(dict(drop=j, t0=d["t0"], t1=d["t1"], gamma=med("gamma"), DE_mm=med("DE_mm"), Bo=med("Bo"), n=len(used), used=used))
    g = np.array([d["gamma"] for d in out])
    f = np.array([records[i]["gamma"] for d in out for i in d["used"]])
    sd = lambda x: float(x.std(ddof=1)) if len(x) > 1 else float("nan")
    tot = dict(nd=len(g), mean=float(g.mean()) if len(g) else float("nan"), sd=sd(g),
               n=len(f), mean_frames=float(f.mean()) if len(f) else float("nan"), sd_frames=sd(f))
    return out, tot


def measure_drops(path, crop, od_mm=NEEDLE_OD_MM, drho=997.0, px_per_mm=None, angle=0.0, every=1, whole=False, stop=None,
                  progress=None):
    """Every drop of a video: find the drops (scan_video, cut_drops), then the Young–Laplace fit on the frames at
    75–95 % of each life. whole: also on the other frames (dynamic γ; slow), which are not in the result.
    Returns a dict: records (the fitted frames), drops, left_out, results and totals (drop_results), scan, length_mm
    (length of the drop below the needle in every frame scanned, or None), stopped."""
    say = progress or (lambda p: None)
    scan = scan_video(path, crop, angle, stop=stop, progress=lambda p: say(0.3 * p))
    drops, left_out = cut_drops(scan["t"], scan["tip"])
    want = {}
    for j, d in enumerate(drops):
        k = life_frames(d, scan["t"])
        k = k[::max(1, int(every))] if every > 1 else k
        want.update((int(scan["idx"][i]), j) for i in k)
    if whole:
        for i in scan["idx"][::max(1, int(every))]:
            want.setdefault(int(i), None)
    recs, ends, scales = [], [], []
    vr = VideoReader(path)
    try:
        x1, y1, x2, y2 = crop
        last, i = (max(want) if want else -1), 0
        while i <= last and not (stop and stop()):
            if i not in want:
                if not vr.cap.grab():
                    break
                i += 1
                continue
            okf, f = vr.cap.read()
            if not okf:
                break
            g = turned(cv2.cvtColor(f[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY), angle)
            rec = dict(frame=i, t=i / vr.fps, drop=want[i], ok=False, gamma=float("nan"), Bo=float("nan"),
                       rms_px=float("nan"), DE_mm=float("nan"), note="")
            try:
                res, prof = analyse_image(g, od_mm, drho, px_per_mm=px_per_mm)
                good = bool(res["rms_px"] < 1.5)
                rec.update(ok=good, gamma=float(res["gamma_fit"]), Bo=float(res["Bo"]), rms_px=float(res["rms_px"]),
                           DE_mm=float(res["DE_mm"]), note="" if good else "poor fit")
                if good:
                    ends.append(prof["y_tip"]); scales.append(prof["px_per_mm"])
            except Exception as e:
                rec["note"] = str(e)[:60]
            recs.append(rec); i += 1
            say(0.3 + 0.7 * len(recs) / max(1, len(want)))
    finally:
        vr.close()
    results, totals = drop_results(recs, drops)
    for r in results:
        for i in r["used"]:
            recs[i].update(used=True, note="drop %d: in the result" % (r["drop"] + 1))
    length = None
    if ends:
        length = np.maximum(0.0, (scan["tip"] / scan["scale"] - np.median(ends)) / np.median(scales))
    return dict(records=recs, drops=drops, left_out=left_out, results=results, totals=totals, scan=scan, length_mm=length,
                stopped=bool(stop and stop()))


def best_frame(path, od_mm=NEEDLE_OD_MM, stop=None, max_frames=900, scan=None):
    """The frame to measure in a video of hanging drops, found without help: the largest drop, late in its life
    (90 % of the time to detach) but not at the moment it lets go. Returns the frame number, or None when no frame
    can be fitted (not a pendant drop, or no needle in the picture). scan: from scan_video, when it is there already."""
    if scan is None:
        scan = scan_video(path, stop=stop, max_frames=max_frames)
    idx, apex, boxes = scan["idx"], scan["tip"], scan["boxes"]
    if (stop and stop()) or not np.isfinite(apex).any():
        return None
    vr = VideoReader(path)
    try:
        lo, hi = np.nanpercentile(apex, 2), np.nanpercentile(apex, 98)
        falls = np.where(np.diff(apex) < -0.3 * max(hi - lo, 4.0))[0]       # the last frame of each drop
        cand = []
        for a, b in zip(np.r_[-1, falls[:-1]], falls):                       # 90 % of each drop's life ...
            k = min(int(round(a + 1 + 0.9 * (b - a - 1))), int(b) - 1)       # ... never the frame where it lets go
            if b - a >= 4 and np.isfinite(apex[k]):
                cand.append((-apex[k], k))
        cand = [k for _a, k in sorted(cand)][:5]                             # the largest ones
        rest = np.arange(falls[-1] + 1 if len(falls) else 0, len(apex))      # after the last fall, or only one drop
        rest = rest[np.isfinite(apex[rest])]
        if len(rest) and (not cand or apex[rest].max() > apex[cand].max() + 1):
            big = rest[apex[rest] >= apex[rest].max() - max(1.0, 0.03 * (hi - lo))]
            cand.append(int(big[len(big) // 2]))                             # the middle of the time it is largest
        good = []
        for k in cand:
            if stop and stop():
                return None
            try:
                g = vr.frame(int(idx[k]))
                x0, x1, y1 = (v / scan["scale"] for v in boxes[k])           # the drop and its needle only
                pad = 0.25 * (x1 - x0) + 8
                r = analyse_image(g[:int(y1 + pad), max(0, int(x0 - pad)):int(x1 + pad)], od_mm)[0]
            except Exception:
                continue
            if r["rms_px"] < 1.5:
                good.append((r["gamma_fit"], int(idx[k])))
        if good:                                                             # the drop most like the others
            mid = float(np.median([g for g, _k in good]))
            return min(good, key=lambda g: abs(g[0] - mid))[1]
        return None
    finally:
        vr.close()


def pick(cycles, max_cycles):
    if max_cycles <= 0 or len(cycles) <= max_cycles:
        return cycles
    idx = np.linspace(0, len(cycles) - 1, max_cycles).round().astype(int)
    return [cycles[i] for i in idx]


def batch_video(path, od_mm=1.239, drho=997.0, frac=0.8, max_cycles=8, crop=None, progress=None, log=None,
                label=None, conc=float("nan"), px_per_mm=None, stop=None):
    """Detect every drop in the video, fit the frame at `frac` of each selected cycle.
    Returns (records, cycle_info)."""
    label = label or path
    cinfo = detect_cycles(path, crop=crop, progress=(lambda p: progress(0.5 * p)) if progress else None, stop=stop)
    cyc = cinfo["cycles"]
    if log:
        log("%s: %d frames, %d drops detected" % (label, cinfo["n"], len(cyc)))
    sel = pick(cyc, max_cycles)
    vr = VideoReader(path)
    recs = []
    for ci, (c0, c1) in enumerate(sel):
        if stop and stop():
            break
        t = c0 + frac * (c1 - c0)
        try:
            g = vr.frame(int(round(t * vr.fps)))
            if crop is not None:
                x1, y1, x2, y2 = crop
                g = g[y1:y2, x1:x2]
            res, prof = analyse_image(g, od_mm, drho, px_per_mm)
        except Exception as e:
            if log:
                log("  drop %d at %.2f s: %s" % (ci, t, e))
            continue
        rec = dict(label=label, video=path, conc_mM=conc, cycle_i=ci, n_cycles=len(cyc), t0=c0, t1=c1,
                   cycle_s=c1 - c0, frac=frac, age_s=frac * (c1 - c0), t=t)
        rec.update({k: float(v) for k, v in res.items() if isinstance(v, (int, float, np.floating, np.integer))})
        recs.append(rec)
        if progress:
            progress(0.5 + 0.5 * (ci + 1) / max(1, len(sel)))
    vr.close()
    if log and recs:
        g = [r["gamma_fit"] for r in recs if r["rms_px"] < 1.5]
        if g:
            log("  -> %s: n = %d, gamma = %.2f +/- %.2f mN/m" % (label, len(g), np.mean(g), np.std(g, ddof=1) if len(g) > 1 else 0))
    return recs, cinfo


# ----------------------------------------------------------------------------- isotherm analysis
def gibbs(slope_mN_per_ln, T=298.15, n=2):
    """Surface excess (umol/m2) and area per molecule (nm2) from dgamma/dln c (mN/m)."""
    Gmax = -slope_mN_per_ln * 1e-3 / (n * R_GAS * T)
    return Gmax * 1e6, 1 / (N_A * Gmax) * 1e18 if Gmax > 0 else float("nan")


def two_line_cmc(conc, gamma, split=None, T=298.15, n=2, exclude=0.10, min_pts=3):
    """CMC from two straight lines in ln c with free slopes, joined at the break:
        gamma = g_cmc + b1 (ln c - ln cmc)  below the CMC,   gamma = g_cmc + b2 (ln c - ln cmc)  above it.
    The isotherm bends close to the CMC, so the points within `exclude` x CMC of the break are not fitted;
    the break is searched again without them until the set of fitted points is stable.
    If `split` is given the break is fixed at that concentration.
    Keys: cmc, slope, slope_sd, intercept (line below), slope2, intercept2 (line above), plateau (= gamma at the CMC),
    plateau_sd (scatter of the points above the CMC about their line), Gmax, Amin, n_lo, n_hi, c_lo_end, c_hi_start, rms."""
    c = np.asarray(conc, float); g = np.asarray(gamma, float)
    ok = np.isfinite(c) & np.isfinite(g) & (c > 0)
    c, g = c[ok], g[ok]
    order = np.argsort(c); c, g = c[order], g[order]
    if len(np.unique(c)) < 5:
        raise ValueError("need at least 5 concentrations")
    x = np.log(c)
    if len(c) < 2 * min_pts:
        min_pts = 2
    grid = [math.log(split)] if split is not None else np.linspace(x[min_pts - 1], x[-min_pts], 240)

    def fit(mask):
        best = None
        for xc in grid:
            if (mask & (x < xc)).sum() < 2 or (mask & (x > xc)).sum() < 2:
                continue
            A = np.column_stack([np.ones(mask.sum()), np.minimum(x[mask] - xc, 0.0), np.maximum(x[mask] - xc, 0.0)])
            coef, *_ = np.linalg.lstsq(A, g[mask], rcond=None)
            ss = float(np.sum((g[mask] - A @ coef) ** 2))
            if best is None or ss < best[0]:
                best = (ss, float(xc), coef, A)
        return best

    mask = np.ones(len(c), bool); best = fit(mask)
    if best is None:
        raise ValueError("no valid break")
    seen = []
    for _ in range(12):
        cmc = math.exp(best[1]); w = exclude
        while True:
            lo = c <= (1 - w) * cmc; hi = c >= (1 + w) * cmc
            if (lo.sum() >= min_pts and hi.sum() >= min_pts) or w <= 0.021:
                break
            w -= 0.02
        new = lo | hi
        if lo.sum() < 2 or hi.sum() < 2 or any((new == m).all() for m in seen):
            break
        nb = fit(new)
        if nb is None:
            break
        seen.append(new); mask = new; best = nb
    ss, xc, (p, b1, b2), A = best
    lo = mask & (x < xc); hi = mask & (x > xc); dof = max(1, int(mask.sum()) - 4)
    try:
        s_b = math.sqrt(ss / dof * np.linalg.inv(A.T @ A)[1, 1])
    except Exception:
        s_b = float("nan")
    r_hi = g[hi] - (p + b2 * (x[hi] - xc))
    Gmax, Amin = gibbs(b1, T, n)
    return dict(split=float(math.exp(xc)), cmc=float(math.exp(xc)) if b1 < 0 else float("nan"), slope=float(b1), slope_sd=float(s_b),
                intercept=float(p - b1 * xc), slope2=float(b2), intercept2=float(p - b2 * xc), plateau=float(p),
                plateau_sd=float(math.sqrt(np.sum(r_hi ** 2) / max(1, hi.sum() - 1))), Gmax=Gmax, Amin=Amin,
                n_lo=int(lo.sum()), n_hi=int(hi.sum()), c_lo_end=float(c[lo].max()), c_hi_start=float(c[hi].min()),
                rms=float(math.sqrt(ss / mask.sum())), exclude=float(w), ss=ss, gamma0=None)


def keep_mask(g, mad_k=3.0, floor=1.0, max_frac=0.4):
    """True for the drops that are kept. A drop is an outlier when it is farther from the median than
    max(mad_k robust s.d., floor mN/m); nothing is rejected for fewer than four drops or when more than
    max_frac of the drops would go (then the video is bimodal and needs a look, not a filter)."""
    g = np.asarray(g, float); keep = np.ones(len(g), bool)
    if not mad_k or len(g) < 4:
        return keep
    med = np.median(g); mad = 1.4826 * np.median(np.abs(g - med))
    out = np.abs(g - med) > max(mad_k * mad, floor)
    return keep if out.sum() > max_frac * len(g) else ~out


def summarise(records, rms_max=1.5, mad_k=None):
    """Per-label mean/sd of gamma_fit.
    Filters: fit residual (rms_px <= rms_max) and, when mad_k is given and at least four drops remain,
    outliers farther than mad_k robust standard deviations (1.4826 MAD) from the median of that video.
    Also returns the time of the representative drop (the one closest to the mean after filtering)."""
    out = {}
    for r in records:
        if r.get("rms_px", 0) > rms_max:
            continue
        out.setdefault(r["label"], dict(conc_mM=r["conc_mM"], g=[], de=[], S=[], t=[]))
        d = out[r["label"]]
        d["g"].append(r["gamma_fit"]); d["de"].append(r["DE_mm"]); d["S"].append(r["S"]); d["t"].append(r.get("t", float("nan")))
    rows = []
    for lab, d in out.items():
        g = np.array(d["g"]); keep = keep_mask(g, mad_k)
        gk = g[keep]
        i_rep = int(np.argmin(np.abs(gk - gk.mean())))
        rows.append(dict(label=lab, conc_mM=d["conc_mM"], n=int(keep.sum()), n_rejected=int((~keep).sum()), gamma=float(gk.mean()),
                         sd=float(gk.std(ddof=1)) if len(gk) > 1 else 0.0, DE_mm=float(np.mean(np.array(d["de"])[keep])),
                         S=float(np.nanmean(np.array(d["S"])[keep])), t_representative=float(np.array(d["t"])[keep][i_rep])))
    return rows


# ----------------------------------------------------------------------------- rendering, quality checks, synthetic drops
def render_overlay(gray, prof, res, pad=0.25):
    """BGR image cropped around the drop: contour (green; orange where the fit left it out), fitted
    Young-Laplace profile (red), DE and DS."""
    bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    ov = overlay_points(prof, res)
    n = len(ov["edges"]) // 2
    for seg in (ov["edges"][:n], ov["edges"][n:]):
        pts = np.array([[int(round(x)), int(round(y))] for x, y in seg], np.int32).reshape(-1, 1, 2)
        cv2.polylines(bgr, [pts], False, (0, 200, 0), 2)
    for seg in ov["skipped"]:
        cv2.polylines(bgr, [np.array(seg).round().astype(np.int32).reshape(-1, 1, 2)], False, (0, 150, 255), 4)
    pts = np.array([[int(round(x)), int(round(y))] for x, y in ov["fit"]], np.int32).reshape(-1, 1, 2)
    cv2.polylines(bgr, [pts], False, (0, 0, 255), 2)
    x1, y1, x2, y2 = [int(round(v)) for v in ov["de"]]; cv2.line(bgr, (x1, y1), (x2, y2), (60, 20, 255), 2)
    if ov["ds"]:
        x1, y1, x2, y2 = [int(round(v)) for v in ov["ds"]]; cv2.line(bgr, (x1, y1), (x2, y2), (0, 110, 255), 2)
    de = res["DE_px"]; cx = res["axis_px"]
    xa = int(max(0, cx - (0.5 + pad) * de)); xb = int(min(gray.shape[1], cx + (0.5 + pad) * de))
    ya = int(max(0, prof["y_tip"] - 0.6 * de)); yb = int(min(gray.shape[0], prof["y_apex"] + pad * de))
    return bgr[ya:yb, xa:xb]


def isotherm_warnings(conc, gamma, fit=None):
    """Plain-language warnings for the failure modes seen in student data. Returns a list of strings."""
    c = np.asarray(conc, float); g = np.asarray(gamma, float); w = []
    ok = np.isfinite(c) & np.isfinite(g) & (c > 0); c, g = c[ok], g[ok]
    if len(c) >= 5:
        rho = np.corrcoef(np.argsort(np.argsort(c)), np.argsort(np.argsort(g)))[0, 1]
        if rho > 0.3:
            w.append("Surface tension rises with concentration: the concentrations are probably listed in the wrong order.")
    if fit:
        if not (30.0 <= fit["plateau"] <= 46.0):
            w.append("Surface tension at the CMC (%.1f mN/m) is outside 30-46 mN/m: check the scale (needle outer diameter, needle fully in the image)." % fit["plateau"])
        if abs(fit["slope"]) > 30.0:
            w.append("Slope %.1f mN/m per ln c is steeper than the Gibbs bound (about 30): check the concentrations of the dilution series." % fit["slope"])
        if fit["n_lo"] < 4:
            w.append("Only %d points below the CMC: add lower concentrations for a reliable slope and surface excess." % fit["n_lo"])
        if fit["plateau_sd"] > 2.0:
            w.append("The points above the CMC scatter by %.1f mN/m: use slower drops (3-5 s per drop) and frames at 80 %% of the drop time." % fit["plateau_sd"])
        if not (c.min() < fit["cmc"] < c.max()):
            w.append("The fitted CMC (%.2f mM) lies outside the measured range." % fit["cmc"])
    return w


def synthetic_drop_image(gamma=72.0, bo=0.30, od_mm=1.239, px_per_mm=200.0, drho=997.0, blur=1.2, noise=2.0, seed=0, ss=4):
    """Rasterised pendant drop (dark on bright) on a blunt needle, from the Bashforth-Adams profile.
    Returns (gray uint8 image, true values dict). Used for regression tests and for teaching."""
    R0 = math.sqrt(bo * gamma * 1e-3 / (drho * G)) * 1e3            # mm
    xz, zz = ba_profile(bo)                                            # units of R0, z up from the apex
    r_n = (od_mm / 2) / R0
    dx = np.diff(xz)
    i_eq = int(np.argmax(dx < 0))                                      # first equator (the integration continues past the neck)
    rest = np.diff(xz[i_eq:]) > 0
    i_neck = i_eq + (int(np.argmax(rest)) if rest.any() else len(rest))
    up = np.where(xz[i_eq:i_neck + 1] <= r_n)[0]
    if len(up) == 0:
        raise ValueError("this Bond number does not neck down to the needle radius; choose a smaller Bo")
    i_at = i_eq + int(up[0])
    x = xz[:i_at + 1] * R0 * px_per_mm; z = zz[:i_at + 1] * R0 * px_per_mm      # pixels
    H = int(z.max() + 2.2 * od_mm * px_per_mm + 0.5 * od_mm * px_per_mm); W = int(2 * x.max() + 1.6 * od_mm * px_per_mm)
    cx = W / 2.0; y_apex = H - 0.25 * od_mm * px_per_mm
    big = np.full((H * ss, W * ss), 0, np.uint8)
    left = [((cx - a) * ss, (y_apex - b) * ss) for a, b in zip(x, z)]; right = [((cx + a) * ss, (y_apex - b) * ss) for a, b in zip(x[::-1], z[::-1])]
    y_att = y_apex - z[-1]; rn = od_mm / 2 * px_per_mm
    poly = left + [((cx - rn) * ss, y_att * ss), ((cx - rn) * ss, 0), ((cx + rn) * ss, 0), ((cx + rn) * ss, y_att * ss)] + right
    cv2.fillPoly(big, [np.array(poly, np.float32).round().astype(np.int32)], 255)
    small = cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    img = 205.0 - 175.0 * small
    if blur > 0:
        img = cv2.GaussianBlur(img, (0, 0), blur)
    if noise > 0:
        img = img + np.random.default_rng(seed).normal(0, noise, img.shape)
    DE = 2 * x.max() / px_per_mm
    return np.clip(img, 0, 255).astype(np.uint8), dict(gamma=gamma, Bo=bo, R0_mm=R0, DE_mm=DE, px_per_mm=px_per_mm)
