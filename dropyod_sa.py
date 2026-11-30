"""
dropyod_sa.py — sliding angle engine for DropYod (no GUI: numpy + OpenCV + SciPy)

A drop sits on a sample on a tilting stage and is filmed from the side with a back light (dark drop, dark stage,
bright background). The stage turns at a constant speed until the drop slides or rolls off. The sliding angle (SA)
is the tilt of the stage at that moment.

1. Tilt angle of every frame, theta_T
   picture  The edge of the stage is a straight line in the picture. Its angle in each frame is compared with the
            first frame (Nongnual, Kaewpirom, Damnong, ACS Omega 2022, 7, 13178; slidingangle.m v2.2).
            Edge points come from a strip along the left (or right) side and the top of the picture. The line through
            them is found with RANSAC, then fitted by total least squares, so it also works up to 90 deg
            (v2.2 fitted y = a x + b, which fails near vertical).
   log      The table angle that DSA Camera writes in <video>_times.csv (column table_deg). This is needed when the
            camera tilts with the table, because then the stage does not turn in the picture.
   speed    A speed (deg/s) and a start time entered by hand.
   A straight line theta_T = v t + c through the frames between 1 and 85 deg gives the speed, its scatter and the
   lag. As in the paper, SA is read from this line.

2. The moment the drop goes, t_S
   brightness  (the published method) The sum of all pixels jumps when the dark drop leaves the picture. Peaks of
               its frame-to-frame difference and gradient are found with the same rules as v2.2, and the last one is
               taken. This is right for drops that roll off at once (superhydrophobic samples, fabrics). A drop that
               slides slowly is seen leaving later than it started, so this method then reads high.
   contact line (new) Each frame is turned back by its tilt about the pivot of the stage, so the sample is where it
               was in the first frame (with the table log, by the smooth log angle). The drop's contact points are
               then found with dropyod_ca (from the outline alone where the edge cannot be fitted). As in ISO 19403-7,
               the drop has rolled off (SA) once BOTH three-phase points have moved at least 1 mm downhill of where
               they were at rest. A drop that only deforms, creeps a little and stops, or whose rear recedes while the
               front stays pinned, has not. px/mm: given, the calibration in _info.json, or from the drop itself (its
               volume in px3 at rest against the dosed volume in _info.json); with none, 1 mm is taken as 1/4 of the
               base. Also reported: the first move of each contact point (against the frames just before, so the
               slow drift of a levelled picture is not one), the frame from which both move (depinning), and from
               which the drop keeps sliding. The angles just before depinning are the advancing (front) and receding
               (rear) contact angles on the tilted plate. With them and a surface tension, the Furmidge balance
               m g sin(SA) = k gamma w (cos theta_R - cos theta_A) gives the factor k as a check.

Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropYod).
"""
import csv
import json
import math
import os
import re
import time

import cv2
import numpy as np

import dropyod_ca as cca

FIT_LO, FIT_HI = 1.0, 85.0      # deg: frames used for the straight line theta_T(t)
STRIP_FRAC = 0.146              # strip width / picture width: 100 px on the 684 px picture of the paper
MIN_TILT_SEEN = 2.0             # deg: less turn than this in the picture = the camera tilts with the stage
START_TILT_MAX = 30.0           # deg: the stage line, until first found, is at most this far from horizontal
EDGE_MARGIN = 6.0               # px: a contact point closer than this to the edge of the picture is not trusted
OUT_OF_VIEW = "drop partly out of the picture"
SOURCES = ("Auto", "Picture", "Table log", "Speed")
# what each choice is (shown in the window next to it and on the result)
METHOD_INFO = {
    "contact": "Contact line (ISO 19403-7): follows the two points where the drop meets the stage. SA = the tilt "
               "when both have moved 1 mm.",
    "brightness": "Brightness jump (ACS Omega 2022): SA = the tilt when the picture over the stage brightens as the "
                  "drop leaves. Reads high for drops that slide slowly.",
}
SOURCE_INFO = {
    "Auto": "the table log of DSA Camera if there is one, else the stage edge in the picture.",
    "Picture": "the tilt of the stage edge, measured in every frame.",
    "Table log": "the table angle DSA Camera saved with the video (_times.csv).",
    "Speed": "the start time and stage speed (°/s) typed in More settings.",
}


def method_note(res):
    """One line on how this sliding angle was found."""
    key = "contact" if str(res.get("sa_method", "")).startswith("contact") else "brightness"
    src = res.get("source", "")
    return METHOD_INFO[key] + ("  Tilt from %s: %s" % (src, SOURCE_INFO[src]) if src in SOURCE_INFO else "")
G = 9.80665


# ---------------------------------------------------------------------------------------------------- files
def video_base(path):
    """C:/d/name_part2.avi -> C:/d/name (the part shared by the video, _times.csv and _info.json of DSA Camera)."""
    return re.sub(r"_part\d+$", "", os.path.splitext(path)[0])


def read_log(path):
    """<video>_times.csv written by DSA Camera -> (times in s, table angle in deg or None); (None, None) if absent."""
    p = video_base(path) + "_times.csv"
    if not os.path.exists(p):
        return None, None
    t, a = [], []
    with open(p, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            for key, out in (("time_s", t), ("table_deg", a)):
                try:
                    out.append(float(r.get(key) or "nan"))
                except ValueError:
                    out.append(float("nan"))
    t, a = np.array(t, float), np.array(a, float)
    if len(a) == 0 or np.isfinite(a).sum() < 0.5 * len(a):
        a = None
    return (t if len(t) else None), a


# ---------------------------------------------------------------------------------------------------- stage line
def _edge_points(gray, strip, side):
    """Canny edge points (x, y) in the strip along the chosen side and along the top of the picture."""
    h, w = gray.shape
    g = cv2.GaussianBlur(gray, (5, 5), 0)
    mag = cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    top = float(np.percentile(mag, 99.5))
    if top < 20:
        return np.zeros((0, 2))
    e = cv2.Canny(g, 0.15 * top, 0.3 * top, L2gradient=True) > 0
    m = np.zeros((h, w), bool)
    if side == "right":
        m[:, w - strip:] = True
    else:
        m[:, :strip] = True
    m[:strip, :] = True
    m[:2, :] = m[-2:, :] = False
    m[:, :2] = m[:, -2:] = False
    ys, xs = np.nonzero(e & m)
    if len(xs) == 0:
        return np.zeros((0, 2))
    # sub-pixel: the top of the gradient across the edge (parabola through three samples along the gradient)
    from scipy.ndimage import map_coordinates
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0)[ys, xs]
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1)[ys, xs]
    nn = np.hypot(gx, gy) + 1e-9
    ux, uy = gx / nn, gy / nn
    m0 = mag[ys, xs]
    mp = map_coordinates(mag, [ys + uy, xs + ux], order=1, mode="nearest")
    mm = map_coordinates(mag, [ys - uy, xs - ux], order=1, mode="nearest")
    den = mm - 2 * m0 + mp
    off = np.where(den < 0, 0.5 * (mm - mp) / np.where(den < 0, den, -1), 0.0)
    off = np.clip(off, -0.5, 0.5)
    return np.column_stack([xs + off * ux, ys + off * uy]).astype(np.float64)


def _ransac_line(P, prev_angle=None, max_jump=8.0, tol=2.0, iters=400, seed=0):
    """Dominant straight line through the points: dict(angle, cx, cy, n, rms, span) or None.
    angle: direction of the line in degrees in the picture (y down), -90 < angle <= 90."""
    n = len(P)
    if n < 15:
        return None
    rng = np.random.default_rng(seed)
    S = P if n <= 2500 else P[rng.choice(n, 2500, replace=False)]
    a = rng.integers(0, len(S), iters)
    b = rng.integers(0, len(S), iters)
    d = S[b] - S[a]
    L = np.hypot(d[:, 0], d[:, 1])
    ok = L > 8
    if prev_angle is not None:
        dd = (np.degrees(np.arctan2(d[:, 1], d[:, 0])) - prev_angle + 90.0) % 180.0 - 90.0
        ok &= np.abs(dd) <= max_jump
    if not ok.any():
        return None
    a, d, L = a[ok], d[ok], L[ok]
    nrm = np.column_stack([-d[:, 1] / L, d[:, 0] / L])
    dist = S @ nrm.T - np.sum(S[a] * nrm, axis=1)
    best = int(np.argmax((np.abs(dist) < tol).sum(axis=0)))
    n0 = nrm[best]
    inl = np.abs(P @ n0 - P[a[best]] @ n0) < tol
    u = None
    for _ in range(5):
        Q = P[inl]
        if len(Q) < 15:
            return None
        cen = Q.mean(axis=0)
        u = np.linalg.svd(Q - cen, full_matrices=False)[2][0]
        r = (P - cen) @ np.array([-u[1], u[0]])
        mad = 1.4826 * float(np.median(np.abs(r[inl])))
        new = np.abs(r) < max(1.5, 3.0 * mad)
        if np.array_equal(new, inl):
            break
        inl = new
    if u[0] < 0 or (u[0] == 0 and u[1] < 0):
        u = -u
    ang = math.degrees(math.atan2(u[1], u[0]))
    if prev_angle is not None and abs((ang - prev_angle + 90.0) % 180.0 - 90.0) > max_jump:
        return None
    Q = P[inl]
    along = (Q - cen) @ u
    rr = (Q - cen) @ np.array([-u[1], u[0]])
    return dict(angle=ang, cx=float(cen[0]), cy=float(cen[1]), n=int(inl.sum()), rms=float(np.sqrt(np.mean(rr ** 2))),
                span=float(along.max() - along.min()), frac=float(inl.mean()))


