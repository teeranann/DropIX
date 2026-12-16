"""
dropix_ca.py — sessile-drop contact angle engine for DropIX (no GUI: numpy + OpenCV)

The drop is dark on a bright background (back light) and stands on the sample surface (dark, at the bottom of the
picture). Everything is found automatically, so a whole video can be measured frame by frame:

1. Baseline: the sample surface as a straight line (it may be tilted by a degree or two). Each column is followed up
   from the bottom while it stays dark; where it turns bright is the surface (sub-pixel). Under the drop the dark goes
   on up into the drop, so those columns are far above the line and are left out (the line is fitted again and again
   to the columns close to it).
2. The picture is turned so that the baseline is level (it is turned back for drawing).
3. The drop: the largest dark shape that stands on the first clean row above the baseline. Each row is filled between
   its outermost dark pixels, so a bright reflection inside the drop does not cut the outline; dark runs touching the
   picture edge (shadows, the sample) are not part of it.
4. Feet (rows that spread out sideways at the contact line: blur, dirt) and the needle (a run of rows of constant
   width at the top) are cut off.
5. Edge points, sub-pixel: where the intensity crosses the threshold between a dark drop pixel and its bright
   neighbour, along the rows (the sides) AND along the columns (the top). Steep and flat drops both get dense points.
6. Fit and angle at the baseline, through the liquid:
     Parabola  quadratic in a local frame along the edge near each contact point (frame axis = chord of the
               local edge, so it works for 5 degrees and for 170 degrees alike), slope where it meets the baseline
     Robust    the same with a cubic over a longer piece of edge, Tukey-weighted (dirt and specks get no weight)
     Ellipse   direct least-squares ellipse (Fitzgibbon) through all edge points, outliers removed, slope where it
               crosses the baseline
     Circle    spherical cap (least-squares circle) through all edge points
     Height-width  spherical cap from height h and base width w: theta = 2 atan(2h / w)

Why not y(x) through the top edge (CASTA v1, the program before DropIX, Parabola/Robust): a polynomial y(x) cannot turn vertical, so above
~40 degrees it reads too low (90 degrees came out as 65) and above 90 degrees the side under the bulge is not seen.

Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropIX).
"""
import math
import time

import cv2
import numpy as np

METHODS = ("Young-Laplace", "Young-Laplace L/R", "Parabola", "Polynomial", "Robust", "Conic L/R", "Ellipse", "Circle",
           "Height-width")
# what each fit is, for the window and the README (Kruss DSA4 names in brackets)
METHOD_INFO = {
    "Young-Laplace": "Fits the whole outline to the Young–Laplace equation, gravity included. Most accurate for "
                     "any drop size. Recommended. [DSA4: Young-Laplace]",
    "Young-Laplace L/R": "Young–Laplace on the left and the right half apart. For drops that are not symmetric: "
                         "tilted stage, advancing / receding.",
    "Parabola": "A parabola along the edge near each contact point, left and right apart. [DSA4: Tangent]",
    "Polynomial": "A cubic along a longer piece of edge near each contact point, stray points count less. "
                  "[DSA4: Tangent-2]",
    "Robust": "Like Parabola, but stray edge points count less (Tukey weights).",
    "Conic L/R": "An ellipse fitted to each half of the outline on its own. [DSA4: Tangent-1]",
    "Ellipse": "One ellipse through the whole outline. Reads low on big, flattened drops. [DSA4: Ellipse]",
    "Circle": "A spherical cap, no gravity. Small drops only. [DSA4: Circle]",
    "Height-width": "θ from the height and base width of a spherical cap. Small drops only. [DSA4: Height-width]",
}
POLY_SPAN = 0.2         # Polynomial: piece of edge used, as a fraction of the drop size (tested 0.12-0.3)
LOCAL_METHODS = ("Parabola", "Robust", "Polynomial", "Height-width")
EXCLUDE_PX = 2.0          # edge points this close to the baseline are not fitted (blur of the contact line)
MIN_AREA_PX = 300         # a drop smaller than this (in the picture) is taken for a speck
MIN_DARKNESS = 0.8        # 1 = as dark as the sample, 0 = background: back-lit drops 0.97-1.05, a grey scratch 0.69


# ---------------------------------------------------------------------------------------------------- helpers
def to_gray(img):
    if img is None:
        return None
    if img.ndim == 3:
        return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY if img.shape[2] == 3 else cv2.COLOR_BGRA2GRAY)
    return img