def stage_line(gray, strip, side="left", prev_angle=None, max_jump=8.0):
    """The edge of the stage in one picture (see _ransac_line), or None."""
    r = _ransac_line(_edge_points(cca.to_gray(gray), strip, side), prev_angle, max_jump)
    if r is None or r["span"] < 0.4 * strip or r["n"] < 20:
        return None
    return r


def _read_frames(path, idx):
    cap = cv2.VideoCapture(path)
    out = []
    for i in idx:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, f = cap.read()
        if ok:
            out.append(f)
    cap.release()
    return out


def choose_side(path, strip, n_frames):
    """'left' or 'right': the side whose strip shows a clean stage line in more of 7 frames across the video."""
    frames = _read_frames(path, np.linspace(0, max(0, n_frames - 1), 7).astype(int))
    score = {}
    for side in ("left", "right"):
        s = 0.0
        for f in frames:
            r = stage_line(f, strip, side)
            if r is not None:
                s += r["n"] / (1.0 + r["rms"])
        score[side] = s
    return "right" if score["right"] > 1.2 * score["left"] else "left"


# ---------------------------------------------------------------------------------------------------- pass 1
def scan_video(path, strip=None, side="auto", want_lines=True, progress=None, stop=None, on_frame=None):
    """One pass over the video: brightness (sum of the red channel, as v2.2) and the stage line of every frame.
    Returns dict(n, fps, W, H, strip, side, bright (sum), phi (line angle, deg, nan if not found), cx, cy, line_n,
    line_rms, seconds)."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise IOError("cannot open " + str(path))
    n_hint = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if strip is None:
        strip = max(20, int(round(STRIP_FRAC * W)))
    if want_lines and side == "auto":
        side = choose_side(path, strip, n_hint)
    bright, phi, cx, cy, ln, lr = [], [], [], [], [], []
    prev, gap = None, 1
    t0 = time.perf_counter()
    i = 0
    while True:
        if stop is not None and stop():
            break
        ok, f = cap.read()
        if not ok:
            break
        red = f[:, :, 2] if f.ndim == 3 else f
        bright.append(float(np.sum(red, dtype=np.float64)))
        r = None
        if want_lines:
            g = cca.to_gray(f)
            if prev is None:
                # the stage starts level: until it is found, a line steeper than START_TILT_MAX is something else (the
                # needle in the top strip of a zoomed picture: DSA30 T5 of 2026-11-25)
                r = stage_line(g, strip, side, 0.0, START_TILT_MAX)
            else:
                r = stage_line(g, strip, side, prev, min(60.0, 8.0 * gap))
        if r is not None:
            prev, gap = r["angle"], 1
            phi.append(r["angle"]); cx.append(r["cx"]); cy.append(r["cy"]); ln.append(r["n"]); lr.append(r["rms"])
        else:
            gap += 1
            phi.append(np.nan); cx.append(np.nan); cy.append(np.nan); ln.append(0); lr.append(np.nan)
        if on_frame is not None:
            on_frame(i, f, r)
        if progress is not None and n_hint > 0:
            progress(min(1.0, (i + 1) / n_hint))
        i += 1
    cap.release()
    a = lambda v: np.array(v, dtype=np.float64)
    return dict(n=i, fps=float(fps), W=W, H=H, strip=strip, side=side if want_lines else None, bright=a(bright),
                phi=a(phi), cx=a(cx), cy=a(cy), line_n=a(ln), line_rms=a(lr), seconds=time.perf_counter() - t0)


def unwrap_tilt(phi):
    """Line angles (deg, mod 180) -> signed tilt from the first frame with a line (deg); nan where no line."""
    out = np.full(len(phi), np.nan)
    acc, prev, ref = 0.0, None, None
    for i, p in enumerate(phi):
        if not np.isfinite(p):
            continue
        if prev is None:
            ref = p
        else:
            acc += (p - prev + 90.0) % 180.0 - 90.0
        prev = p
        out[i] = acc
    return out, ref


def fit_speed(t, theta, lo=FIT_LO, hi=FIT_HI):
    """Straight line theta = v t + c through the turning part (from the first frame at lo deg until hi deg or until
    the stage stops). Returns dict(speed, c, lag, r2, sd, max_res, n, i0, i1) or None."""
    th = np.asarray(theta, float)
    t = np.asarray(t, float)
    good = np.isfinite(th)
    if good.sum() < 5:
        return None
    k = np.flatnonzero(good & (th >= lo))
    if len(k) == 0:
        return None
    i0 = int(k[0])
    top = float(np.nanmax(th))
    end_at = min(hi, top - 0.3) if top < hi + 0.3 else hi
    k1 = np.flatnonzero(good & (np.arange(len(th)) > i0) & (th >= end_at))
    i1 = int(k1[0]) if len(k1) else len(th) - 1
    sel = np.zeros(len(th), bool)
    sel[i0:i1 + 1] = True
    sel &= good
    if sel.sum() < 5:
        return None
    for _ in range(3):                      # drop frames far off the line (a bad line, the stop of the motor)
        p = np.polyfit(t[sel], th[sel], 1)
        res = th - np.polyval(p, t)
        sd = float(np.std(res[sel]))
        new = sel & (np.abs(res) <= max(0.3, 4.0 * sd))
        if new.sum() < 5 or np.array_equal(new, sel):
            break
        sel = new
    p = np.polyfit(t[sel], th[sel], 1)
    res = th[sel] - np.polyval(p, t[sel])
    ss = float(np.sum((th[sel] - th[sel].mean()) ** 2)) or 1.0
    return dict(speed=float(p[0]), c=float(p[1]), lag=float(-p[1] / p[0]) if p[0] else float("nan"),
                r2=1.0 - float(np.sum(res ** 2)) / ss, sd=float(np.std(res)), max_res=float(np.max(np.abs(res))),
                n=int(sel.sum()), i0=i0, i1=i1)


# ---------------------------------------------------------------------------------------------------- brightness
def brightness_events(bsum, fps, H, W):
    """Peaks of the brightness jump with the rules of slidingangle.m v2.2 (findpeaks on diff and gradient: threshold
    0.1 W H, at least 0.1 s apart, at least 0.1 of the highest; locations within 3 % of the last one merged).
    Returns a list of dict(frame (the first frame after the jump), jump (mean grey step)), in time order."""
    from scipy.signal import find_peaks
    s = np.asarray(bsum, float)
    if len(s) < 4:
        return []
    d = np.diff(s)
    g = np.gradient(s)
    locs = []
    for x in (d, g):
        if np.max(x) <= 0:
            continue
        idx, _ = find_peaks(x, height=0.1 * float(np.max(x)), threshold=0.1 * H * W, distance=max(1.0, 0.1 * fps))
        locs.extend(int(v) for v in idx)
    if not locs:
        return []
    locs = sorted(set(locs))
    tol = 0.03 * max(locs)
    keep = []
    for v in locs:                          # uniquetol: one value per group, the smallest
        if not keep or v - keep[-1] > tol:
            keep.append(v)
    return [dict(frame=min(len(s) - 1, v + 1), jump=float(d[min(v, len(d) - 1)]) / (H * W)) for v in keep]


# ---------------------------------------------------------------------------------------------------- level
def pivot_from_lines(tilt, phi0, cx, cy):
    """Point the stage turns about, from the stage line of every frame: the distance from the pivot to the line does
    not change, so n_i . P - c = n_i . centre_i (linear least squares). Returns ((px, py), rms) or (None, nan)."""
    ok = np.isfinite(tilt) & np.isfinite(cx)
    if ok.sum() < 5 or np.nanmax(tilt[ok]) - np.nanmin(tilt[ok]) < 3.0:
        return None, float("nan")
    a = np.radians(phi0 + tilt[ok])
    nx, ny = -np.sin(a), np.cos(a)
    A = np.column_stack([nx, ny, -np.ones(ok.sum())])
    b = nx * cx[ok] + ny * cy[ok]
    # In some frames the line found is another edge parallel to the surface (a stripe in the sample, its lower edge):
    # RANSAC over triples of frames keeps the line seen in most frames.
    m = len(b)
    rng = np.random.default_rng(0)
    use, best = np.ones(m, bool), -1
    for _ in range(300):
        k = rng.choice(m, 3, replace=False)
        try:
            s = np.linalg.solve(A[k], b[k])
        except np.linalg.LinAlgError:
            continue
        inl = np.abs(A @ s - b) < 2.0
        if inl.sum() > best:
            best, use = int(inl.sum()), inl
    if best < 5:
        use = np.ones(m, bool)
    for _ in range(5):                      # leave out frames whose line was something else (the stripe, the drop)
        sol, *_ = np.linalg.lstsq(A[use], b[use], rcond=None)
        r = np.abs(A @ sol - b)
        new = r <= max(1.0, 3.0 * 1.4826 * float(np.median(r[use])))
        if new.sum() < 5 or np.array_equal(new, use):
            break
        use = new
    rms = float(np.sqrt(np.mean((A[use] @ sol - b[use]) ** 2)))
    return (float(sol[0]), float(sol[1])), rms


def picture_tilt_from_log(tau, theta):
    """The tilt in the picture as a straight function of the table angle from the log, tau = a theta + b (robust fit).
    The log is smooth; the stage line found in each picture scatters by a few tenths of a degree (more on a grey
    sample), and b is only the error of the line in the first frame. Returns (a theta, b), or None when the picture
    does not turn with the table (|a| far from 1)."""
    tau, theta = np.asarray(tau, float), np.asarray(theta, float)
    ok = np.isfinite(tau) & np.isfinite(theta)
    if ok.sum() < 5 or np.ptp(theta[ok]) < 3.0:
        return None
    use = ok.copy()
    p = None
    for _ in range(5):
        p = np.polyfit(theta[use], tau[use], 1)
        r = np.abs(tau - np.polyval(p, theta))
        new = ok & (r <= max(0.3, 3.0 * 1.4826 * float(np.median(r[use]))))
        if new.sum() < 5 or np.array_equal(new, use):
            break
        use = new
    if abs(abs(p[0]) - 1.0) > 0.1:
        return None
    return p[0] * theta, float(p[1])


def level_matrix(tau_deg, pivot):
    """2x3 matrix for cv2.warpAffine(..., WARP_INVERSE_MAP): the frame turned back by its tilt tau about the pivot,
    so the stage is where it was in the first frame. output(q) = input(P + R(tau) (q - P))."""
    a = math.radians(tau_deg)
    c, s = math.cos(a), math.sin(a)
    px, py = pivot
    return np.array([[c, -s, px - c * px + s * py], [s, c, py - s * px - c * py]], dtype=np.float64)


def level_to_image(pts, tau_deg, pivot):
    """Points in the levelled frame -> points in the picture of that frame."""
    pts = np.asarray(pts, float).reshape(-1, 2)
    a = math.radians(tau_deg)
    c, s = math.cos(a), math.sin(a)
    d = pts - np.array(pivot)
    return np.column_stack([pivot[0] + c * d[:, 0] - s * d[:, 1], pivot[1] + s * d[:, 0] + c * d[:, 1]])


# ---------------------------------------------------------------------------------------------------- pass 2
def track_contact_lines(path, tau, pivot=None, method="Polynomial", roi=None, baseline=None, until=None,
                        progress=None, stop=None, on_frame=None, tau_alt=None):
    """Contact points of the drop in every frame, in the levelled frame (the stage fixed as in the first frame).
    tau: signed tilt of the stage IN THE PICTURE per frame (zeros when the camera tilts with the stage).
    tau_alt: the same tilt as measured frame by frame (when tau is the smooth one from the table log): a frame in which
    the drop is lost is levelled again by it.
    Returns (records, baseline). Record: frame, ok, fit, message, x_left, x_right, left, right, width_px, height_px,
    volume_px3, x_center, area_px. ok: the contact points were found; fit: also the contact angles (when the edge
    cannot be fitted, the contact points come from the outline and the angles are nan)."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise IOError("cannot open " + str(path))
    n = len(tau)
    tau = np.asarray(tau, float).copy()
    good = np.isfinite(tau)
    if good.any():
        tau = np.interp(np.arange(n), np.flatnonzero(good), tau[good])
    else:
        tau[:] = 0.0
    turn = pivot is not None and np.nanmax(np.abs(tau)) > 0.05
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    alt = None
    if tau_alt is not None and turn:
        alt = np.full(n, np.nan)
        a_ = np.asarray(tau_alt, float)[:n]
        alt[:len(a_)] = a_

    def level(f, i, angle=None):
        g = cca.to_gray(f)
        a = tau[i] if angle is None else angle
        if not turn or abs(a) < 1e-3:
            return g
        return cv2.warpAffine(g, level_matrix(a, pivot), (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_CONSTANT, borderValue=int(np.percentile(g, 95)))

    def in_view(i, pts, angle=None, margin=EDGE_MARGIN):
        """Are these points of the levelled frame inside what the camera saw (margin px from its edge)? Levelling
        turns parts of the picture out and fills the corners that come in: a drop cut there only seems to move."""
        a = tau[i] if angle is None else angle
        q = level_to_image(pts, a, pivot) if (turn and abs(a) >= 1e-3) else np.asarray(pts, float).reshape(-1, 2)
        return bool(np.all((q[:, 0] >= margin) & (q[:, 0] <= W - 1 - margin) &
                           (q[:, 1] >= margin) & (q[:, 1] <= H - 1 - margin)))

    if baseline is None:                    # the sample surface, from frames before the stage turns
        still = [i for i in range(min(n, 60)) if abs(tau[i]) < 0.3][:8] or [0]
        frames = [level(f, i) for i, f in zip(still, _read_frames(path, still))]
        if roi is not None:
            x1, y1, x2, y2 = [int(v) for v in roi]
            b = cca.find_surface_frames([f[y1:y2, x1:x2] for f in frames])
            if b is not None:
                mm, cc = cca._shift_baseline(b, x2 - x1, x1, y1)
                b = (mm * W / 2.0 + cc, mm)
        else:
            b = cca.find_surface_frames(frames)
        if b is None:
            cap.release()
            raise ValueError("Sample surface not found in the first frames: crop around the drop with some of the "
                             "sample below it")
        baseline = b
    end = n if until is None else min(n, until)
    recs = []
    hint, last_w, lost = None, None, 0
    widths = []                             # base of the last good frames: last_w is their median
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    for i in range(end):
        if stop is not None and stop():
            break
        ok, f = cap.read()
        if not ok:
            break
        g = level(f, i)

        def contact(base_i):
            r = cca.measure(g, base_i, method, x_hint=hint, roi=roi)
            if r["ok"]:
                return r, (r["contact_left"][0], r["contact_right"][0]), r["message"]
            if (hint is not None and last_w and r["message"].startswith(FIT_FALLBACK)
                    and r["foot_left"] is not None and r["foot_right"] is not None
                    and 0.5 * last_w <= r["foot_right"][0] - r["foot_left"][0] <= 3.0 * last_w):
                # the drop is there but its edge cannot be fitted (a sliding drop drawn out, with a very low rear
                # angle, or blurred): its contact points from the outline alone, without contact angles
                return r, (r["foot_left"][0], r["foot_right"][0]), "contact points from the outline (%s)" % r["message"]
            return r, None, r["message"]
        r, xs, msg = contact(baseline)
        used = None                         # the angle this frame was levelled by, when not tau[i]
        if xs is None and hint is not None and alt is not None and np.isfinite(alt[i]) and abs(alt[i] - tau[i]) > 0.1:
            # a frame levelled by the smooth table angle can be off the true tilt in the picture (the stage shakes):
            # the sample surface is then not on the baseline and swallows the foot of the drop. Level it by the
            # tilt measured in the picture instead.
            g_keep = g
            g = level(f, i, alt[i])
            r2, xs2, msg2 = contact(baseline)
            if xs2 is not None:
                r, xs, msg = r2, xs2, (msg2 + "; " if msg2 else "") + "levelled by the tilt in the picture"
                used = alt[i]
            else:
                g = g_keep
        if xs is not None:
            m_, c_ = cca.baseline_line(baseline, W)
            feet = [[x, m_ * x + c_] for x in xs]
            if not in_view(i, feet, used):
                xs, msg = None, OUT_OF_VIEW
        xc = (xs[0] + xs[1]) / 2.0 if xs is not None else r["x_center"]
        if xs is not None and hint is not None and last_w and abs(xc - hint) > 0.8 * last_w:
            xs, msg = None, "another object (jumped {:.0f} px)".format(xc - hint)
        if xs is not None and last_w and lost < 5 and not (0.6 * last_w <= xs[1] - xs[0] <= 1.7 * last_w):
            # a base that halves or doubles from one frame to the next is a wrong outline, not the drop; taking it as
            # the reference would make every later right frame look like a jump (DSA30 T5 of 2026-11-25, frame 11)
            xs, msg = None, "wrong outline (base {:.0f} px, was {:.0f} px)".format(xs[1] - xs[0], last_w)
        fitted = xs is not None and bool(r["ok"]) and not msg.startswith("contact points from the outline")
        rec = dict(frame=i, ok=xs is not None, fit=fitted, message=msg, x_left=float("nan"), x_right=float("nan"),
                   left=r["left"] if fitted else float("nan"), right=r["right"] if fitted else float("nan"),
                   width_px=(xs[1] - xs[0]) if xs is not None else r["width_px"], height_px=r["height_px"],
                   volume_px3=r["volume_px3"], x_center=xc, area_px=r["area_px"])
        if xs is not None:
            rec["x_left"], rec["x_right"] = float(xs[0]), float(xs[1])
            widths = (widths if lost < 5 else [])[-4:] + [rec["width_px"]]
            hint, last_w, lost = xc, float(np.median(widths)), 0
        elif hint is not None:
            lost += 1
        recs.append(rec)
        if on_frame is not None:
            on_frame(i, g, r)
        if progress is not None:
            progress((i + 1) / max(1, end))
        if hint is not None and lost >= 15:
            break                           # the drop has gone
    cap.release()
    return recs, baseline


REF_FRAMES = 5                          # a contact point has moved when it is thr px past the median of the 5 frames before
ABSENT = ("No drop", "Drop outline too small", "Too small", "Drop touches", "another object")   # messages: no drop seen
FIT_FALLBACK = ("Fit failed", "Not a drop shape", "Poor fit")    # the drop is there, its edge could not be fitted
ROLL_OFF_MM = 1.0                       # ISO 19403-7: roll-off once both three-phase points have moved at least 1 mm
ROLL_OFF_BASE = 0.25                    # no scale: 1 mm taken as this part of the base (10-20 uL drops: 3.5-5 mm)


def rest_records(recs, tilt_abs):
    """Records of the drop at rest before the stage turns (tilt < 0.5 deg), with fitted contact angles."""
    ok = [r for r in recs if r["ok"] and r.get("fit", True)]
    return [r for r in ok if np.isfinite(tilt_abs[r["frame"]]) and tilt_abs[r["frame"]] < 0.5][:30] or ok[:5]


def find_onset(recs, tilt_abs, downhill, thr_px=None, roll_px=None):
    """When the drop starts to slide.

    rolloff (the sliding angle, ISO 19403-7): the first frame in which BOTH contact points (three-phase points) are
    at least roll_px (1 mm) downhill of where they were at rest, and still are in the next 2 frames. A drop that only
    deforms, creeps a little and stops, or whose rear recedes while the front stays pinned, has not rolled off.
    The first moves, for the record: a contact point has moved in the first frame in which it is more than thr px
    downhill of the median of the REF_FRAMES good frames before it, and stays there for the next 3 frames. Comparing
    with the frames just before (not with the first frame) lets the small slow drift of a levelled picture pass (a
    pivot or tilt a little off moves every point of the sample by a few px over 30 deg).
    rear_move / front_move: the first move of each contact point. rear: the frame from which BOTH have moved (the
    drop depins; the front usually goes first). lost: the drop vanished between two frames (then rolloff = rear).
    steady: the first frame (from rear on) from which the rear keeps moving (at least 1 px per frame) as long as it is
    tracked; a drop that creeps, stops and then slides away has steady later than rear.
    Returns dict(rolloff, rolloff_rear, rolloff_front, roll_px, rear, front, rear_move, front_move, steady, thr,
    x0_rear, x0_front, w0, noise, lost)."""
    ok = [r for r in recs if r["ok"]]
    out = dict(rolloff=None, rolloff_rear=None, rolloff_front=None, roll_px=float("nan"), rear=None, front=None,
               rear_move=None, front_move=None, steady=None, thr=float("nan"), x0_rear=float("nan"),
               x0_front=float("nan"), w0=float("nan"), noise=float("nan"), lost=False)
    if len(ok) < 4:
        return out
    rear_key, front_key = ("x_left", "x_right") if downhill > 0 else ("x_right", "x_left")
    rest = rest_records(recs, tilt_abs)
    xr = np.array([r[rear_key] for r in rest])
    xf = np.array([r[front_key] for r in rest])
    out["x0_rear"], out["x0_front"] = float(np.median(xr)), float(np.median(xf))
    noise = 1.4826 * float(np.median(np.abs(xr - np.median(xr))))
    w0 = float(np.median([r["width_px"] for r in rest]))
    thr = thr_px if thr_px else max(2.0, 0.02 * w0, 4.0 * noise)
    out["thr"], out["noise"], out["w0"] = thr, noise, w0
    out["roll_px"] = roll_px = float(roll_px) if roll_px else ROLL_OFF_BASE * w0
    byf = {r["frame"]: r for r in recs}
    last = recs[-1]["frame"] if recs else 0

    def good_records(key):
        # frames in which this contact point is far (> 3 thr and > 10 % of the base) from the median of the 3 good
        # frames on each side are a wrong outline (the needle, a reflection), not a move: leave them out
        x_all = np.array([r[key] for r in ok])
        big = max(3.0 * thr, 0.1 * w0)
        bad = set()
        for j in range(1, len(ok) - 1):
            # as many neighbours on each side (up to 3): the last frames of a fast slide are not taken as bad
            k = min(3, j, len(ok) - 1 - j)
            nb = np.r_[x_all[j - k:j], x_all[j + 1:j + 1 + k]]
            if abs(x_all[j] - np.median(nb)) > big:
                bad.add(ok[j]["frame"])
        return [r for r in ok if r["frame"] not in bad], bad

    def first_past(key, x0):
        use, _ = good_records(key)
        for j, r in enumerate(use):
            if downhill * (r[key] - x0) >= roll_px and all(downhill * (q[key] - x0) >= roll_px for q in use[j + 1:j + 3]):
                return r["frame"]
        return None

    def first_move(key):
        use, bad = good_records(key)
        xs = np.array([r[key] for r in use])
        for j in range(3, len(use)):             # at least 3 frames before it: one bad frame does not move the median
            ref = float(np.median(xs[max(0, j - REF_FRAMES):j]))
            r = use[j]
            if downhill * (r[key] - ref) <= thr:
                continue
            nxt = [byf[k] for k in range(r["frame"] + 1, min(last, r["frame"] + 3) + 1) if k in byf]
            if all((not q["ok"]) or q["frame"] in bad or downhill * (q[key] - ref) > thr for q in nxt):
                return r["frame"]
        return None
    out["rear_move"] = first_move(rear_key)
    out["front_move"] = first_move(front_key)
    if out["rear_move"] is not None and out["front_move"] is not None:
        out["rear"] = max(out["rear_move"], out["front_move"])
        out["front"] = out["front_move"]
        # steady: rear speed (median of 3) >= 1 px/frame from there to the last frame the drop is tracked
        use, _ = good_records(rear_key)
        fr = np.array([r["frame"] for r in use], float)
        xs = np.array([r[rear_key] for r in use])
        v = np.r_[0.0, downhill * np.diff(xs) / np.maximum(1.0, np.diff(fr))]
        vm = np.array([np.median(v[max(1, k - 1):k + 2]) if k else 0.0 for k in range(len(v))])
        j0 = int(np.searchsorted(fr, out["rear"]))
        vmin = max(1.0, 0.3 * thr)
        for s in range(j0, len(use)):
            if np.all(vm[s:] >= vmin):
                out["steady"] = int(fr[s])
                break
    if out["rear"] is None and ok:          # rolled off between two frames: the first frame without the drop
        after = [r for r in recs if r["frame"] > ok[-1]["frame"]]
        gone = [r for r in after if r["message"].startswith(ABSENT)]
        if (after and np.isfinite(tilt_abs[after[0]["frame"]]) and tilt_abs[after[0]["frame"]] > 0.5
                and len(after) >= 3 and len(gone) >= 0.6 * len(after)):
            out["rear"] = out["steady"] = after[0]["frame"]
            out["lost"] = True
    out["rolloff_rear"] = first_past(rear_key, out["x0_rear"])
    out["rolloff_front"] = first_past(front_key, out["x0_front"])
    if out["rolloff_rear"] is not None and out["rolloff_front"] is not None:
        out["rolloff"] = max(out["rolloff_rear"], out["rolloff_front"])
    elif out["lost"]:
        out["rolloff"] = out["rear"]
    return out


def read_info(path):
    """The _info.json that DSA Camera writes next to the video (dict, or {} when there is none)."""
    p = video_base(path) + "_info.json"
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


NEEDLE_FRAMES = 5                       # the needle is measured on this many first frames (the stage still level)


def needle_width(gray, roi=None):
    """Width in px of the needle that comes into the picture from the top (a dark vertical bar on a bright
    background), measured to a fraction of a pixel on its rows above the drop. dict(w_px, xl, xr, y0, y1) or None.
    roi (x1, y1, x2, y2): when several dark bars touch the top, the one nearest the crop box is the needle."""
    g = cv2.GaussianBlur(gray, (3, 3), 0).astype(float)
    H, W = g.shape
    band = g[: max(20, H // 3)]
    lo, hi = np.percentile(band, 0.5), np.median(band)        # the needle is a small part of the top: the median is
    if hi - lo < 40:                                              # the background; else the bright part of the band
        hi = np.percentile(band, 95)
    if hi - lo < 40:
        return None
    thr = 0.5 * (lo + hi)
    dark = g < thr
    k = max(10, H // 20)
    colfrac = dark[2:2 + k].mean(axis=0)
    cols = np.flatnonzero(colfrac > 0.9)
    if len(cols) == 0:
        return None
    runs = [r for r in np.split(cols, np.flatnonzero(np.diff(cols) > 1) + 1)
            if len(r) >= 4 and r[0] > 0 and r[-1] < W - 1 and len(r) < 0.5 * W]
    if not runs:
        return None
    if roi is not None:
        xm = 0.5 * (roi[0] + roi[2])
        run = min(runs, key=lambda r: abs(0.5 * (r[0] + r[-1]) - xm))
    else:
        run = max(runs, key=len)
    xc = int(round(0.5 * (run[0] + run[-1])))
    w0 = run[-1] - run[0] + 1

    def run_at(y):
        if not dark[y, xc]:
            return None
        i0 = xc
        while i0 > 0 and dark[y, i0 - 1]:
            i0 -= 1
        i1 = xc
        while i1 < W - 1 and dark[y, i1 + 1]:
            i1 += 1
        return i0, i1

    y_end, widens = None, False
    for y in range(2, H):
        r = run_at(y)
        if r is None:
            y_end = y
            break
        if r[1] - r[0] + 1 > 1.2 * w0:
            y_end, widens = y, True
            break
    if y_end is None:
        return None
    y0, y1 = 3, y_end - (max(5, int(0.75 * w0)) if widens else 3)
    if y1 - y0 < 10:
        return None
    ws = []
    for y in range(y0, y1):
        r = run_at(y)
        if r is None or r[0] == 0 or r[1] == W - 1:
            continue
        i0, i1 = r
        line = g[y]
        a, b = line[i0 - 1], line[i0]
        xl = (i0 - 1) + ((a - thr) / (a - b) if a != b else 0.5)
        a, b = line[i1], line[i1 + 1]
        xr = i1 + ((a - thr) / (a - b) if a != b else 0.5)
        ws.append(xr - xl)
    if len(ws) < 10:
        return None
    w = float(np.median(ws))
    if w < 4 or np.std(ws) > 0.15 * w:
        return None
    return dict(w_px=w, xl=float(xc - w / 2), xr=float(xc + w / 2), y0=int(y0), y1=int(y1))


def needle_scale(path, od_mm, roi=None, frames=NEEDLE_FRAMES):
    """px per mm from the needle OD (mm) and its width in the first frames of the video. dict(px_per_mm, w_px, xl,
    xr, y0, y1, frames) or None when the needle is not in the picture."""
    cap = cv2.VideoCapture(path)
    got = []
    try:
        for i in range(frames):
            ok, f = cap.read()
            if not ok:
                break
            gray = f if f.ndim == 2 else cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
            m = needle_width(gray, roi)
            if m is not None:
                got.append(m)
    finally:
        cap.release()
    if not got:
        return None
    m = dict(got[len(got) // 2])
    m["w_px"] = float(np.median([q["w_px"] for q in got]))
    m.update(px_per_mm=m["w_px"] / float(od_mm), od_mm=float(od_mm), frames=len(got))
    return m


def drop_scale(path, recs, tilt_abs, scale=None, needle=None):
    """px per mm, and where it came from: given, the needle (needle_scale), the calibration in _info.json
    (px_per_mm), or the drop itself: its volume in px3 at rest (a sessile drop turned about its axis) against the
    dosed volume in _info.json (1 uL = 1 mm3; 5 % off in volume is 1.7 % off in scale). (None, '') when none of these
    is there."""
    if scale:
        return float(scale), "given"
    if needle:
        return needle["px_per_mm"], "from the needle (%g mm = %.1f px)" % (needle["od_mm"], needle["w_px"])
    info = read_info(path)
    s = info.get("px_per_mm")
    if isinstance(s, (int, float)) and s > 0:
        return float(s), "calibration in _info.json"
    vol = (info.get("dosing_method") or {}).get("volume_ul")
    if isinstance(vol, (int, float)) and vol > 0:
        v = [r["volume_px3"] for r in rest_records(recs, tilt_abs) if np.isfinite(r.get("volume_px3", np.nan))]
        if v and np.median(v) > 0:
            return float((np.median(v) / vol) ** (1.0 / 3.0)), "from the drop volume (%g uL)" % vol
    return None, ""


def furmidge(sa_deg, theta_a, theta_r, w_mm, vol_ul, gamma_mnm, rho_kgm3=997.0):
    """Furmidge balance: m g sin(SA) = k gamma w (cos theta_R - cos theta_A). Returns dict(f_grav_uN, f_ret_uN, k)."""
    fg = rho_kgm3 * vol_ul * 1e-9 * G * math.sin(math.radians(sa_deg))
    dc = math.cos(math.radians(theta_r)) - math.cos(math.radians(theta_a))
    fr = gamma_mnm * 1e-3 * w_mm * 1e-3 * dc
    return dict(f_grav_uN=fg * 1e6, f_ret_uN=fr * 1e6, k=fg / fr if fr > 0 else float("nan"))


# ---------------------------------------------------------------------------------------------------- all
def analyse(path, source="Auto", strip=None, side="auto", speed=None, t_start=0.0, fit_lo=FIT_LO, fit_hi=FIT_HI,
            contact=False, track_method="Polynomial", angle_method="Young-Laplace L/R", roi=None, scale=None,
            gamma=None, rho=997.0, progress=None, stop=None, on_frame=None, on_contact=None, needle_od=None):
    """Sliding angle of one video. scale: px per mm; needle_od: mm, for px per mm from the needle in the first frames
    (when no scale is given); gamma: mN/m; rho: kg/m3 (both only for the Furmidge check).
    Returns a result dict (see summary_lines and write_csv for what is in it)."""
    t0 = time.perf_counter()
    prog = (lambda p: progress(p * (0.5 if contact else 1.0))) if progress else None
    sc = scan_video(path, strip, side, want_lines=source != "Speed", progress=prog, stop=stop, on_frame=on_frame)
    n, fps = sc["n"], sc["fps"]
    if n < 5:
        raise ValueError("The video has fewer than 5 frames")
    log_t, log_a = read_log(path)
    t = log_t[:n] if log_t is not None and len(log_t) >= n and np.all(np.isfinite(log_t[:n])) else np.arange(n) / fps
    warn = []
    tau, phi0 = unwrap_tilt(sc["phi"])
    pic_seen = bool(np.isfinite(tau).sum() > 0.5 * n and np.nanmax(np.abs(tau)) >= MIN_TILT_SEEN)
    log_ok = log_a is not None and len(log_a) >= n
    log_moves = log_ok and float(np.nanmax(log_a[:n]) - np.nanmin(log_a[:n])) >= MIN_TILT_SEEN
    src = source
    if source == "Auto":
        src = "Table log" if log_moves else ("Picture" if pic_seen else ("Speed" if speed else None))
        if src is None:
            raise ValueError("The stage does not turn in the picture and there is no table angle in _times.csv "
                             "(the camera tilts with the stage?): choose 'Speed' and enter the speed and start time")
    if src == "Picture":
        if not pic_seen:
            raise ValueError("No stage line that turns was found in the picture (strip %d px on the %s and top)"
                             % (sc["strip"], sc["side"]))
        theta = np.abs(tau)
    elif src == "Table log":
        if not log_ok:
            raise ValueError("No table_deg column in %s_times.csv" % os.path.basename(video_base(path)))
        a = log_a[:n]
        k = np.isfinite(a)
        theta = np.abs(np.interp(np.arange(n), np.flatnonzero(k), a[k]) - a[k][0])
    elif src == "Speed":
        if not speed:
            raise ValueError("Enter the speed of the stage (deg/s)")
        theta = np.clip(float(speed) * (t - float(t_start)), 0.0, None)
    else:
        raise ValueError("unknown angle source " + str(source))
    fit = fit_speed(t, theta, fit_lo, fit_hi)
    if fit is None:
        raise ValueError("The stage does not turn past %.1f deg in this video" % fit_lo)
    if src == "Table log" and pic_seen:
        d = np.abs(np.abs(tau) - theta)
        if np.nanmax(d) > 1.0:
            warn.append("The tilt in the picture differs from the table log by up to %.1f deg: check the strip"
                        % np.nanmax(d))
    if fit["max_res"] > 0.5 and src != "Speed":
        warn.append("The tilt is not a straight line in time (up to %.2f deg off): the stage speed is not constant"
                    % fit["max_res"])
    res = dict(path=path, n=n, fps=fps, W=sc["W"], H=sc["H"], strip=sc["strip"], side=sc["side"], source=src,
               t=t, tau=tau, phi0=phi0, theta=theta, cx=sc["cx"], cy=sc["cy"], line_n=sc["line_n"],
               line_rms=sc["line_rms"], bright=sc["bright"] / (sc["W"] * sc["H"]), fit=fit, pic_seen=pic_seen,
               scale=scale, gamma=gamma, rho=rho, warnings=warn, contact=None)
    res["events"] = brightness_events(sc["bright"], fps, sc["H"], sc["W"])
    res["event"] = len(res["events"]) - 1 if res["events"] else None    # the last one, as in v2.2
    if res["events"]:
        big = int(np.argmax([e["jump"] for e in res["events"]]))
        if big != res["event"]:
            warn.append("The last brightness jump (frame %d) is not the largest one (frame %d): check which one is "
                        "the drop leaving" % (res["events"][-1]["frame"] + 1, res["events"][big]["frame"] + 1))
    else:
        warn.append("No brightness jump found: the drop did not leave the picture?")

    if contact and not (stop is not None and stop()):
        tau_pic = tau if pic_seen else np.zeros(n)
        phi_ref = phi0
        if pic_seen and src == "Table log":
            sm = picture_tilt_from_log(tau, theta)
            if sm is not None:
                tau_pic, off = sm
                phi_ref = phi0 + off
        pivot, piv_rms = pivot_from_lines(tau_pic, phi_ref, sc["cx"], sc["cy"]) if pic_seen else (None, float("nan"))
        if pic_seen and pivot is None:
            warn.append("The pivot of the stage was not found: contact lines are not levelled")
        until = None
        if res["event"] is not None:
            until = min(n, res["events"][res["event"]]["frame"] + int(fps) + 5)
        cprog = (lambda p: progress(0.5 + 0.5 * p)) if progress else None
        recs, base = track_contact_lines(path, tau_pic, pivot, track_method, roi, until=until, progress=cprog,
                                         stop=stop, on_frame=on_contact, tau_alt=tau if tau_pic is not tau else None)
        okr = [r for r in recs if r["ok"]]
        downhill = 0
        if pic_seen:
            k = [r["frame"] for r in okr]
            tt = np.nanmedian(tau[k[-5:]]) if k else 0.0
            downhill = 1 if tt > 0 else -1
        if downhill == 0 and len(okr) >= 4:
            downhill = 1 if okr[-1]["x_center"] >= okr[0]["x_center"] else -1
        downhill = downhill or 1
        nd = None
        if not scale and needle_od:
            nd = needle_scale(path, needle_od, roi)
            if nd is None:
                warn.append("Needle OD %g mm given, but no needle was found coming in from the top of the first frames:"
                            " px/mm from _info.json or the drop volume instead" % needle_od)
        px_mm, scale_src = drop_scale(path, recs, theta, scale, nd)
        on = find_onset(recs, theta, downhill, roll_px=ROLL_OFF_MM * px_mm if px_mm else None)
        if not px_mm:
            scale_src = "no scale: 1 mm taken as %g of the base (%.0f px)" % (ROLL_OFF_BASE, on["roll_px"])
            if okr:
                warn.append("No px/mm (none given, none in _info.json, no drop volume): the roll-off distance of 1 mm "
                            "was taken as %g of the drop base" % ROLL_OFF_BASE)
        out_fr = next((q["frame"] for q in recs if q["message"] == OUT_OF_VIEW), None)
        c = dict(recs=recs, baseline=base, pivot=pivot, pivot_rms=piv_rms, tau_pic=tau_pic, downhill=downhill,
                 onset=on, method=track_method, angle_method=angle_method, px_per_mm=px_mm, scale_source=scale_src,
                 needle=nd if scale_src.startswith("from the needle") else None,
                 out_of_view=out_fr, out_of_view_deg=float(theta[out_fr]) if out_fr is not None else float("nan"))
        if out_fr is not None and (on["rolloff"] is None or on["rolloff"] > out_fr):
            warn.append("From frame %d (%.1f deg) the drop is partly out of the picture (the turning stage takes it "
                        "out of view): the contact line was followed only up to there. Zoom out or put the drop nearer "
                        "the pivot of the stage" % (out_fr + 1, theta[out_fr]))
        if on["rear"] is not None:
            # angles just before the drop moves: the selected fit on the last 3 frames with the drop at rest
            before = [r for r in okr if r["frame"] < on["rear"]][-3:]
            frames = _read_frames(path, [r["frame"] for r in before])
            vals = []
            for r, f in zip(before, frames):
                g = cca.to_gray(f)
                if pivot is not None and abs(tau_pic[r["frame"]]) > 1e-3:
                    g = cv2.warpAffine(g, level_matrix(tau_pic[r["frame"]], pivot), (sc["W"], sc["H"]),
                                       flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT,
                                       borderValue=int(np.percentile(g, 95)))
                m = cca.measure(g, base, angle_method, x_hint=r["x_center"], roi=roi)
                if m["ok"]:
                    vals.append((m["left"], m["right"], m["width_px"], m["volume_px3"]))
            if vals:
                v = np.median(np.array(vals), axis=0)
                front, rear = (v[1], v[0]) if downhill > 0 else (v[0], v[1])
                c.update(theta_adv=float(front), theta_rec=float(rear), cah=float(front - rear), w_px=float(v[2]),
                         vol_px3=float(v[3]))
            else:
                warn.append("The contact angles before sliding could not be fitted with %s" % angle_method)
        elif on["rear_move"] is not None or on["front_move"] is not None:
            which, k = (("rear", on["rear_move"]) if on["rear_move"] is not None else ("front", on["front_move"]))
            warn.append("Only the %s contact line moved (from frame %d, %.1f deg); the %s one stayed pinned: the drop "
                        "did not slide" % (which, k + 1, float(theta[k]), "front" if which == "rear" else "rear"))
        elif not okr:
            warn.append("No drop was found on the sample: crop around the drop with some of the sample below it")
        elif out_fr is None:
            warn.append("The drop was not seen to move: crop around the drop with some of the sample below it")
        if on["rear"] is not None and on["rolloff"] is None and out_fr is None:
            last_ok = okr[-1]["frame"] if okr else 0
            warn.append("Both contact lines moved (from frame %d, %.1f deg) but did not both get %.1f mm (%.0f px) from "
                        "where they were before the drop was lost (frame %d): no roll-off angle"
                        % (on["rear"] + 1, float(theta[on["rear"]]), ROLL_OFF_MM, on["roll_px"], last_ok + 1))
        nfb = sum(1 for r in okr if not r.get("fit", True))
        if nfb:
            warn.append("In %d frame(s) the edge of the drop could not be fitted: its contact points there come from the "
                        "outline alone" % nfb)
        res["contact"] = c
    set_event(res, res["event"])
    res["seconds"] = time.perf_counter() - t0
    return res


def theta_at(res, frame):
    """Tilt at a frame from the straight line (as in the paper) and as measured in that frame."""
    f = res["fit"]
    t = res["t"][frame]
    return f["speed"] * t + f["c"], float(res["theta"][frame])


def set_event(res, k):
    """Use brightness event k (index into res['events']) and work out the sliding angles again."""
    res["event"] = k
    res["sa_bright"] = res["sa_bright_frame"] = res["t_S"] = float("nan")
    res["slide_frame"] = None
    if k is not None and res["events"]:
        fr = res["events"][k]["frame"]
        res["slide_frame"] = fr
        res["t_S"] = float(res["t"][fr])
        res["sa_bright"], res["sa_bright_frame"] = theta_at(res, fr)
    c = res.get("contact")
    if c:
        on = c["onset"]
        for key in ("rolloff", "rear", "front", "rear_move", "steady"):
            c["sa_" + key] = c["sa_%s_frame" % key] = c["t_" + key] = float("nan")
            c["sa_%s_before" % key] = float("nan")
            if on.get(key) is not None:
                c["t_" + key] = float(res["t"][on[key]])
                c["sa_" + key], c["sa_%s_frame" % key] = theta_at(res, on[key])
                c["sa_%s_before" % key] = theta_at(res, max(0, on[key] - 1))[0]   # last frame still at rest
        c["furmidge"] = None
        s, gm = res.get("scale") or c.get("px_per_mm"), res.get("gamma")
        if s and gm and np.isfinite(c.get("sa_rear", np.nan)) and "theta_adv" in c:
            c["w_mm"] = c["w_px"] / s
            c["vol_ul"] = c["vol_px3"] / s ** 3
            c["furmidge"] = furmidge(c["sa_rear"], c["theta_adv"], c["theta_rec"], c["w_mm"], c["vol_ul"], gm,
                                     res.get("rho") or 997.0)
    reported_sa(res)
    return res


def reported_sa(res):
    """The one sliding angle to report: the ISO 19403-7 roll-off of the contact line when it was tracked, else the
    brightness jump (the published method). Sets res['sa'], res['sa_method'], res['sa_frame'] (index or None)."""
    c = res.get("contact")
    res["sa"], res["sa_frame"] = float("nan"), None
    if c:
        on = c["onset"]
        if on.get("rolloff") is not None:
            res["sa"], res["sa_frame"] = c["sa_rolloff"], on["rolloff"]
            res["sa_method"] = "contact line, ISO 19403-7 (both three-phase points moved %.1f mm)" % ROLL_OFF_MM
        else:
            out = c.get("out_of_view")
            gone = ("went out of the picture at %.1f deg" % c["out_of_view_deg"] if out is not None
                    else "was lost")
            if on.get("rear") is not None:
                res["sa_method"] = ("contact line: both lines moved but not %.1f mm before the drop %s, no roll-off"
                                    % (ROLL_OFF_MM, gone))
            elif on.get("rear_move") is not None or on.get("front_move") is not None:
                res["sa_method"] = "contact line: one line stayed pinned, the drop did not slide"
                if out is not None:
                    res["sa_method"] += " before it went out of the picture at %.1f deg" % c["out_of_view_deg"]
            elif out is not None:
                res["sa_method"] = ("contact line: the drop did not move before it went out of the picture at %.1f deg"
                                    % c["out_of_view_deg"])
            elif not any(q["ok"] for q in c["recs"]):
                res["sa_method"] = "contact line: no drop found on the sample"
            else:
                res["sa_method"] = "contact line: the drop was not seen to move"
    elif res.get("slide_frame") is not None:
        res["sa"], res["sa_frame"] = res["sa_bright"], res["slide_frame"]
        res["sa_method"] = "brightness jump (published method; reads high for drops that slide slowly)"
    else:
        res["sa_method"] = "brightness: no jump found"
    return res


# ---------------------------------------------------------------------------------------------------- output
def headline(res):
    """One line: the sliding angle and how it was found."""
    if "sa" not in res:
        reported_sa(res)
    if np.isfinite(res["sa"]):
        return "SLIDING ANGLE SA = %.2f deg (frame %d) - %s" % (res["sa"], res["sa_frame"] + 1, res["sa_method"])
    return "SLIDING ANGLE: none - %s" % res["sa_method"]


def summary_lines(res):
    f = res["fit"]
    L = [headline(res),
         "Tilt from: %s%s" % (res["source"], (" (strip %d px, %s side and top)" % (res["strip"], res["side"]))
                                              if res["source"] == "Picture" else ""),
         "Stage: %.3f deg/s = %.3f deg/frame, lag %.2f s, R2 %.5f, s.d. %.3f deg (%d frames)"
         % (f["speed"], f["speed"] / res["fps"], f["lag"], f["r2"], f["sd"], f["n"])]
    if res.get("slide_frame") is not None:
        L.append("Brightness (published method): drop leaves at frame %d, t_S = %.3f s -> SA = %.2f deg "
                 "(measured in that frame %.2f deg)" % (res["slide_frame"] + 1, res["t_S"], res["sa_bright"],
                                                        res["sa_bright_frame"]))
    c = res.get("contact")
    if c:
        on = c["onset"]
        mm = "%.1f mm = %.0f px" % (ROLL_OFF_MM, on["roll_px"]) if c.get("px_per_mm") else "%.0f px" % on["roll_px"]
        scale_txt = ("%.1f px/mm, %s" % (c["px_per_mm"], c["scale_source"]) if c.get("px_per_mm")
                     else c.get("scale_source", ""))
        if on.get("rolloff") is not None:
            L.append("Contact line (ISO 19403-7: both three-phase points moved %s; %s): roll-off at frame %d, "
                     "t = %.3f s -> SA = %.2f deg (one frame before: %.2f deg)%s"
                     % (mm, scale_txt, on["rolloff"] + 1, c["t_rolloff"], c["sa_rolloff"], c["sa_rolloff_before"],
                        " (drop lost between two frames)" if on["lost"] else ""))
        elif on["rear"] is not None:
            L.append("Contact line: no roll-off (both points did not get %s from where they were; %s)" % (mm, scale_txt))
        if on["rear"] is not None and not on["lost"]:
            L.append("  first moves: front at frame %d (%.2f deg), rear at frame %d (%.2f deg) -> both moving from "
                     "%.2f deg (at rest one frame before: %.2f deg)"
                     % (on["front"] + 1, c["sa_front"], on["rear_move"] + 1, c["sa_rear_move"], c["sa_rear"],
                        c["sa_rear_before"]))
        if on.get("steady") is not None and on["steady"] != on["rear"]:
            L.append("  the drop crept, then keeps sliding from frame %d -> %.2f deg" % (on["steady"] + 1,
                                                                                       c["sa_steady"]))
        if "theta_adv" in c:
            L.append("  before sliding (%s): advancing %.1f deg, receding %.1f deg, hysteresis %.1f deg"
                     % (c["angle_method"], c["theta_adv"], c["theta_rec"], c["cah"]))
        fm = c.get("furmidge")
        if fm:
            L.append("  Furmidge: m g sin(SA) = %.1f uN, gamma w (cos thR - cos thA) = %.1f uN -> k = %.2f "
                     "(base %.2f mm, volume %.1f uL)" % (fm["f_grav_uN"], fm["f_ret_uN"], fm["k"], c["w_mm"],
                                                          c["vol_ul"]))
    for w in res["warnings"]:
        L.append("! " + w)
    return L


def write_csv(res, f):
    c = res.get("contact")
    byf = {r["frame"]: r for r in c["recs"]} if c else {}
    fit = res["fit"]
    with open(f, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["# DropYod sliding angle", os.path.basename(res["path"])])
        for line in summary_lines(res):
            w.writerow(["# " + line])
        w.writerow(["frame", "t_s", "tilt_deg", "tilt_fit_deg", "tilt_picture_signed_deg", "line_points",
                    "line_rms_px", "brightness_mean", "contact_ok", "x_left_px", "x_right_px", "theta_left_deg",
                    "theta_right_deg", "base_px"])

        def g(v, d=4):
            return "" if v is None or (isinstance(v, float) and not math.isfinite(v)) else round(float(v), d)
        for i in range(res["n"]):
            r = byf.get(i)
            row = [i + 1, g(res["t"][i]), g(res["theta"][i]), g(fit["speed"] * res["t"][i] + fit["c"]),
                   g(res["tau"][i]), int(res["line_n"][i]), g(res["line_rms"][i], 3), g(res["bright"][i], 3)]
            if r is not None:
                row += [int(r["ok"]), g(r["x_left"], 2), g(r["x_right"], 2), g(r["left"], 2) if r["ok"] else "",
                        g(r["right"], 2) if r["ok"] else "", g(r["width_px"], 2) if r["ok"] else ""]
            else:
                row += [""] * 6
            w.writerow(row)


BATCH_COLS = ("video", "sa_deg", "sa_method", "sa_frame", "tilt_source", "speed_deg_s", "iso_rolloff_deg",
              "both_lines_move_deg", "keeps_sliding_deg", "brightness_sa_deg", "advancing_deg", "receding_deg",
              "hysteresis_deg", "px_per_mm", "scale_source", "frames", "seconds", "warnings", "error")


def batch_row(path, res=None, error=""):
    """One row of the table of several videos (keys BATCH_COLS)."""
    row = dict.fromkeys(BATCH_COLS, "")
    row["video"] = os.path.basename(path)
    row["error"] = error
    if res is None:
        return row
    if "sa" not in res:
        reported_sa(res)
    num = lambda v, d=2: "" if v is None or not np.isfinite(v) else round(float(v), d)
    c = res.get("contact") or {}
    row.update(sa_deg=num(res["sa"]), sa_method=res["sa_method"],
               sa_frame="" if res["sa_frame"] is None else res["sa_frame"] + 1, tilt_source=res["source"],
               speed_deg_s=num(res["fit"]["speed"], 4), brightness_sa_deg=num(res.get("sa_bright")),
               frames=res["n"], seconds=num(res.get("seconds"), 1), warnings=" | ".join(res["warnings"]))
    if c:
        row.update(iso_rolloff_deg=num(c.get("sa_rolloff")), both_lines_move_deg=num(c.get("sa_rear")),
                   keeps_sliding_deg=num(c.get("sa_steady")), advancing_deg=num(c.get("theta_adv"), 1),
                   receding_deg=num(c.get("theta_rec"), 1), hysteresis_deg=num(c.get("cah"), 1),
                   px_per_mm=num(c.get("px_per_mm"), 2), scale_source=c.get("scale_source", ""))
    return row


def analyse_many(paths, progress=None, stop=None, on_result=None, **kw):
    """analyse() for several videos with the same settings. A video that fails gives a row with its error and the
    others go on. on_result(k, path, res_or_None, error) after each. Returns a list of (path, res or None, error)."""
    out = []
    n = max(1, len(paths))
    for k, p in enumerate(paths):
        if stop is not None and stop():
            break
        sub = (lambda q, k=k: progress((k + q) / n)) if progress else None
        try:
            r, err = analyse(p, progress=sub, stop=stop, **kw), ""
        except Exception as e:
            r, err = None, str(e) or e.__class__.__name__
        out.append((p, r, err))
        if on_result is not None:
            on_result(k, p, r, err)
    if progress:
        progress(1.0)
    return out


def write_batch_csv(results, f):
    """The table of several videos: one row each (BATCH_COLS)."""
    with open(f, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=BATCH_COLS)
        w.writeheader()
        for p, r, err in results:
            w.writerow(batch_row(p, r, err))


def draw_frame(bgr, res, i):
    """The frame with the stage line (blue), the tilt, and the contact points (yellow) when tracked."""
    im = cv2.cvtColor(bgr, cv2.COLOR_GRAY2BGR) if bgr.ndim == 2 else bgr.copy()
    h, w = im.shape[:2]
    if res["source"] != "Speed" and np.isfinite(res["cx"][i]):
        a = math.radians(res["phi0"] + res["tau"][i])
        u = np.array([math.cos(a), math.sin(a)]) * (w + h)
        p0 = np.array([res["cx"][i], res["cy"][i]])
        cv2.line(im, tuple(int(v) for v in p0 - u), tuple(int(v) for v in p0 + u), (255, 121, 41), 2, cv2.LINE_AA)
    c = res.get("contact")
    nd = c.get("needle") if c else None
    if nd and i < NEEDLE_FRAMES:
        ym = int(round(0.5 * (nd["y0"] + nd["y1"])))
        cv2.line(im, (int(nd["xl"]) - 3, ym), (int(round(nd["xr"])) + 3, ym), (40, 40, 230), 2, cv2.LINE_AA)
        cv2.putText(im, "needle %.1f px = %g mm" % (nd["w_px"], nd["od_mm"]), (int(round(nd["xr"])) + 8, ym + 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (40, 40, 230), 1, cv2.LINE_AA)
    if c:
        r = next((q for q in c["recs"] if q["frame"] == i), None)
        if r is not None and r["ok"]:
            m, cc = cca.baseline_line(c["baseline"], w)
            pts = np.array([[r["x_left"], m * r["x_left"] + cc], [r["x_right"], m * r["x_right"] + cc]])
            if c["pivot"] is not None:
                pts = level_to_image(pts, c["tau_pic"][i], c["pivot"])
            for x, y in pts:
                cv2.circle(im, (int(round(x)), int(round(y))), 5, (0, 235, 255), -1)
    txt = "frame %d  t %.2f s  tilt %.2f deg" % (i + 1, res["t"][i], res["theta"][i])
    if "sa" not in res:
        reported_sa(res)
    if res.get("sa_frame") is not None and i >= res["sa_frame"]:
        txt += "   SA %.1f deg" % res["sa"]
    fs = max(0.5, w / 1100.0)
    cv2.putText(im, txt, (10, int(30 * fs + 6)), cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 255, 255), 4, cv2.LINE_AA)
    cv2.putText(im, txt, (10, int(30 * fs + 6)), cv2.FONT_HERSHEY_SIMPLEX, fs, (40, 0, 200), 2, cv2.LINE_AA)
    return im


# ---------------------------------------------------------------------------------------------------- tests
def synthetic_tilt_video(path, sa=30.0, speed=4.0, lag=0.4, fps=25.0, tilt_max=60.0, W=684, H=536,
                         pivot=(220.0, 380.0), surface_y=330.0, drop_x=330.0, base=150.0, theta0=75.0, k_def=0.4,
                         accel=4000.0, stage_end=470.0, camera_tilts=False, noise=2.0, seed=0, ss=2, stripe=None,
                         log=False, px_per_mm=None, needle=None):
    """A tilting-stage video for tests: a dark stage that turns about `pivot` at `speed` deg/s (from t = lag) up to
    tilt_max, with a drop on it. Before SA the contact points stay put while the front angle grows and the rear one
    falls (theta0 +- k_def * tilt). At SA the drop slides downhill with `accel` px/s2 and vanishes once its centre
    passes the end of the stage. camera_tilts: the camera turns with the stage (nothing turns in the picture) and the
    table angle is written to <video>_times.csv (table_deg), as DSA Camera does; log: write it also when the stage
    turns in the picture. stripe: (depth, thickness) px of a bright band inside the stage below its surface (a glass
    slide on a dark holder, as on the DSA30 of 2026-11-25). px_per_mm: also write <video>_info.json with this
    calibration, as DSA Camera does. needle: (x centre, width, bottom y) px of a needle from the top of the picture
    (it does not turn). Returns the true slide time."""
    rng = np.random.default_rng(seed)
    t_slide = lag + sa / speed
    t_end = lag + tilt_max / speed + 1.5
    n = int(round(t_end * fps))
    wr = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), fps, (W, H), False)
    try:
        wr.set(cv2.VIDEOWRITER_PROP_QUALITY, 100)
    except Exception:
        pass
    yy, xx = np.mgrid[0:H * ss, 0:W * ss] / ss + (0.5 / ss - 0.5)
    px, py = pivot
    rows = []
    for i in range(n):
        t = i / fps
        tau = float(np.clip(speed * (t - lag), 0.0, tilt_max))
        a = 0.0 if camera_tilts else math.radians(tau)
        c, s = math.cos(a), math.sin(a)
        dx, dy = xx - px, yy - py                  # frame-0 coordinates q = P + R(-a) (p - P)
        qx = px + c * dx + s * dy
        qy = py - s * dx + c * dy
        v = surface_y - qy                         # height above the surface
        dark = v < 0
        if stripe is not None:
            dark &= ~((v <= -stripe[0]) & (v > -stripe[0] - stripe[1]))
        th_eff = min(tau, sa)
        tf, tr = math.radians(theta0 + k_def * th_eff), math.radians(theta0 - k_def * th_eff)
        shift = 0.5 * accel * (t - t_slide) ** 2 if t > t_slide else 0.0
        xc = drop_x + shift
        if xc <= stage_end:
            tr2, tf2 = math.tan(tr / 2), math.tan(tf / 2)
            al = base * tf2 / (tr2 + tf2)          # rear half width (same height on both sides)
            ar = base - al
            hgt = al * tr2
            x_apex = xc - base / 2 + al
            du = qx - x_apex
            drop = np.zeros_like(dark)
            for side, th, half in ((-1, tr, al), (1, tf, ar)):
                R = hgt / (1 - math.cos(th))
                m = (np.sign(du) == side) | (du == 0)
                prof = hgt - R + np.sqrt(np.clip(R * R - du ** 2, 0, None))
                drop |= m & (np.abs(du) <= half) & (v >= 0) & (v <= prof)
            dark |= drop
        if needle is not None:
            dark |= (np.abs(xx - needle[0]) <= needle[1] / 2.0) & (yy <= needle[2])
        img = np.where(dark, 25.0, 200.0).reshape(H, ss, W, ss).mean(axis=(1, 3))
        img = cv2.GaussianBlur(img, (0, 0), 1.0) + rng.normal(0, noise, img.shape)
        wr.write(np.clip(img, 0, 255).astype(np.uint8))
        rows.append((i, t, tau))
    wr.release()
    if camera_tilts or log:
        with open(video_base(path) + "_times.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["frame", "time_s", "table_deg"])
            for i, t, tau in rows:
                w.writerow([i, "%.4f" % t, "%.4f" % tau])
    if px_per_mm:
        with open(video_base(path) + "_info.json", "w", encoding="utf-8") as fh:
            json.dump(dict(sample="synthetic", px_per_mm=float(px_per_mm), type="video"), fh)
    return t_slide


# ---------------------------------------------------------------------------------------------------- command line
def main(argv=None):
    """python dropyod_sa.py [--contact] [--source Auto] [--scale PX_PER_MM] [--csv table.csv] video [video ...]
    Wildcards work (also on Windows). Prints the summary of each video; --csv writes one row per video."""
    import argparse
    import glob
    ap = argparse.ArgumentParser(prog="dropyod_sa", description="DropYod sliding angle of tilting-stage videos")
    ap.add_argument("videos", nargs="+", help="video files (wildcards allowed)")
    ap.add_argument("--contact", action="store_true", help="track the contact line (ISO 19403-7 roll-off)")
    ap.add_argument("--source", default="Auto", choices=SOURCES, help="where the tilt comes from")
    ap.add_argument("--speed", type=float, help="stage speed deg/s (source Speed)")
    ap.add_argument("--t-start", type=float, default=0.0, help="time the stage starts, s (source Speed)")
    ap.add_argument("--scale", type=float, help="px per mm (else the needle, _info.json or the drop volume)")
    ap.add_argument("--needle", type=float, help="needle OD mm: px per mm from the needle in the first frames")
    ap.add_argument("--csv", help="write the table of all videos here")
    a = ap.parse_args(argv)
    paths = []
    for v in a.videos:
        hits = sorted(glob.glob(v))
        paths += hits if hits else [v]
    paths = [p for p in paths if not p.lower().endswith((".csv", ".json"))]

    def show(k, p, r, err):
        print("== %s" % os.path.basename(p))
        print("   error: " + err if r is None else "\n".join("   " + s for s in summary_lines(r)))
    res = analyse_many(paths, on_result=show, source=a.source, speed=a.speed, t_start=a.t_start,
                       contact=a.contact, scale=a.scale, needle_od=a.needle)
    if a.csv:
        write_batch_csv(res, a.csv)
        print("table written to " + a.csv)
    return 0 if all(r is not None for _, r, _ in res) else 1


if __name__ == "__main__":
    raise SystemExit(main())