def otsu(gray):
    g = gray if gray.dtype == np.uint8 else np.clip(gray, 0, 255).astype(np.uint8)
    return float(cv2.threshold(g.reshape(1, -1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[0]) + 0.5


def baseline_from_points(p1, p2, width):
    """Two points (x, y) on the sample surface -> (y at x = width / 2, slope dy/dx)."""
    (x1, y1), (x2, y2) = p1, p2
    if abs(x2 - x1) < 1e-9:
        raise ValueError("the two baseline points must not be above each other")
    m = (y2 - y1) / (x2 - x1)
    return y1 + m * (width / 2.0 - x1), m


def baseline_line(baseline, width):
    """(y_mid, slope) -> (m, c) of y = m x + c."""
    y_mid, m = baseline
    return m, y_mid - m * width / 2.0


# ---------------------------------------------------------------------------------------------------- baseline
def find_surface(gray):
    """The sample surface as a straight line: (y at the middle of the picture, slope dy/dx), or None."""
    gray = to_gray(gray)
    h, w = gray.shape
    a = gray.astype(np.float32)
    thr = otsu(gray)
    dark = a < thr
    bottom = dark[h - 1]
    if bottom.mean() < 0.5:
        return None                               # no dark sample at the bottom of the picture
    rev = ~dark[::-1]
    first = np.argmax(rev, axis=0)                # rows from the bottom to the first bright pixel
    has = rev.any(axis=0) & bottom
    xs = np.flatnonzero(has)
    if len(xs) < w * 0.2:
        return None
    yi = h - 1 - first[xs]                        # last bright row above the sample

    def sub(yi):
        v0, v1 = a[yi, xs], a[np.minimum(yi + 1, h - 1), xs]
        t = np.where(v0 != v1, (v0 - thr) / np.where(v0 != v1, v0 - v1, 1), 0.5)
        return yi + np.clip(t, 0, 1)

    def line(ys):
        keep = ys >= np.percentile(ys, 30)        # start with the lower part: the drop and dirt stick up
        fit = None
        for _ in range(10):
            if keep.sum() < max(20, 0.15 * len(xs)):
                return None, keep
            fit = np.polyfit(xs[keep], ys[keep], 1)
            res = ys - np.polyval(fit, xs)
            mad = float(np.median(np.abs(res[keep]))) or 0.5
            new = (res > -max(2.0, 3 * mad)) & (res < max(3.0, 4 * mad))
            if np.array_equal(new, keep):
                break
            keep = new
        return fit, keep

    ys = sub(yi)
    fit, keep = line(ys)
    if fit is None:
        return None
    # a bright stripe inside the sample (a glass slide on a dark holder, a polished edge): the line found from below
    # is the stripe and the sample goes on, dark, a little higher up. Where most of the line has a short bright gap
    # and then a dark band above it, the surface is the top of that band.
    gap_max, band_min = max(8, int(0.12 * h)), 4
    up = yi.copy()
    moved = np.zeros(len(xs), bool)
    for j in range(len(xs)):
        col = dark[:, xs[j]]
        y = int(yi[j])
        for _ in range(4):                        # there may be more than one stripe
            g, y1 = 0, y
            while y1 >= 0 and not col[y1] and g <= gap_max:
                y1 -= 1
                g += 1
            if y1 < band_min or g > gap_max or not col[y1 - band_min + 1:y1 + 1].all():
                break
            while y1 >= 0 and col[y1]:
                y1 -= 1
            if y1 < 0:
                break
            y = y1
        if y != yi[j]:
            up[j], moved[j] = y, True
    if moved[keep].sum() >= 0.6 * keep.sum():
        fit2, keep2 = line(sub(up))
        if fit2 is not None:
            fit, keep = fit2, keep2
    slope, y_mid = float(fit[0]), float(np.polyval(fit, w / 2.0))
    if abs(slope) > 0.15 or not 0 < y_mid < h:
        return None
    return y_mid, slope


def find_surface_frames(frames):
    """One baseline for a whole video: the median of find_surface over several frames (the sample does not move)."""
    got = [s for s in (find_surface(f) for f in frames) if s is not None]
    if not got:
        return None
    a = np.array(got)
    return float(np.median(a[:, 0])), float(np.median(a[:, 1]))


# ---------------------------------------------------------------------------------------------------- level
class _Frame:
    """Turns the picture by -atan(slope) about (w/2, y_mid): the baseline becomes the row y_mid."""

    def __init__(self, shape, baseline):
        h, w = shape[:2]
        self.px, self.py = w / 2.0, float(baseline[0])
        self.slope = float(baseline[1])
        a = math.atan(self.slope)
        self.c, self.s = math.cos(a), math.sin(a)
        self.level = abs(self.slope) > 1e-4

    def level_image(self, gray):
        if not self.level:
            return gray
        c, s, px, py = self.c, self.s, self.px, self.py
        # output(x, y) = input(px + c dx - s dy, py + s dx + c dy)
        M = np.array([[c, -s, px - c * px + s * py], [s, c, py - s * px - c * py]], dtype=np.float64)
        return cv2.warpAffine(gray, M, (gray.shape[1], gray.shape[0]), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_REPLICATE)

    def to_image(self, pts):
        pts = np.asarray(pts, dtype=np.float64).reshape(-1, 2)
        if not self.level or len(pts) == 0:
            return pts
        dx, dy = pts[:, 0] - self.px, pts[:, 1] - self.py
        return np.column_stack([self.px + self.c * dx - self.s * dy, self.py + self.s * dx + self.c * dy])

    def to_level(self, pts):
        pts = np.asarray(pts, dtype=np.float64).reshape(-1, 2)
        if not self.level or len(pts) == 0:
            return pts
        dx, dy = pts[:, 0] - self.px, pts[:, 1] - self.py
        return np.column_stack([self.px + self.c * dx + self.s * dy, self.py - self.s * dx + self.c * dy])

    def vec_to_image(self, v):
        return self.c * v[0] - self.s * v[1], self.s * v[0] + self.c * v[1]


# ---------------------------------------------------------------------------------------------------- outline
def _row_runs(row):
    d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
    return np.flatnonzero(d == 1), np.flatnonzero(d == -1)


def _feet(xl, xr, ys):
    """Rows to drop at the bottom: where the drop meets the sample the outline often spreads out sideways for a few
    rows (blur of the contact line, dirt). Those rows stick out of the curve the rows above follow."""
    n = len(xl)
    if n < 24:
        return 0
    worst = 0
    for xs, out in ((xl, -1.0), (xr, 1.0)):
        ref_x, ref_y = xs[6:min(n, 26)], ys[6:min(n, 26)]
        if len(ref_x) < 8:
            continue
        coef = np.polyfit(ref_y, ref_x, 2)
        slope = abs(np.polyval(np.polyder(coef), ref_y[0]))
        if slope > 1.0:
            continue                            # flat edge (low angle): it spreads out by itself near the bottom
        lim = 2.0 + 0.5 * slope
        k = 0
        for i in range(min(6, max(3, n // 10))):
            if out * (xs[i] - np.polyval(coef, ys[i])) > lim:
                k = i + 1
        worst = max(worst, k)
    return worst


def trace(gray, base_y, x_hint=None, thr=None, min_width=6):
    """The drop outline in a picture whose baseline is the row base_y (level).

    Returns a dict: rows (y, xl, xr sub-pixel per row from the bottom up), pts (all sub-pixel edge points, (x, y)),
    side (0 left / 1 right for each point), thr, x_axis, message ('' if found)."""
    g = gray.astype(np.float32)
    h, w = g.shape
    yb = int(round(base_y))
    out = dict(rows=None, pts=None, side=None, thr=0.0, x_axis=float("nan"), message="")
    if not 5 < yb <= h:
        out["message"] = "Baseline is outside the picture"
        return out
    region = gray[:yb]
    if thr is None:
        thr = otsu(region)
    out["thr"] = thr
    dark = g[:yb] < thr
    # dark runs that touch the left or right picture edge are not the drop
    touch = np.cumprod(dark, axis=1, dtype=np.uint8).astype(bool)
    touch |= np.cumprod(dark[:, ::-1], axis=1, dtype=np.uint8)[:, ::-1].astype(bool)
    dark &= ~touch
    # the first clean row above the baseline (rows dark from edge to edge are the sample surface or its blur)
    y0, edge_rows = None, 0
    for y in range(yb - 1, max(yb - 30, 0), -1):
        st, en = _row_runs(dark[y])
        if len(st) and (en - st).max() >= min_width:
            y0 = y
            break
        if touch[y].any():
            edge_rows += 1
    if y0 is None:
        out["message"] = "Drop touches the picture edge" if edge_rows else "No drop on the baseline"
        return out
    n_lab, lab, stats, _ = cv2.connectedComponentsWithStats(dark[:y0 + 1].astype(np.uint8), connectivity=8)
    st, en = _row_runs(dark[y0])
    ok = (en - st) >= min_width
    cand = {}
    for a, b in zip(st[ok], en[ok]):
        cand.setdefault(int(lab[y0, a]), []).append((a, b))
    areas = {L: int(stats[L, cv2.CC_STAT_AREA]) for L in cand}
    if x_hint is not None:
        # follow the drop of the previous frame, but only while it is still a drop-sized shape (a speck or scratch
        # found before the drop landed must not keep the tracker)
        big = max(areas.values())
        near = {L: min(0 if a - 3 <= x_hint < b + 3 else min(abs(x_hint - a), abs(x_hint - b)) for a, b in cand[L])
                for L in cand if areas[L] >= 0.3 * big}
        L = min(near, key=lambda k: (near[k], -areas[k]))
    else:
        L = max(areas, key=areas.get)
    comp = lab == L
    comp = _drop_core(g[:y0 + 1], comp)
    has = comp.any(axis=1)
    ys = []
    for y in range(y0, -1, -1):                        # rows from y0 upwards while the shape goes on
        if not has[y]:
            break
        ys.append(y)
    ys = np.array(ys)
    sub = comp[ys]
    xl_i = np.argmax(sub, axis=1)
    xr_i = w - np.argmax(sub[:, ::-1], axis=1)                  # exclusive
    # the needle, only at the top: from the top down the width stays the same (it hangs in the drop)
    widths = xr_i - xl_i
    n = len(widths)
    top = n
    if n >= 5:
        wmax = widths.max()
        run = 0
        for i in range(n - 1, 0, -1):
            if abs(int(widths[i]) - int(widths[i - 1])) <= 1 and widths[i] < 0.6 * wmax:
                run += 1
            else:
                break
        if run >= 8:
            top = n - run - 1
    ys, xl_i, xr_i = ys[:top], xl_i[:top], xr_i[:top]
    if len(ys) < 3:
        out["message"] = "Drop outline too small"
        return out
    # dirt or a fibre on the sample that touches the foot of the drop: going out from the top of the drop the
    # height of the outline only falls; where it rises again (a valley) another object begins -> cut it off.
    # (heights from the raw shape: filling the rows first would bridge the gap between the drop and the dirt)
    y_top, y_bot = int(ys[-1]), int(ys[0])
    shape = comp[y_top:y_bot + 1].copy()
    cols = np.flatnonzero(shape.any(axis=0))
    if len(cols) >= 10:
        hgt = np.zeros(w, dtype=np.float32)
        hgt[cols] = (y_bot + 1) - (np.argmax(shape[:, cols], axis=0) + y_top)
        hs = cv2.medianBlur(hgt.reshape(1, -1), 5).ravel()
        cl, cr, xa = _drop_hump(hs, int(cols[0]), int(cols[-1]), x_hint)
        if cl > cols[0] or cr < cols[-1]:
            shape[:, :cl] = False
            shape[:, cr + 1:] = False
            n4, lab4 = cv2.connectedComponents(shape.astype(np.uint8), connectivity=8)
            if n4 > 2:                                   # keep the drop (it holds the highest column)
                top_y = int(np.argmax(shape[:, xa]))
                shape = lab4 == lab4[top_y, xa]
            keep_rows = shape.any(axis=1)[ys - y_top]
            ys = ys[keep_rows]
            row = shape[ys - y_top]
            xl_i = np.argmax(row, axis=1)
            xr_i = w - np.argmax(row[:, ::-1], axis=1)
    # solid drop: each row filled between its outer edges (a bright reflection inside does not cut the outline)
    solid = np.zeros((y_bot - y_top + 1, w), dtype=bool)
    for y, a, b in zip(ys, xl_i, xr_i):
        solid[y - y_top, a:b] = True
    if len(ys) < 3:
        out["message"] = "Drop outline too small"
        return out
    # sub-pixel row edges; then the feet at the bottom (contact line blur, fibres, dirt)
    xl_s, xr_s = _edges_rows(g, ys, xl_i, xr_i, thr)
    k = _feet(xl_s, xr_s, ys.astype(np.float64))
    if k:
        solid[ys[:k] - y_top] = False
        ys, xl_i, xr_i, xl_s, xr_s = ys[k:], xl_i[k:], xr_i[k:], xl_s[k:], xr_s[k:]
    if len(ys) < 4 or int(solid.sum()) < 80:
        out["message"] = "Drop outline too small"
        return out
    # edge points along the columns (the top surface), sub-pixel
    y_bot = int(ys[0])
    cx = np.flatnonzero(solid.any(axis=0))
    ct = np.argmax(solid[:, cx], axis=0) + y_top            # top solid pixel per column
    okc = ct >= 1
    cx, ct = cx[okc], ct[okc]
    va, vb = g[ct - 1, cx], g[ct, cx]
    okc = (va >= thr) & (vb < thr)
    cx, ct, va, vb = cx[okc], ct[okc], va[okc], vb[okc]
    cy = (ct - 1) + (va - thr) / np.where(va != vb, va - vb, 1.0)
    # row edge points: only where the outer neighbour is bright (else it is an artificial cut)
    okl = np.isfinite(xl_s)
    okr = np.isfinite(xr_s)
    x_axis = float(np.median((xl_s[okl & okr] + xr_s[okl & okr]) / 2)) if (okl & okr).any() else float(np.mean(cx))
    p_rows_l = np.column_stack([xl_s[okl], ys[okl]])
    p_rows_r = np.column_stack([xr_s[okr], ys[okr]])
    p_cols = np.column_stack([cx.astype(np.float64), cy])
    pts = np.vstack([p_rows_l, p_rows_r, p_cols])
    side = np.concatenate([np.zeros(len(p_rows_l)), np.ones(len(p_rows_r)), (p_cols[:, 0] > x_axis).astype(float)])
    # how dark the shape is, between the background (0) and the sample (1): a back-lit drop is about as dark as the
    # sample; a scratch, thin film or shadow is grey
    inside = g[y_top:y_bot + 1][solid[:y_bot - y_top + 1]]
    below = g[min(h - 1, yb + 3):min(h, yb + 15)]
    sample = float(np.median(below)) if below.size else float(np.percentile(g, 2))
    bg = float(np.percentile(g[:yb], 95))
    dark = (bg - float(np.percentile(inside, 20))) / max(1.0, bg - sample) if inside.size else 0.0
    out.update(rows=(ys.astype(np.float64), xl_s, xr_s), pts=pts, side=side.astype(int), x_axis=x_axis, y0=y_bot,
               area=int(solid.sum()), darkness=dark)
    return out


def _edges_rows(g, ys, xl_i, xr_i, thr):
    """Sub-pixel outer edges per row (nan where the outer neighbour is not bright)."""
    w = g.shape[1]
    xl = np.full(len(ys), np.nan)
    xr = np.full(len(ys), np.nan)
    m = xl_i >= 1
    a, b = g[ys[m], xl_i[m] - 1], g[ys[m], xl_i[m]]
    good = (a >= thr) & (a != b)
    xl[np.flatnonzero(m)[good]] = (xl_i[m] - 1)[good] + (a[good] - thr) / (a[good] - b[good])
    m = xr_i < w
    a, b = g[ys[m], xr_i[m]], g[ys[m], xr_i[m] - 1]
    good = (a >= thr) & (a != b)
    xr[np.flatnonzero(m)[good]] = xr_i[m][good] - (a[good] - thr) / (a[good] - b[good])
    return xl, xr


def _drop_hump(hs, c0, c1, x_hint=None):
    """Columns of the drop in a height profile (height of the shape per column). Dirt touching the drop makes more
    humps; they are split at the valleys (a fall and a rise of more than tol) and the drop's hump is kept: the one
    under x_hint (the drop of the previous frame) or the largest. Flat low plateaus at its ends (a ledge or film on the
    sample, a real drop edge always slopes) are trimmed. Returns (first column, last column, top column)."""
    hmax = float(hs[c0:c1 + 1].max())
    tol = max(2.0, 0.05 * hmax)
    valleys = []
    mode, ev, ex = "up", hs[c0], c0
    for x in range(c0 + 1, c1 + 1):
        v = hs[x]
        if mode == "up":
            if v > ev:
                ev, ex = v, x
            elif v < ev - tol:
                mode, ev, ex = "down", v, x
        else:
            if v < ev:
                ev, ex = v, x
            elif v > ev + tol:
                valleys.append(ex)
                mode, ev, ex = "up", v, x
    edges = [c0] + valleys + [c1]
    humps = [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]
    if x_hint is not None and any(a <= x_hint <= b for a, b in humps):
        cl, cr = next((a, b) for a, b in humps if a <= x_hint <= b)
    else:
        cl, cr = max(humps, key=lambda ab: float(hs[ab[0]:ab[1] + 1].sum()))
    xa = cl + int(np.argmax(hs[cl:cr + 1]))
    top = float(hs[xa])
    win = 20
    for direction in (-1, 1):                     # trim flat low plateaus at the ends
        end = cl if direction < 0 else cr
        x = end
        while abs(x - xa) > win:
            seg = hs[x:x + win + 1] if direction < 0 else hs[x - win:x + 1]
            if float(seg.max() - seg.min()) <= 1.0 and float(seg.max()) < 0.3 * top:
                x -= direction                    # move inwards
            else:
                break
        if direction < 0:
            cl = x
        else:
            cr = x
    # a ledge, film or shadow on the sample next to the foot: going out from the top of a drop its edge only gets
    # steeper down to the contact line; where it suddenly turns flat and goes on as a long low tail, the drop ended
    width = cr - cl
    for direction in (-1, 1):
        end = cl if direction < 0 else cr
        smax = 0.0
        x = xa
        while abs(end - x) >= 4:
            s = float(hs[x] - hs[x + 4 * direction]) / 4.0
            smax = max(smax, s)
            if smax >= 0.5 and s < 0.3 * smax and hs[x] < 0.35 * top:
                rest = hs[x:end + 1] if direction > 0 else hs[end:x + 1]
                if abs(end - x) >= max(8, 0.1 * width) and float(rest.max()) < 0.35 * top and hs[x] >= 3:
                    if direction < 0:
                        cl = x
                    else:
                        cr = x
                    break
            x += direction
    return cl, cr, xa


def _drop_core(g, comp):
    """Remove grey dirt that touches the drop. A back-lit drop is nearly black; dirt, fibres and their shadows on the
    sample are grey, darker than the threshold but much lighter than the drop. Grey parts of the shape far (> 4 px)
    from the black core and larger than a blur halo are cut off."""
    vals = g[comp]
    if len(vals) < 200:
        return comp
    dark_lvl = float(np.percentile(vals, 5))
    bg_lvl = float(np.percentile(g, 95))
    thr_core = dark_lvl + 0.4 * (bg_lvl - dark_lvl)
    core = comp & (g < thr_core)
    n, lab, st, _ = cv2.connectedComponentsWithStats(core.astype(np.uint8), connectivity=8)
    if n < 2:
        return comp
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    core = lab == k
    core_area = int(st[k, cv2.CC_STAT_AREA])
    if core_area < 0.2 * len(vals):
        return comp                                  # a grey drop: no dark core to go by
    near = cv2.dilate(core.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))).astype(bool)
    rem = comp & ~near
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(rem.astype(np.uint8), connectivity=8)
    big = [j for j in range(1, n2) if st2[j, cv2.CC_STAT_AREA] > max(200, 0.03 * core_area)]
    if not big:
        return comp
    out = comp & ~np.isin(lab2, big)
    n3, lab3 = cv2.connectedComponents(out.astype(np.uint8), connectivity=8)
    if n3 > 2:                                       # keep the part that holds the core
        ids, cnt = np.unique(lab3[core & out], return_counts=True)
        out = lab3 == ids[np.argmax(cnt)]
    return out


# ---------------------------------------------------------------------------------------------------- fits
def _tukey_polyfit(u, v, deg, iters=6):
    coef = np.polyfit(u, v, deg)
    for _ in range(iters):
        r = v - np.polyval(coef, u)
        s = max(1e-6, 1.4826 * float(np.median(np.abs(r - np.median(r)))), 0.15)
        z = r / (4.685 * s)
        wts = np.where(np.abs(z) < 1, (1 - z * z) ** 2, 0.0)
        if wts.sum() < deg + 2:
            break
        coef = np.polyfit(u, v, deg, w=np.sqrt(wts))
    return coef


def _local_fit(pts, p0, base_y, side, length, deg=2, robust=False):
    """Fit near the contact point in a local frame; returns (angle, contact x, rms px, curve points for drawing)."""
    d = np.hypot(pts[:, 0] - p0[0], pts[:, 1] - p0[1])
    loc = pts[d <= length]
    if len(loc) < deg + 3:
        loc = pts[np.argsort(d)[:max(deg + 3, 6)]]
    far = loc[np.argmax(np.hypot(loc[:, 0] - p0[0], loc[:, 1] - p0[1]))]
    dvec = far - p0
    nd = math.hypot(*dvec) or 1.0
    dvec = dvec / nd
    nvec = np.array([-dvec[1], dvec[0]])
    rel = loc - p0
    u, v = rel @ dvec, rel @ nvec
    coef = _tukey_polyfit(u, v, deg) if robust else np.polyfit(u, v, deg)
    rms = float(np.sqrt(np.mean((v - np.polyval(coef, u)) ** 2)))
    # where the fitted curve meets the baseline: p0_y + u d_y + P(u) n_y = base_y
    poly = np.polyadd(np.array(coef, dtype=np.float64) * nvec[1], np.array([dvec[1], p0[1] - base_y]))
    roots = np.roots(poly)
    real = [r.real for r in roots if abs(r.imag) < 1e-7]
    if not real:
        raise ValueError("the fitted edge does not reach the baseline")
    u0 = min(real, key=abs)
    if abs(u0) > 3 * length:
        raise ValueError("the fitted edge meets the baseline too far away")
    dp = np.polyval(np.polyder(coef), u0)
    t = dvec + dp * nvec
    if t[1] > 0:
        t = -t                                   # point it upwards (into the air, along the drop surface)
    x0 = p0[0] + u0 * dvec[0] + np.polyval(coef, u0) * nvec[0]
    tx, ty_up = t[0], -t[1]
    ang = math.degrees(math.atan2(ty_up, tx if side == "left" else -tx))
    uu = np.linspace(min(u0, u.min()), u.max(), 40)
    vv = np.polyval(coef, uu)
    curve = np.column_stack([p0[0] + uu * dvec[0] + vv * nvec[0], p0[1] + uu * dvec[1] + vv * nvec[1]])
    tn = t / (math.hypot(*t) or 1.0)
    return ang, float(x0), rms, curve, (float(tn[0]), float(tn[1]))


def _fit_ellipse(pts):
    """Fitzgibbon direct ellipse fit. Returns conic coefficients (a, b, c, d, e, f)."""
    x, y = pts[:, 0], pts[:, 1]
    mx, my = x.mean(), y.mean()
    sx, sy = x.std() or 1.0, y.std() or 1.0
    xs, ys = (x - mx) / sx, (y - my) / sy
    D1 = np.column_stack([xs * xs, xs * ys, ys * ys])
    D2 = np.column_stack([xs, ys, np.ones_like(xs)])
    S1, S2, S3 = D1.T @ D1, D1.T @ D2, D2.T @ D2
    T = -np.linalg.solve(S3, S2.T)
    M = S1 + S2 @ T
    C = np.array([[0, 0, 2], [0, -1, 0], [2, 0, 0]], dtype=float)
    M = np.linalg.solve(C, M)
    vals, vecs = np.linalg.eig(M)
    vecs = np.real(vecs)
    cond = 4 * vecs[0] * vecs[2] - vecs[1] ** 2
    idx = np.flatnonzero(cond > 0)
    if len(idx) == 0:
        raise ValueError("no ellipse fits the edge")
    a1 = vecs[:, idx[0]]
    a2 = T @ a1
    A, B, Cc = a1
    Dd, E, F = a2
    a = A / sx ** 2
    b = B / (sx * sy)
    c = Cc / sy ** 2
    d = -2 * A * mx / sx ** 2 - B * my / (sx * sy) + Dd / sx
    e = -2 * Cc * my / sy ** 2 - B * mx / (sx * sy) + E / sy
    f = (A * mx ** 2 / sx ** 2 + B * mx * my / (sx * sy) + Cc * my ** 2 / sy ** 2 - Dd * mx / sx - E * my / sy + F)
    return np.array([a, b, c, d, e, f])


def _conic_dist(conic, pts):
    """Approximate geometric distance of points to the conic (Sampson)."""
    a, b, c, d, e, f = conic
    x, y = pts[:, 0], pts[:, 1]
    F = a * x * x + b * x * y + c * y * y + d * x + e * y + f
    gx, gy = 2 * a * x + b * y + d, b * x + 2 * c * y + e
    return np.abs(F) / np.maximum(np.hypot(gx, gy), 1e-12)


def _angle_from_dxdy(dxdy, side):
    vx, vy = -dxdy, 1.0
    if side == "right":
        vx = -vx
    return math.degrees(math.atan2(vy, vx))


def _conic_contact(conic, base_y, side, x_near):
    """Where a conic meets the baseline on one side (root nearest x_near): angle, x, tangent into the air."""
    a, b, c, d, e, f = conic
    y = base_y
    qa, qb, qc = a, b * y + d, c * y * y + e * y + f
    disc = qb * qb - 4 * qa * qc
    if disc < 0 or abs(qa) < 1e-15:
        raise ValueError("the conic does not reach the baseline")
    roots = ((-qb - math.sqrt(disc)) / (2 * qa), (-qb + math.sqrt(disc)) / (2 * qa))
    x = min(roots, key=lambda v: abs(v - x_near))
    fx = 2 * a * x + b * y + d
    fy = b * x + 2 * c * y + e
    dxdy = -fy / fx if abs(fx) > 1e-12 else 1e12
    tv = (-dxdy, -1.0)
    nn = math.hypot(*tv)
    return _angle_from_dxdy(dxdy, side), float(x), (tv[0] / nn, tv[1] / nn)


def _ellipse_curve(conic, base_y, n=200):
    """Points of the ellipse above the baseline (for drawing)."""
    a, b, c, d, e, f = conic
    M = np.array([[a, b / 2], [b / 2, c]])
    ctr = np.linalg.solve(2 * M, [-d, -e])
    k = -(f + 0.5 * (d * ctr[0] + e * ctr[1]))
    vals, vecs = np.linalg.eigh(M)
    if k <= 0 or (vals <= 0).any():
        return np.zeros((0, 2))
    ax = np.sqrt(k / vals)
    t = np.linspace(0, 2 * math.pi, n)
    p = ctr + (vecs @ np.vstack([ax[0] * np.cos(t), ax[1] * np.sin(t)])).T
    return p[p[:, 1] <= base_y + 0.5]


_YL = None


def _yl_table():
    """Young-Laplace sessile profiles for a grid of Bond numbers, all at once (RK4, units of the apex radius b):
    dx/ds = cos(phi), dz/ds = sin(phi), dphi/ds = 2 + Bo z - sin(phi)/x  (z down from the apex)."""
    global _YL
    if _YL is not None:
        return _YL
    bos = np.concatenate([np.arange(0.0, 2.0, 0.02), np.arange(2.0, 6.0, 0.05), np.arange(6.0, 20.001, 0.25)])
    ds = 0.002
    s0 = 1e-3
    x = np.full(len(bos), s0)
    z = np.full(len(bos), s0 * s0 / 2)
    p = np.full(len(bos), s0)
    X, Z, P = [x.copy()], [z.copy()], [p.copy()]

    def f(x, z, p):
        return np.cos(p), np.sin(p), 2.0 + bos * z - np.sin(p) / x

    lim = math.radians(179.5)
    for _ in range(int(3.3 / ds)):
        k1 = f(x, z, p)
        k2 = f(x + ds / 2 * k1[0], z + ds / 2 * k1[1], p + ds / 2 * k1[2])
        k3 = f(x + ds / 2 * k2[0], z + ds / 2 * k2[1], p + ds / 2 * k2[2])
        k4 = f(x + ds * k3[0], z + ds * k3[1], p + ds * k3[2])
        x = x + ds / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        z = z + ds / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        p = p + ds / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2])
        X.append(x.copy()); Z.append(z.copy()); P.append(p.copy())
        if (p > lim).all():
            break
    X, Z, P = np.array(X).T, np.array(Z).T, np.array(P).T
    bad = np.maximum.accumulate(P > lim, axis=1)
    X[bad] = Z[bad] = P[bad] = np.nan
    _YL = (bos, X, Z, P)
    return _YL


def _yl_profile(bo):
    bos, X, Z, P = _yl_table()
    bo = min(max(bo, bos[0]), bos[-1])
    i = min(int(np.searchsorted(bos, bo, side="right")) - 1, len(bos) - 2)
    t = (bo - bos[i]) / (bos[i + 1] - bos[i])
    x = (1 - t) * X[i] + t * X[i + 1]
    z = (1 - t) * Z[i] + t * Z[i + 1]
    p = (1 - t) * P[i] + t * P[i + 1]
    ok = np.isfinite(x)
    return x[ok], z[ok], p[ok]


def fit_young_laplace(pts, base_y, x_axis=None, init=None, init_only=False):
    """Least-squares fit of an axisymmetric Young-Laplace sessile drop to the edge points (level frame, y down).

    Parameters: apex (xa, ya), apex radius b (px), Bond number Bo = drho g b^2 / gamma. The distance of every edge
    point to the profile is minimised (soft-L1, so a few wrong points do not pull). The contact angle is the profile
    angle where it reaches the baseline. Gravity flattens a drop, so this is the only method here that stays right for
    large drops and high angles (the local and conic fits read low there: see test_dropix_ca.py)."""
    from scipy.optimize import least_squares
    from scipy.spatial import cKDTree
    pts = np.asarray(pts, dtype=np.float64)
    if len(pts) > 600:
        pts = pts[np.linspace(0, len(pts) - 1, 600).astype(int)]
    if x_axis is None or not np.isfinite(x_axis):
        x_axis = (pts[:, 0].min() + pts[:, 0].max()) / 2
    ya0 = float(pts[:, 1].min())
    h = base_y - ya0
    half = (pts[:, 0].max() - pts[:, 0].min()) / 2
    # start: apex radius from a circle through the cap (spherical cap through height h and half width a)
    b0 = (half * half + h * h) / (2 * h) if h > 0.5 else half
    starts = [init] if init is not None else []
    if not (init_only and init is not None):
        starts += [(x_axis, ya0, b0, 0.3), (x_axis, ya0, b0 * 1.3, 1.5)]

    def resid(q):
        xa, ya, b, bo = q
        x, z, _ = _yl_profile(bo)
        cur = np.column_stack([x, z])
        rel = np.column_stack([np.abs(pts[:, 0] - xa) / b, (pts[:, 1] - ya) / b])
        d, j = cKDTree(cur).query(rel)
        # refine on the two neighbouring segments
        best = d
        for k in (j - 1, j):
            k = np.clip(k, 0, len(cur) - 2)
            a, c = cur[k], cur[k + 1]
            seg = c - a
            L2 = np.maximum((seg ** 2).sum(axis=1), 1e-12)
            t = np.clip(((rel - a) * seg).sum(axis=1) / L2, 0, 1)
            dd = np.hypot(*(rel - (a + seg * t[:, None])).T)
            best = np.minimum(best, dd)
        return best * b

    best = None
    for q0 in starts:
        lo = [q0[0] - 0.5 * half - 5, q0[1] - 0.3 * h - 5, 0.2 * b0, 0.0]
        hi = [q0[0] + 0.5 * half + 5, q0[1] + 0.3 * h + 5, 20 * b0 + 10, 20.0]
        q0 = np.clip(q0, np.array(lo) + 1e-6, np.array(hi) - 1e-6)
        sol = least_squares(resid, q0, bounds=(lo, hi), loss="soft_l1", f_scale=1.0,
                            x_scale=[1.0, 1.0, max(1.0, b0 * 0.1), 0.1], max_nfev=200)
        if best is None or sol.cost < best.cost:
            best = sol
    xa, ya, b, bo = best.x
    x, z, p = _yl_profile(bo)
    zb = (base_y - ya) / b
    if not (z[0] <= zb <= z[-1]):
        raise ValueError("the fitted drop does not reach the baseline")
    j = int(np.searchsorted(z, zb))
    j = min(max(j, 1), len(z) - 1)
    t = (zb - z[j - 1]) / (z[j] - z[j - 1])
    th = float(p[j - 1] + t * (p[j] - p[j - 1]))
    xc = float(x[j - 1] + t * (x[j] - x[j - 1]))
    ang = math.degrees(th)
    res = np.sort(np.abs(best.fun))
    rms = float(np.sqrt(np.mean(res[:max(5, int(0.9 * len(res)))] ** 2)))   # best 90 %: a few dirty points allowed
    xx = np.concatenate([x[:j], [xc]]) * b
    zz = np.concatenate([z[:j], [zb]]) * b + ya
    curve = np.vstack([np.column_stack([xa - xx[::-1], zz[::-1]]), np.column_stack([xa + xx, zz])])
    return dict(left=ang, right=ang, x_left=xa - xc * b, x_right=xa + xc * b, rms_left=rms, rms_right=rms,
                curves=[curve], tan_left=(math.cos(th), -math.sin(th)), tan_right=(-math.cos(th), -math.sin(th)),
                apex=(float(xa), float(ya)), b_px=float(b), Bo=float(bo), params=tuple(best.x))


def fit_angles(pts, side, base_y, method="Parabola", rows=None, x_axis=None):
    """Contact angles from edge points in a level frame (baseline = row base_y, y down).

    pts (N, 2), side (N,) 0 = left / 1 = right; rows = (y, xl, xr) per row from the bottom (optional, gives the
    contact-side start points). Returns a dict (see measure)."""
    r = dict(ok=False, message="", method=method, left=float("nan"), right=float("nan"), x_left=float("nan"),
             x_right=float("nan"), rms_left=float("nan"), rms_right=float("nan"), curves=[], tan_left=None,
             tan_right=None, height_px=float("nan"), width_px=float("nan"))
    pts = np.asarray(pts, dtype=np.float64)
    side = np.asarray(side)
    # the last EXCLUDE_PX above the baseline are left out: there the blur of the dark sample darkens the air next to
    # the drop and pushes the edge outwards (tested on synthetic drops); the fit is carried down to the baseline
    above = pts[:, 1] <= base_y - EXCLUDE_PX
    if np.count_nonzero(above & (side == 0)) < 8 or np.count_nonzero(above & (side == 1)) < 8:
        above = pts[:, 1] <= base_y + 1.0          # very small or very flat drop: keep them
    pts, side = pts[above], side[above]
    L, R = pts[side == 0], pts[side == 1]
    if len(L) < 5 or len(R) < 5:
        r["message"] = "Too few edge points"
        return r
    apex = float(pts[:, 1].min())
    r["height_px"] = base_y - apex

    def lowest(P, left):
        low = P[P[:, 1] >= P[:, 1].max() - 0.5]
        return low[np.argmin(low[:, 0])] if left else low[np.argmax(low[:, 0])]
    p0l, p0r = lowest(L, True), lowest(R, False)
    size = r["height_px"] + 0.5 * (p0r[0] - p0l[0])
    try:
        if method in ("Young-Laplace", "Young-Laplace L/R"):
            yl = fit_young_laplace(pts, base_y, x_axis)
            r.update({k: yl[k] for k in ("left", "right", "x_left", "x_right", "rms_left", "rms_right", "curves",
                                         "tan_left", "tan_right")})
            r["yl"] = yl
            if method == "Young-Laplace L/R":
                # each half alone: the apex x, apex radius and Bond number may differ between the sides
                # the halves are split at the apex of the symmetric fit (not at the middle of the base: on an
                # asymmetric drop the apex is off-centre and the other half's points would be mirrored in)
                xa = yl["apex"][0]
                r["curves"] = []
                for sd in ("left", "right"):
                    P = pts[pts[:, 0] <= xa + 1.0] if sd == "left" else pts[pts[:, 0] >= xa - 1.0]
                    if len(P) < 8:
                        raise ValueError("too few edge points on the " + sd)
                    one = fit_young_laplace(P, base_y, xa, init=yl["params"], init_only=True)
                    r[sd], r["x_" + sd], r["rms_" + sd], r["tan_" + sd] = (one[sd], one["x_" + sd], one["rms_" + sd],
                                                                            one["tan_" + sd])
                    c = one["curves"][0]
                    r["curves"].append(c[c[:, 0] <= one["apex"][0]] if sd == "left" else c[c[:, 0] >= one["apex"][0]])
                    r["yl_" + sd] = one
        elif method == "Conic L/R":
            for sd, P, p0 in (("left", L, p0l), ("right", R, p0r)):
                P = np.vstack([P, pts[pts[:, 1] <= apex + 0.1 * r["height_px"]]])
                keep = np.ones(len(P), bool)
                conic = None
                for _ in range(3):
                    conic = _fit_ellipse(P[keep])
                    dist = _conic_dist(conic, P)
                    lim = max(1.0, 3.0 * 1.4826 * float(np.median(dist[keep])))
                    new = dist <= lim
                    if new.sum() < 8 or np.array_equal(new, keep):
                        break
                    keep = new
                ang, x0, tv = _conic_contact(conic, base_y, sd, p0[0])
                r[sd], r["x_" + sd], r["tan_" + sd] = ang, x0, tv
                r["rms_" + sd] = float(np.sqrt(np.mean(_conic_dist(conic, P[keep]) ** 2)))
                c = _ellipse_curve(conic, base_y)
                xm = float(pts[np.argmin(pts[:, 1]), 0])
                r["curves"].append(c[c[:, 0] <= xm] if sd == "left" else c[c[:, 0] >= xm])
        elif method in LOCAL_METHODS:
            gap = base_y - max(p0l[1], p0r[1])
            if gap > max(6.0, 0.2 * r["height_px"]):
                r["message"] = ("Contact line hidden ({:.0f} px of the foot not seen: dirt, ledge or blur): "
                                "use Young-Laplace".format(gap))
                return r
            if method == "Polynomial":
                span, deg, rob = max(16.0, POLY_SPAN * size), 3, True
            else:
                span, deg, rob = max(10.0, (0.2 if method == "Robust" else 0.15) * size), 2, method == "Robust"
            fl = _local_fit(L, p0l, base_y, "left", span, deg, robust=rob)
            fr = _local_fit(R, p0r, base_y, "right", span, deg, robust=rob)
            r["left"], r["x_left"], r["rms_left"], cl, r["tan_left"] = fl
            r["right"], r["x_right"], r["rms_right"], cr, r["tan_right"] = fr
            r["curves"] = [cl, cr]
            if method == "Height-width":
                wpx = r["x_right"] - r["x_left"]
                ang = math.degrees(2 * math.atan2(2 * r["height_px"], wpx))
                r["left"] = r["right"] = ang
                a = math.radians(ang)
                r["tan_left"], r["tan_right"] = (math.cos(a), -math.sin(a)), (-math.cos(a), -math.sin(a))
                r["curves"] = []
        elif method == "Circle":
            allp = np.vstack([L, R])
            x, y = allp[:, 0], allp[:, 1]
            A = np.column_stack([x, y, np.ones_like(x)])
            cc, *_ = np.linalg.lstsq(A, -(x ** 2 + y ** 2), rcond=None)
            xc, yc = -cc[0] / 2, -cc[1] / 2
            rad = math.sqrt(max(xc ** 2 + yc ** 2 - cc[2], 1e-12))
            dd = max(-1.0, min(1.0, (yc - base_y) / rad))
            ang = math.degrees(math.acos(dd))
            half = math.sqrt(max(rad * rad - (base_y - yc) ** 2, 0.0))
            r["left"] = r["right"] = ang
            r["x_left"], r["x_right"] = xc - half, xc + half
            res = np.hypot(x - xc, y - yc) - rad
            r["rms_left"] = r["rms_right"] = float(np.sqrt(np.mean(res ** 2)))
            t = np.linspace(0, 2 * math.pi, 240)
            cpts = np.column_stack([xc + rad * np.cos(t), yc + rad * np.sin(t)])
            r["curves"] = [cpts[cpts[:, 1] <= base_y + 0.5]]
            a = math.radians(ang)
            r["tan_left"], r["tan_right"] = (math.cos(a), -math.sin(a)), (-math.cos(a), -math.sin(a))
        elif method == "Ellipse":
            allp = np.vstack([L, R])
            keep = np.ones(len(allp), bool)
            conic = None
            for _ in range(3):
                conic = _fit_ellipse(allp[keep])
                dist = _conic_dist(conic, allp)
                lim = max(1.0, 3.0 * 1.4826 * float(np.median(dist[keep])))
                new = dist <= lim
                if new.sum() < 8 or np.array_equal(new, keep):
                    break
                keep = new
            a, b, c, d, e, f = conic
            y = base_y
            qa, qb, qc = a, b * y + d, c * y * y + e * y + f
            disc = qb * qb - 4 * qa * qc
            if disc < 0 or abs(qa) < 1e-15:
                raise ValueError("the ellipse does not reach the baseline")
            xl, xr = sorted(((-qb - math.sqrt(disc)) / (2 * qa), (-qb + math.sqrt(disc)) / (2 * qa)))
            for x, sd in ((xl, "left"), (xr, "right")):
                fx = 2 * a * x + b * y + d
                fy = b * x + 2 * c * y + e
                dxdy = -fy / fx if abs(fx) > 1e-12 else 1e12
                ang = _angle_from_dxdy(dxdy, sd)
                tv = (-dxdy, -1.0)
                nn = math.hypot(*tv)
                r[sd] = ang
                r["x_" + sd] = x
                r["tan_" + sd] = (tv[0] / nn, tv[1] / nn)
            dist = _conic_dist(conic, allp[keep])
            r["rms_left"] = r["rms_right"] = float(np.sqrt(np.mean(dist ** 2)))
            r["curves"] = [_ellipse_curve(conic, base_y)]
        else:
            r["message"] = "Unknown method " + str(method)
            return r
    except (np.linalg.LinAlgError, ValueError, ZeroDivisionError, FloatingPointError, RuntimeError) as e:
        r["message"] = "Fit failed: {}".format(e)
        return r
    r["width_px"] = r["x_right"] - r["x_left"]
    r["ok"] = all(0 < v < 180 for v in (r["left"], r["right"]))
    if not r["ok"]:
        r["message"] = "Angle out of range"
    return r


# ---------------------------------------------------------------------------------------------------- measure
def measure(img, baseline=None, method="Parabola", x_hint=None, thr=None, roi=None):
    """Contact angle of the drop in one picture.

    img: gray or BGR picture; baseline: (y at x = width / 2, slope dy/dx) or None (found automatically);
    x_hint: x of the drop (picks it when there are several dark shapes on the sample); roi: (x1, y1, x2, y2) in the
    picture: only this part is analysed (the baseline must cross it).
    Returns a dict: ok, message, left, right, mean (degrees, through the liquid), contact_left / contact_right (x, y in
    the picture), tan_left / tan_right (unit vectors in the picture, from the contact point into the air along the drop
    surface), edge (edge points in the picture), curves (fitted curves in the picture), baseline, width_px, height_px,
    volume_px3, rms_left / rms_right (px), thr, x_center, foot_left / foot_right (x, y in the picture: the contact
    points from the outline alone, its lowest rows extended in a straight line to the baseline; also when the fit
    fails)."""
    gray = to_gray(img)
    ox = oy = 0
    if roi is not None:
        x1, y1, x2, y2 = [int(round(v)) for v in roi]
        h0, w0 = gray.shape
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w0, x2), min(h0, y2)
        if baseline is not None:            # same line, in the coordinates of the part
            m, c = baseline_line(baseline, w0)
            baseline = (m * ((x2 - x1) / 2.0 + x1) + c - y1, m)
        gray = gray[y1:y2, x1:x2]
        ox, oy = x1, y1
        if x_hint is not None:
            x_hint = x_hint - x1
    res = dict(ok=False, message="", method=method, left=float("nan"), right=float("nan"), mean=float("nan"),
               baseline=None, contact_left=None, contact_right=None, tan_left=None, tan_right=None,
               edge=np.zeros((0, 2)), curves=[], width_px=float("nan"), height_px=float("nan"),
               volume_px3=float("nan"), rms_left=float("nan"), rms_right=float("nan"), thr=float("nan"),
               x_center=float("nan"), area_px=0, foot_left=None, foot_right=None)
    if gray is None or gray.size == 0:
        res["message"] = "Empty picture"
        return res
    h, w = gray.shape
    if baseline is None:
        baseline = find_surface(gray)
        if baseline is None:
            res["message"] = "Baseline not found: keep some of the sample (dark) at the bottom, or set B1, B2"
            return res
    fr = _Frame(gray.shape, baseline)
    lev = fr.level_image(gray)
    if x_hint is not None:
        x_hint = float(fr.to_level([[x_hint, fr.py]])[0, 0])
    tr = trace(lev, fr.py, x_hint, thr)
    res["thr"] = tr["thr"]

    def shift(p):
        p = np.asarray(p, dtype=np.float64).reshape(-1, 2)
        return p + np.array([ox, oy]) if len(p) else p

    res["baseline"] = _shift_baseline(baseline, w, ox, oy)
    if tr["message"]:
        res["message"] = tr["message"]
        return res
    res["area_px"] = int(tr["area"])
    ys_r, xl_r, xr_r = tr["rows"]
    for key, xs_ in (("foot_left", xl_r), ("foot_right", xr_r)):
        k = np.flatnonzero(np.isfinite(xs_))[:8]             # the lowest rows (rows go from the bottom up)
        if len(k) >= 3:
            a, b = np.polyfit(ys_r[k], xs_[k], 1)
            x0 = xs_[k[0]]
            x = float(np.clip(a * fr.py + b, x0 - 15.0, x0 + 15.0))
            res[key] = tuple(shift(fr.to_image([[x, fr.py]]))[0])
    fa = fit_angles(tr["pts"], tr["side"], fr.py, method, rows=tr["rows"], x_axis=tr["x_axis"])
    res["edge"] = shift(fr.to_image(tr["pts"]))
    for k in ("left", "right", "width_px", "height_px", "rms_left", "rms_right", "message", "ok"):
        res[k] = fa[k]
    res["curves"] = [shift(fr.to_image(c)) for c in fa["curves"] if len(c)]
    if not math.isnan(fa["x_left"]):
        res["contact_left"] = tuple(shift(fr.to_image([[fa["x_left"], fr.py]]))[0])
        res["contact_right"] = tuple(shift(fr.to_image([[fa["x_right"], fr.py]]))[0])
        res["x_center"] = (res["contact_left"][0] + res["contact_right"][0]) / 2
    for sd in ("left", "right"):
        if fa["tan_" + sd] is not None:
            res["tan_" + sd] = fr.vec_to_image(fa["tan_" + sd])
    ys, xl, xr = tr["rows"]
    good = np.isfinite(xl) & np.isfinite(xr)
    res["volume_px3"] = float(np.sum(math.pi * ((xr[good] - xl[good]) / 2.0) ** 2))
    if res["ok"]:
        res["mean"] = (res["left"] + res["right"]) / 2
        # quality checks: a real drop outline is smooth and does not touch the picture edge
        e = tr["pts"]
        if e[:, 0].min() < 3 or e[:, 0].max() > w - 4:
            res["ok"], res["message"] = False, "Drop touches the picture edge"
        elif res["width_px"] < 12 or res["height_px"] < 4:
            res["ok"], res["message"] = False, "Too small to be a drop"
        elif int(tr["area"]) < MIN_AREA_PX:
            res["ok"], res["message"] = False, "Too small to be a drop ({} px)".format(int(tr["area"]))
        elif tr.get("darkness", 1.0) < MIN_DARKNESS:
            res["ok"], res["message"] = False, "Too light for a drop (grey: a scratch, film or shadow?)"
        elif (max(res["rms_left"], res["rms_right"]) > max(2.5, 0.015 * (res["height_px"] + res["width_px"] / 2))
              or max(res["rms_left"], res["rms_right"]) > max(1.0, 0.08 * res["height_px"])):
            # absolute and relative to the height: a scratch or streak is low and ragged
            rms = max(res["rms_left"], res["rms_right"])
            if method in ("Young-Laplace", "Young-Laplace L/R", "Parabola", "Robust", "Polynomial"):
                # these follow any real drop edge closely: a poor fit means it is not a drop (scratch, dirt)
                res["ok"], res["message"] = False, "Not a drop shape (fit rms {:.1f} px)".format(rms)
            else:
                # kept, with a warning: Circle, Ellipse and Height-width do not follow a large (flattened) drop
                res["message"] = "Poor fit (rms {:.1f} px): use Young-Laplace".format(rms)
    return res


def compare_methods(img=None, baseline=None, x_hint=None, thr=None, roi=None, methods=METHODS, pts=None,
                    baseline_mc=None):
    """Every fit on the same drop (a picture, or edge points edited by hand with pts + baseline_mc).

    Returns (rows, summary): rows = list of dicts (method, ok, left, right, mean, rms, message, info);
    summary = dict(best, best_mean, asym, note) with the recommended value (Young-Laplace, or Young-Laplace L/R when
    the two sides differ) and a note on the fits that read far from it."""
    rows = []
    for m in methods:
        r = measure_points(pts, baseline_mc, m) if pts is not None else measure(img, baseline, m, x_hint, thr, roi)
        rms = max(r["rms_left"], r["rms_right"]) if r["ok"] else float("nan")
        rows.append(dict(method=m, ok=bool(r["ok"]), left=r["left"], right=r["right"], mean=r["mean"], rms=rms,
                         message=r["message"], info=METHOD_INFO.get(m, ""), result=r))
    by = {x["method"]: x for x in rows}
    best = None
    lr = by.get("Young-Laplace L/R")
    yl = by.get("Young-Laplace")
    asym = abs(lr["left"] - lr["right"]) if lr and lr["ok"] else float("nan")
    if lr and lr["ok"] and asym > 2.0:
        best = lr
    elif yl and yl["ok"]:
        best = yl
    elif lr and lr["ok"]:
        best = lr
    else:
        ok = [x for x in rows if x["ok"] and x["method"] in LOCAL_METHODS[:3]]
        best = ok[0] if ok else None
    note = []
    if best is not None:
        if not math.isnan(asym) and asym > 2.0:
            note.append("left and right differ by {:.1f} deg (tilted plate, advancing / receding or pinned edge): "
                        "use Young-Laplace L/R or a local fit, not a symmetric one".format(asym))
        far = [x["method"] for x in rows if x["ok"] and x is not best and abs(x["mean"] - best["mean"]) > 2.0]
        if far:
            note.append("more than 2 deg from {}: {} (they do not follow a gravity-flattened drop)".format(
                best["method"], ", ".join(far)))
    else:
        note.append("no fit gave an angle: " + (rows[0]["message"] if rows else ""))
    return rows, dict(best=best["method"] if best else None, best_mean=best["mean"] if best else float("nan"),
                      best_left=best["left"] if best else float("nan"), best_right=best["right"] if best else float("nan"),
                      asym=asym, note="; ".join(note))


def _shift_baseline(baseline, w, ox, oy):
    m, c = baseline_line(baseline, w)
    # y = m (x - ox) + c + oy in the full picture
    return m, c + oy - m * ox


def measure_points(pts, baseline_mc, method="Parabola"):
    """Angles from edge points edited by hand (pen / eraser) in picture coordinates; baseline_mc = (m, c) of y = m x + c."""
    pts = np.asarray(pts, dtype=np.float64).reshape(-1, 2)
    m, c = baseline_mc
    w = 2.0 * float(np.median(pts[:, 0])) if len(pts) else 2.0
    fr = _Frame((1, w), (m * w / 2.0 + c, m))
    lp = fr.to_level(pts)
    x_axis = float(np.median(lp[:, 0]))
    order = np.argsort(lp[:, 0])
    lo, hi = lp[order[0], 0], lp[order[-1], 0]
    x_axis = (lo + hi) / 2.0
    side = (lp[:, 0] > x_axis).astype(int)
    fa = fit_angles(lp, side, fr.py, method)
    out = dict(fa)
    out["mean"] = (fa["left"] + fa["right"]) / 2 if fa["ok"] else float("nan")
    out["curves"] = [fr.to_image(cc) for cc in fa["curves"] if len(cc)]
    out["contact_left"] = tuple(fr.to_image([[fa["x_left"], fr.py]])[0]) if fa["ok"] else None
    out["contact_right"] = tuple(fr.to_image([[fa["x_right"], fr.py]])[0]) if fa["ok"] else None
    out["tan_left"] = fr.vec_to_image(fa["tan_left"]) if fa["tan_left"] is not None and fa["ok"] else None
    out["tan_right"] = fr.vec_to_image(fa["tan_right"]) if fa["tan_right"] is not None and fa["ok"] else None
    return out


# ---------------------------------------------------------------------------------------------------- video
def analyse_video(path, method="Parabola", every=1, start=0, end=None, baseline=None, prep=None, roi=None,
                  track_baseline=False, progress=None, stop=None, on_frame=None):
    """Measure every `every`-th frame of a video. prep(frame_bgr) -> gray picture (crop, turn, brightness as in the
    main window); baseline None: found once from several frames (or on every frame with track_baseline).
    Returns (records, info). Each record: frame, t (s), ok, message, left, right, mean, width_px, height_px,
    volume_px3, x_center, rms_left, rms_right."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise IOError("cannot open " + str(path))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    end = n if end is None else min(n, end)
    prep = prep or to_gray

    def read(i):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, f = cap.read()
        return prep(f) if ok else None

    info = dict(frames=n, fps=fps, baseline=baseline, method=method)
    if baseline is None and not track_baseline:
        idx = np.linspace(start, max(start, end - 1), 9).astype(int)
        frames = [f for f in (read(i) for i in sorted(set(idx))) if f is not None]
        if roi is not None and frames:
            x1, y1, x2, y2 = [int(v) for v in roi]
            b = find_surface_frames([f[y1:y2, x1:x2] for f in frames])
            if b is not None:                       # the same line in the whole picture
                mm, cc = _shift_baseline(b, x2 - x1, x1, y1)
                b = (mm * frames[0].shape[1] / 2.0 + cc, mm)
        else:
            b = find_surface_frames(frames)
        if b is None:
            cap.release()
            raise ValueError("Baseline not found: keep some of the sample (dark) at the bottom of the picture, "
                             "or set B1, B2 in the main window")
        baseline = b
        info["baseline"] = b
    cap.set(cv2.CAP_PROP_POS_FRAMES, start)
    recs = []
    hint, last_w, last_area, jumps = None, None, 0, 0
    i = start
    t0 = time.perf_counter()
    while i < end:
        if stop is not None and stop():
            break
        ok, f = cap.read()
        if not ok:
            break
        if (i - start) % every == 0:
            g = prep(f)
            r = measure(g, None if track_baseline else baseline, method, x_hint=hint, roi=roi)
            if r["ok"] and hint is not None and last_w and abs(r["x_center"] - hint) > 0.5 * last_w:
                # another object than in the last frame: take it only when it is clearly bigger (the drop has
                # landed next to a speck that was taken before) or when it stays for 3 frames
                jumps += 1
                if r["area_px"] < 1.5 * last_area and jumps < 3:
                    r["ok"], r["message"] = False, "Drop lost: another object was found (jumped {:.0f} px)".format(
                        r["x_center"] - hint)
            if r["ok"]:
                hint, last_w, last_area, jumps = r["x_center"], r["width_px"], r["area_px"], 0
            rec = dict(frame=i, t=i / fps, ok=r["ok"], message=r["message"], left=r["left"], right=r["right"],
                       mean=r["mean"], width_px=r["width_px"], height_px=r["height_px"], volume_px3=r["volume_px3"],
                       x_center=r["x_center"], rms_left=r["rms_left"], rms_right=r["rms_right"])
            recs.append(rec)
            if on_frame is not None:
                on_frame(i, g, r, rec)
            if progress is not None:
                progress((i - start + 1) / max(1, end - start))
        i += 1
    cap.release()
    info["seconds"] = time.perf_counter() - t0
    info["n_outliers"] = flag_jumps(recs)
    return recs, info


def flag_jumps(recs, k=5, min_deg=10.0):
    """A contact angle changes smoothly from frame to frame: a frame far from the median of its neighbours (up to k
    good frames on each side) is marked not ok (a wrong object or a bad frame). Returns how many were marked."""
    idx = [j for j, r in enumerate(recs) if r["ok"]]
    vals = np.array([recs[j]["mean"] for j in idx])
    bad = []
    for n, j in enumerate(idx):
        nb = np.concatenate([vals[max(0, n - k):n], vals[n + 1:n + 1 + k]])
        if len(nb) < 4:
            continue
        med = float(np.median(nb))
        mad = 1.4826 * float(np.median(np.abs(nb - med)))
        if abs(vals[n] - med) > max(min_deg, 4 * mad):
            bad.append((j, med))
    for j, med in bad:
        recs[j]["ok"] = False
        recs[j]["message"] = "Jump from the neighbouring frames ({:.1f}° vs {:.1f}°): check this frame".format(
            recs[j]["mean"], med)
    return len(bad)


# ---------------------------------------------------------------------------------------------------- tests
def synthetic_drop(theta, tilt_deg=0.0, H=580, W=780, base=420.0, wbase=260.0, blur=1.0, noise=2.0, seed=0, ss=4,
                   needle=False, reflection=False):
    """Spherical cap of contact angle theta (degrees) on a dark sample, back lit; for tests."""
    rng = np.random.default_rng(seed)
    R = (wbase / 2) / math.sin(math.radians(theta))
    yc = base + R * math.cos(math.radians(theta))
    yy, xx = np.mgrid[0:H * ss, 0:W * ss] / ss
    a = math.radians(tilt_deg)
    cx = W / 2
    xr = cx + (xx - cx) * math.cos(a) + (yy - base) * math.sin(a)
    yr = base - (xx - cx) * math.sin(a) + (yy - base) * math.cos(a)
    drop = ((xr - cx) ** 2 + (yr - yc) ** 2 <= R * R) & (yr <= base)
    dark = drop | (yr > base)
    if needle:
        dark |= (np.abs(xr - cx) <= 18) & (yr < base - 0.5 * (base - (yc - R)))
    img = np.where(dark, 25.0, 200.0)
    if reflection:
        top = yc - R
        spot = ((xr - cx) ** 2 / (0.3 * wbase / 2) ** 2 + (yr - (base - 0.35 * (base - top))) ** 2 / (0.15 * (base - top)) ** 2) <= 1
        img = np.where(spot & drop, 230.0, img)
    img = img.reshape(H, ss, W, ss).mean(axis=(1, 3))
    img = cv2.GaussianBlur(img, (0, 0), blur) + rng.normal(0, noise, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


def sessile_profile(theta, bo, n=4000):
    """Young-Laplace sessile drop in units of the apex radius: (x, z) from the apex (z down) to the contact angle
    theta (degrees). dphi/ds = 2 + Bo z - sin(phi)/x, dx/ds = cos(phi), dz/ds = sin(phi)."""
    th = math.radians(theta)
    ds = 6.0 / n
    x, z, phi = 1e-6, 0.0, 0.0
    xs, zs = [0.0], [0.0]

    def f(x, z, phi):
        k = 2 + bo * z - (math.sin(phi) / x if x > 1e-9 else 1.0)
        return math.cos(phi), math.sin(phi), k

    # start with the small-s expansion (phi ~ s, x ~ s, z ~ s^2 / 2)
    s0 = 1e-3
    x, z, phi = s0, s0 * s0 / 2, s0
    while phi < th and len(xs) < 200000:
        k1 = f(x, z, phi)
        k2 = f(x + ds / 2 * k1[0], z + ds / 2 * k1[1], phi + ds / 2 * k1[2])
        k3 = f(x + ds / 2 * k2[0], z + ds / 2 * k2[1], phi + ds / 2 * k2[2])
        k4 = f(x + ds * k3[0], z + ds * k3[1], phi + ds * k3[2])
        nx = x + ds / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        nz = z + ds / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        nphi = phi + ds / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2])
        if nphi >= th:                     # last step: stop exactly at theta
            t = (th - phi) / (nphi - phi)
            nx, nz = x + t * (nx - x), z + t * (nz - z)
            xs.append(nx); zs.append(nz)
            break
        x, z, phi = nx, nz, nphi
        xs.append(x); zs.append(z)
    return np.array(xs), np.array(zs)


def synthetic_sessile(theta, bo=0.5, tilt_deg=0.0, H=580, W=780, base=420.0, wbase=260.0, blur=1.0, noise=2.0,
                      seed=0, ss=4, theta_right=None):
    """Gravity-flattened sessile drop (Young-Laplace) of contact angle theta on a dark sample; for tests.
    theta_right: an asymmetric drop (as on a tilted plate): the right half is a Young-Laplace drop of this angle with
    the same height (and a different apex radius)."""
    rng = np.random.default_rng(seed)
    xp, zp = sessile_profile(theta, bo)
    k = (wbase / 2) / xp[-1]                       # px per apex radius
    xp, zp = xp * k, zp * k
    height = zp[-1]
    a = math.radians(tilt_deg)
    cx = W / 2
    if theta_right is not None:
        xq, zq = sessile_profile(theta_right, bo)
        kq = height / zq[-1]
    img = np.empty((H, W))
    rows = 64                                      # built in strips of rows: little memory (32-bit Python too)
    for r0 in range(0, H, rows):
        r1 = min(H, r0 + rows)
        yy, xx = np.mgrid[r0 * ss:r1 * ss, 0:W * ss] / ss
        xr = cx + (xx - cx) * math.cos(a) + (yy - base) * math.sin(a)
        yr = base - (xx - cx) * math.sin(a) + (yy - base) * math.cos(a)
        z = yr - (base - height)                   # depth below the apex
        half = np.interp(z, zp, xp, left=-1.0, right=-1.0)
        if theta_right is not None:
            half = np.where(xr >= cx, np.interp(z, zq * kq, xq * kq, left=-1.0, right=-1.0), half)
        drop = (np.abs(xr - cx) <= half) & (z >= 0) & (yr <= base)
        dark = drop | (yr > base)
        img[r0:r1] = np.where(dark, 25.0, 200.0).reshape(r1 - r0, ss, W, ss).mean(axis=(1, 3))
    img = cv2.GaussianBlur(img, (0, 0), blur) + rng.normal(0, noise, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)
