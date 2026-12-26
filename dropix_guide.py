"""
dropix_guide.py — how each method works: a schematic, the main equations and a page to read more

The "How it works" card at the bottom of the results column shows, for the method chosen on the left, a schematic of
the measurement, two or three equations and one line of what is measured. "Read more" opens the full page in the
middle of the window: the idea, what DropIX does step by step, every equation with its symbols, the fits you can
choose, things to watch, and references. The pictures and equations are drawn with matplotlib (no image files).

Copyright (c) 2026 Teeranan Nongnual. PolyForm Noncommercial 1.0.0 (same as DropIX).
"""
import io
import json
import math
import os
import tkinter as tk

import customtkinter as ctk
import numpy as np
from matplotlib import mathtext
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Arc, FancyArrowPatch, Polygon, Rectangle
from PIL import Image

import dropix_theme as th

RENDER = 2.0                    # pictures are drawn at this many pixels per logical pixel (sharp on 4K screens)

# ----------------------------------------------------------------------------- the text of each method
GUIDE = {
    "CA": dict(
        what="A sessile drop on the sample. θ is the angle inside the liquid where the drop outline meets the "
             "baseline (the sample surface). Low θ: the liquid wets the surface; above 90°: it does not.",
        eqs=[(r"$\gamma_{SV} = \gamma_{SL} + \gamma_{LV}\,\cos\theta$", "Young: the three tensions at the contact line"),
             (r"$\Delta p = \gamma\left(\frac{1}{R_1}+\frac{1}{R_2}\right) = \Delta p_0 + \Delta\rho\,g\,z$",
              "Young–Laplace: the shape of the whole drop (gravity flattens large drops)"),
             (r"$\theta = 2\,\arctan\left(\frac{2h}{w}\right)$", "Height–width: a quick check for small drops")],
        steps=["Baseline: the edge of the dark sample, a straight line fitted to a fraction of a pixel (it may be "
               "tilted); or two points B1, B2 that you click.",
               "The picture is turned so that the baseline is level.",
               "Drop: the dark shape standing on the baseline. The bright reflection inside is filled; the needle "
               "and anything touching the foot are cut off.",
               "Edge points to a fraction of a pixel, along rows and columns (steep and flat drops alike).",
               "The fit you chose is put through the edge points; θ is read where it meets the baseline, on the left "
               "and on the right. θ over time: the same on up to 120 frames of the video."],
        symbols=[("θ", "contact angle, through the liquid (°)"),
                 ("γ_LV, γ_SL, γ_SV", "liquid–vapour, solid–liquid and solid–vapour tensions (mN/m)"),
                 ("R₁, R₂", "the two principal radii of curvature of the outline"),
                 ("Δp, Δp₀", "pressure step across the surface, at the apex"),
                 ("Δρ, g, z", "density difference, gravity, height from the apex"),
                 ("h, w", "height and base width of the drop")],
        fits_from=("dropix_ca", "METHOD_INFO"),
        tips=["Young–Laplace is right for any drop size; Circle, Ellipse and Height–width read low for large drops "
              "(a 130° drop: Ellipse about 6° low).",
              "Use L/R fits when the two sides differ (a tilted or pinned drop).",
              "Let some of the sample show below the drop, so the baseline can be found.",
              "θ over time falls as a drop evaporates or soaks in: read θ soon after placing the drop, or follow it."],
        refs=["T. Young, Phil. Trans. R. Soc. Lond. 95 (1805) 65.",
              "ISO 19403-2:2017 Paints and varnishes — Wettability — Part 2: Surface free energy by contact angle.",
              "Y. Yuan, T. R. Lee, Contact angle and wetting properties, in Surface Science Techniques, Springer 2013.",
              "A. F. Stalder et al., Colloids Surf. A 364 (2010) 72 (drop shape fits)."]),
    "ST": dict(
        what="A pendant drop hangs from a needle. Surface tension pulls it round, gravity pulls it long: from its "
             "shape and the density difference, γ is found. The needle OD gives the scale.",
        eqs=[(r"$\Delta p = \gamma\left(\frac{1}{R_1}+\frac{1}{R_2}\right) = \frac{2\gamma}{R_0} + \Delta\rho\,g\,z$",
              "Young–Laplace along the outline"),
             (r"$\gamma = \frac{\Delta\rho\,g\,R_0^{2}}{\beta}$", "fit of the whole outline gives R₀ and β"),
             (r"$\gamma = \frac{\Delta\rho\,g\,D_E^{2}}{H},\quad S = \frac{D_S}{D_E}$",
              "Two-diameter (selected plane): 1/H from S")],
        steps=["The frame: DropIX takes the largest drop, late in its life (90 % of the time to detach); change it if needed.",
               "Crop the drop together with a piece of the needle above it (at least as long as it is wide).",
               "Scale: the needle width is measured to a fraction of a pixel and set equal to its outer diameter.",
               "The outline of the drop, to a fraction of a pixel, on both sides.",
               "Young–Laplace fit: the equation is solved for apex radius R₀ and shape factor β and fitted to all "
               "edge points (least squares), without the pieces where reflected light makes a notch in the edge → γ. Two-diameter: D_E and D_S are read and 1/H = a·S^b.",
               "Every drop: its start and its fall are found from its lowest point; γ is the mean of the drops ± s.d., each at 75–95 % of its life. Batch: many videos → γ against ln c → CMC."],
        symbols=[("γ", "surface tension (mN/m)"),
                 ("Δρ", "density of the liquid minus that of the air (kg/m³)"),
                 ("g", "9.81 m/s²"),
                 ("R₀", "radius of curvature at the apex"),
                 ("β", "shape factor, Δρ g R₀² / γ (how much gravity stretches the drop)"),
                 ("D_E, D_S", "largest width, and width at height D_E above the apex"),
                 ("1/H", "from S: a·S^b with a = 0.3136, b = −2.636 (fit to the Bashforth–Adams tables)")],
        fits_from=("dropix_pd", "METHOD_INFO"),
        tips=["The drop must be large enough to be stretched by gravity (β above about 0.2): a small round drop "
              "gives γ with a large error.",
              "Enter the right needle OD and Δρ: γ goes with Δρ and with the square of the scale.",
              "Keep the needle vertical and the background evenly bright.",
              "Surfactants lower γ with time as they reach the surface: use Every drop with “Also the rest of each drop” to see it."],
        refs=["F. Bashforth, J. C. Adams, An Attempt to Test the Theories of Capillary Action, Cambridge 1883.",
              "J. M. Andreas, E. A. Hauser, W. B. Tucker, J. Phys. Chem. 42 (1938) 1001.",
              "J. D. Berry et al., J. Colloid Interface Sci. 454 (2015) 226 (pendant drop tensiometry).",
              "ISO 19403-3:2017 Paints and varnishes — Wettability — Part 3: Surface tension by the pendant drop."]),
    "SA": dict(
        what="A drop sits on a stage that tilts slowly. The sliding angle SA is the tilt at which the drop starts to "
             "move. Low SA: the drop rolls off easily (a slippery or self-cleaning surface).",
        eqs=[(r"$m\,g\,\sin\alpha = k\,\gamma\,w\,(\cos\theta_R - \cos\theta_A)$",
              "Furmidge: gravity along the stage against the pinning force"),
             (r"$\alpha(t) = v\,(t - t_0)$", "tilt of the stage against time (fitted)"),
             (r"$SA = \alpha$ when both contact points moved 1 mm", "ISO 19403-7 roll-off")],
        steps=["Tilt of every frame: the straight edge of the stage in a strip along the side and top of the picture "
               "(to a fraction of a degree), or the table log of DSA Camera, or speed × time.",
               "A straight line α = v (t − t₀) through the tilt gives the speed and the start.",
               "Brightness jump (published method): the frame where the picture changes most as the drop leaves.",
               "Contact line (ISO 19403-7): both three-phase points are followed; SA is the tilt when both have "
               "moved 1 mm downhill from where they were at rest.",
               "Just before sliding: advancing θ_A (front) and receding θ_R (rear) angles, and the Furmidge check."],
        symbols=[("α", "tilt of the stage (°); SA is α when the drop goes"),
                 ("m g", "weight of the drop (ρ × volume × g)"),
                 ("θ_A, θ_R", "advancing (front) and receding (rear) contact angles"),
                 ("w", "width of the drop base"),
                 ("k", "shape factor of the contact line (about 1 to π/2)"),
                 ("v, t₀", "speed and start time of the stage")],
        fits_from=("dropix_sa", "METHOD_INFO"),
        tips=["The 1 mm needs a scale: px/mm, the needle OD, the calibration in _info.json, or the dosed volume.",
              "Tilt slowly (1–5 °/s) and keep the drop well inside the picture as the stage turns.",
              "The same drop volume for every sample: SA falls as the drop gets heavier.",
              "A large gap between the brightness and the contact-line SA: the drop crept before it left."],
        refs=["T. Nongnual, S. Kaewpirom, N. Damnong, ACS Omega 7 (2022) 13178 (sliding angle from video).",
              "ISO 19403-7:2017 Paints and varnishes — Wettability — Part 7: Contact angle on a tilt stage.",
              "C. G. L. Furmidge, J. Colloid Sci. 17 (1962) 309.",
              "E. Pierce, F. J. Carmona, A. Amirfazli, Colloids Surf. A 323 (2008) 73."]),
}


def fits_of(mode):
    """(name, explanation) of every fit or way the method can use (from the method's own module)."""
    import importlib
    mod, attr = GUIDE[mode]["fits_from"]
    try:
        info = getattr(importlib.import_module(mod), attr)
    except Exception:
        return []
    out = [(k, v) for k, v in info.items()]
    if mode == "SA":
        try:
            import dropix_sa as sa
            names = {"contact": "Contact line (ISO 19403-7)", "brightness": "Brightness jump"}
            out = [(names.get(k, k), v) for k, v in out]
            out += [("Tilt from: " + k, v) for k, v in sa.SOURCE_INFO.items()]
        except Exception:
            pass
    return out


# ----------------------------------------------------------------------------- pictures
def _fig_to_image(fig):
    canvas = FigureCanvasAgg(fig)
    canvas.draw()
    return Image.frombuffer("RGBA", canvas.get_width_height(), canvas.buffer_rgba(), "raw", "RGBA", 0, 1).copy()


def ctk_image(im, scale=RENDER):
    """A CTkImage of a PIL picture drawn at `scale` pixels per logical pixel."""
    return ctk.CTkImage(light_image=im, dark_image=im, size=(max(1, int(im.width / scale)), max(1, int(im.height / scale))))


def equation_image(tex, size=14, color=None, scale=RENDER):
    buf = io.BytesIO()
    mathtext.math_to_image(tex, buf, dpi=int(72 * scale), format="png", color=color or th.INK,
                           prop=FontProperties(size=size))
    buf.seek(0)
    return Image.open(buf).convert("RGBA")


def _arrow(ax, p, q, color, lw=1.8, style="-|>", ms=12, ls="-"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=ms, color=color, lw=lw, linestyle=ls,
                                 shrinkA=0, shrinkB=0))


def _ca(ax, m):
    ink, tint = m["ink"], m["tint"]
    th_deg = 70.0
    t = math.radians(th_deg)
    a = 1.0
    R = a / math.sin(t)
    yc = -R * math.cos(t)
    u = np.linspace(-t, t, 200)
    xs, ys = R * np.sin(u), yc + R * np.cos(u)
    ax.add_patch(Rectangle((-1.9, -0.55), 3.8, 0.55, color="#CBD5E1", lw=0))
    ax.add_patch(Polygon(np.c_[xs, ys], closed=True, fc=tint, ec=ink, lw=2.2))
    ax.plot([-1.75, 1.75], [0, 0], color=th.INK_SOFT, lw=1.2, ls=(0, (5, 3)))
    ax.text(-1.75, 0.05, "baseline", color=th.INK_SOFT, fontsize=9, va="bottom")
    ax.text(0, 0.38, "liquid", color=ink, fontsize=10, ha="center")
    ax.text(1.45, 0.95, "vapour", color=th.INK_SOFT, fontsize=10, ha="center")
    ax.text(0, -0.33, "solid", color="#475569", fontsize=10, ha="center")
    cp = (a, 0.0)
    d = (-math.cos(t), math.sin(t))
    _arrow(ax, cp, (cp[0] + 0.85 * d[0], cp[1] + 0.85 * d[1]), m["tile"], lw=2.2)
    ax.text(cp[0] + 0.92 * d[0] - 0.05, cp[1] + 0.92 * d[1] + 0.03, r"$\gamma_{LV}$", fontsize=13, color=ink,
            ha="right")
    _arrow(ax, cp, (cp[0] - 0.75, -0.0), "#475569", lw=1.8)
    ax.text(cp[0] - 0.55, -0.17, r"$\gamma_{SL}$", fontsize=12, color="#334155", ha="center")
    _arrow(ax, cp, (cp[0] + 0.75, 0.0), "#475569", lw=1.8)
    ax.text(cp[0] + 0.55, -0.17, r"$\gamma_{SV}$", fontsize=12, color="#334155", ha="center")
    ax.add_patch(Arc(cp, 0.62, 0.62, theta1=180 - th_deg, theta2=180, color=th.INK, lw=1.6))
    mid = math.radians(180 - th_deg / 2)
    ax.text(cp[0] + 0.45 * math.cos(mid), cp[1] + 0.45 * math.sin(mid) - 0.02, r"$\theta$", fontsize=15,
            color=th.INK, ha="center", va="center")
    ax.set_xlim(-1.9, 1.9)
    ax.set_ylim(-0.55, 1.25)


def _st(ax, m):
    import dropix_pd as cpd
    ink, tint = m["ink"], m["tint"]
    bo = 0.33
    x, z = cpd.ba_profile(bo)
    dn = np.flatnonzero(np.diff(x) < 0)
    imax = int(dn[0]) if len(dn) else int(np.argmax(x))      # the equator: the first widest point from the apex
    xmax = float(x[imax])
    rn = 0.48 * xmax
    after = np.flatnonzero(x[imax:] <= rn)
    j = imax + int(after[0]) if len(after) else len(x) - 1
    x, z = x[: j + 1], z[: j + 1]
    top = float(z[-1])
    outline = np.r_[np.c_[x, z], np.c_[-x[::-1], z[::-1]]]
    nh = 0.9
    ax.add_patch(Rectangle((-rn, top - 0.02), 2 * rn, nh, fc="#94A3B8", ec="#475569", lw=1.4))
    ax.add_patch(Polygon(outline, closed=True, fc=tint, ec=ink, lw=2.2))
    # D_E
    ze = float(z[imax])
    _arrow(ax, (-xmax, ze), (xmax, ze), th.INK, lw=1.4, style="<|-|>", ms=9)
    ax.text(0, ze + 0.06, r"$D_E$", fontsize=13, ha="center", va="bottom", color=th.INK)
    # D_S at height D_E above the apex
    zs = 2 * xmax
    if zs < top:
        k = int(np.searchsorted(z[imax:], zs)) + imax if np.all(np.diff(z[imax:]) > 0) else int(np.argmin(abs(z - zs)))
        xs = float(np.interp(zs, z[imax:], x[imax:])) if np.all(np.diff(z[imax:]) > 0) else float(x[k])
        _arrow(ax, (-xs, zs), (xs, zs), "#475569", lw=1.2, style="<|-|>", ms=8)
        ax.text(0, zs + 0.05, r"$D_S$", fontsize=12, ha="center", va="bottom", color="#334155")
        ax.plot([xmax + 0.25, xmax + 0.25], [0, zs], color=th.INK_SOFT, lw=1)
        ax.plot([xmax + 0.18, xmax + 0.32], [0, 0], color=th.INK_SOFT, lw=1)
        ax.plot([xmax + 0.18, xmax + 0.32], [zs, zs], color=th.INK_SOFT, lw=1)
        ax.text(xmax + 0.32, zs / 2, r" $D_E$", fontsize=11, va="center", color=th.INK_SOFT)
    # R0 at the apex
    ax.add_patch(Arc((0, 1.0), 2.0, 2.0, theta1=235, theta2=305, color=m["tile"], lw=1.6, ls="--"))
    _arrow(ax, (0, 1.0), (math.cos(math.radians(-60)), 1.0 + math.sin(math.radians(-60))), m["tile"], lw=1.2, ms=8)
    ax.text(0.28, 0.42, r"$R_0$", fontsize=12, color=ink)
    ax.plot([0], [0], "o", color=th.INK, ms=4)
    ax.text(0.08, -0.12, "apex", fontsize=9, color=th.INK_SOFT, va="top")
    # needle OD
    yt = top + nh - 0.12
    _arrow(ax, (-rn, yt), (rn, yt), th.WHITE, lw=1.2, style="<|-|>", ms=7)
    ax.text(rn + 0.08, yt, "needle OD", fontsize=9, color=th.INK_SOFT, va="center")
    # gravity
    gx = -xmax - 0.45
    _arrow(ax, (gx, top), (gx, top - 0.7), th.INK, lw=1.6)
    ax.text(gx - 0.08, top - 0.35, "g", fontsize=13, color=th.INK, ha="right", va="center", style="italic")
    ax.set_xlim(-xmax - 0.8, xmax + 0.9)
    ax.set_ylim(-0.3, top + nh)


def _sa(ax, m):
    ink, tint = m["ink"], m["tint"]
    al = math.radians(24.0)
    c, s = math.cos(-al), math.sin(-al)

    def rot(p):
        p = np.asarray(p, float)
        return np.c_[c * p[..., 0] - s * p[..., 1], s * p[..., 0] + c * p[..., 1]] if p.ndim == 2 else \
            np.array([c * p[0] - s * p[1], s * p[0] + c * p[1]])
    piv = rot(np.array([-2.0, 0.0]))                      # the tilt, at the high end of the stage
    # stage
    ax.add_patch(Polygon(rot(np.array([[-2.0, 0], [2.3, 0], [2.3, -0.28], [-2.0, -0.28]])), closed=True,
                         fc="#CBD5E1", ec="#94A3B8", lw=1))
    # drop: rear (uphill, left) receding, front (downhill, right) advancing
    tr, tf = math.radians(52), math.radians(92)
    base = 1.25
    tr2, tf2 = math.tan(tr / 2), math.tan(tf / 2)
    a_l = base * tf2 / (tr2 + tf2)
    a_r = base - a_l
    h = a_l * tr2
    x0 = -0.35
    xap = x0 - base / 2 + a_l
    pts = []
    for side, tt, half in ((-1, tr, a_l), (1, tf, a_r)):
        R = h / (1 - math.cos(tt))
        du = np.linspace(0, half, 80) * side
        prof = h - R + np.sqrt(np.clip(R * R - du ** 2, 0, None))
        seg = np.c_[xap + du, prof]
        pts.append(seg[::-1] if side == -1 else seg)
    outline = np.r_[pts[0], pts[1]]
    ax.add_patch(Polygon(rot(outline), closed=True, fc=tint, ec=ink, lw=2.2))
    rear, front = np.array([xap - a_l, 0]), np.array([xap + a_r, 0])
    deg_rot = -math.degrees(al)
    ax.add_patch(Arc(rot(front), 0.5, 0.5, theta1=180 - math.degrees(tf) + deg_rot, theta2=180 + deg_rot, color=th.INK,
                     lw=1.4))
    p = rot(front + 0.34 * np.array([math.cos(math.radians(180 - math.degrees(tf) / 2)),
                                     math.sin(math.radians(180 - math.degrees(tf) / 2))]))
    ax.text(p[0] + 0.02, p[1] + 0.02, r"$\theta_A$", fontsize=12, color=th.INK, ha="center", va="center")
    ax.add_patch(Arc(rot(rear), 0.5, 0.5, theta1=deg_rot, theta2=math.degrees(tr) + deg_rot, color=th.INK, lw=1.4))
    p = rot(rear + 0.36 * np.array([math.cos(tr / 2), math.sin(tr / 2)]))
    ax.text(p[0] + 0.03, p[1], r"$\theta_R$", fontsize=12, color=th.INK, ha="center", va="center")
    # 1 mm downhill of the front, under the stage
    for q in (front, front + [0.7, 0]):
        ax.plot(*rot(np.array([q + [0, -0.3], q + [0, -0.5]])).T, color=ink, lw=1)
    _arrow(ax, rot(front + [0, -0.42]), rot(front + [0.7, -0.42]), ink, lw=1.2, style="<|-|>", ms=7)
    p = rot(front + [0.35, -0.5])
    ax.text(p[0], p[1], "1 mm", fontsize=9, color=ink, ha="center", va="top", rotation=deg_rot)
    # weight and its part along the stage
    cg = rot(np.array([xap, 0.35 * h]))
    _arrow(ax, cg, cg + [0, -0.85], th.INK, lw=1.8)
    ax.text(cg[0] - 0.08, cg[1] - 0.6, r"$mg$", fontsize=12, color=th.INK, ha="right")
    dirn = rot(np.array([1.0, 0.0]))
    ln = 0.85 * math.sin(al)
    _arrow(ax, cg, cg + dirn * ln * 1.6, m["tile"], lw=1.8, ls="--")
    ax.text(*(cg + dirn * ln * 1.6 + [0.08, 0.02]), r"$mg\,\sin\alpha$", fontsize=11, color=ink, va="bottom")
    # tilt
    ax.plot([piv[0], piv[0] + 0.95], [piv[1], piv[1]], color=th.INK_SOFT, lw=1.2, ls=(0, (5, 3)))
    ax.add_patch(Arc(piv, 1.4, 1.4, theta1=deg_rot, theta2=0, color=th.INK, lw=1.4))
    q = math.radians(deg_rot / 2)
    ax.text(piv[0] + 0.88 * math.cos(q), piv[1] + 0.88 * math.sin(q), r"$\alpha$", fontsize=14, color=th.INK,
            ha="center", va="center")
    ax.set_xlim(-2.1, 2.2)
    ax.set_ylim(-1.25, 1.0)


DRAW = {"CA": _ca, "ST": _st, "SA": _sa}


def schematic(mode, w=260, h=190, scale=RENDER):
    """The schematic of a method as a PIL picture of w x h logical pixels (drawn at `scale` times that)."""
    fig = Figure(figsize=(w / 100.0, h / 100.0), dpi=100 * scale)
    fig.patch.set_alpha(0)
    ax = fig.add_axes([0.01, 0.01, 0.98, 0.98])
    ax.set_aspect("equal")
    ax.axis("off")
    DRAW[mode](ax, th.MODES[mode])
    return _fig_to_image(fig)


# ----------------------------------------------------------------------------- remembered: the card open or closed
def _settings_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "DropIX", "settings.json")


def load_setting(key, default=None):
    p = _settings_path()
    if not os.path.exists(p):                     # settings saved before the rename to DropIX
        p = os.path.join(os.path.dirname(os.path.dirname(p)), "DropYod", "settings.json")
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh).get(key, default)
    except (OSError, ValueError, AttributeError):
        return default


def save_setting(key, value):
    p = _settings_path()
    try:
        d = {}
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                d = json.load(fh)
        d[key] = value
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=1)
    except (OSError, ValueError):
        pass


# ----------------------------------------------------------------------------- the card in the results column
class GuideCard(ctk.CTkFrame):
    """How it works: schematic, equations, one line, and Read more (on_more(mode))."""

    def __init__(self, master, on_more=None):
        super().__init__(master, fg_color=th.WHITE, corner_radius=th.RAD_CARD, border_width=th.BW,
                         border_color=th.CARD_EDGE)
        th.soft_shadow(self)
        self.on_more = on_more
        self.mode = None
        self._cache = {}
        head = tk.Frame(self, bg=th.WHITE, cursor="hand2")
        head.pack(fill=tk.X, padx=14, pady=(10, 6))
        self.tile = ctk.CTkLabel(head, text="", width=26, height=26, corner_radius=8)
        self.tile.pack(side=tk.LEFT)
        self.lbl_title = th.LLabel(head, text="How it works", font=th.F(th.SZ["title"], "bold"), text_color=th.INK)
        self.lbl_title.pack(side=tk.LEFT, padx=(10, 6))
        self.lbl_mode = th.LLabel(head, text="", font=th.F(th.SZ["small"]), text_color=th.INK_SOFT)
        self.lbl_mode.pack(side=tk.LEFT)
        self.lbl_fold = th.LLabel(head, text="", font=th.F(th.SZ["small"], "bold"), text_color=th.INK_SOFT)
        self.lbl_fold.pack(side=tk.RIGHT)
        for w in (head, self.tile, self.lbl_title, self.lbl_mode, self.lbl_fold):
            w.bind("<Button-1>", lambda e: self.toggle())
        self.body = tk.Frame(self, bg=th.WHITE)
        self.body.grid_columnconfigure(1, weight=1)
        self.pic = ctk.CTkLabel(self.body, text="", fg_color=th.PARCHMENT, corner_radius=th.RAD)
        self.right = tk.Frame(self.body, bg=th.WHITE)
        self.lbl_what = th.LLabel(self.right, text="", font=th.F(th.SZ["small"]), text_color=th.INK, anchor="w",
                                  justify="left", wraplength=330)
        self.lbl_what.pack(fill=tk.X, pady=(0, 6))
        self.eq_box = tk.Frame(self.right, bg=th.WHITE)
        self.eq_box.pack(fill=tk.X)
        self.btn_more = th.LButton(self, "📖  Read more", self._more, "outline", height=30)
        self.is_open = bool(load_setting("guide_open", True))
        self._stacked = None
        self.bind("<Configure>", self._on_size)
        self._apply_open()

    def _layout(self, stacked):
        if stacked == self._stacked:
            return
        self._stacked = stacked
        self.pic.grid_forget(); self.right.grid_forget()
        if stacked:
            self.pic.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
            self.right.grid(row=1, column=0, columnspan=2, sticky="ew")
        else:
            self.pic.grid(row=0, column=0, sticky="nw", padx=(0, 14))
            self.right.grid(row=0, column=1, sticky="new")

    def _on_size(self, e=None):
        w = self.winfo_width()
        if w > 1:
            w = w / th.EFF[0]                  # CustomTkinter sizes are in logical pixels
            self._layout(w < 600)
            wrap = max(200, (w - 40) if self._stacked else w - 375)
            self.lbl_what.configure(wraplength=wrap)

    def _apply_open(self):
        self.lbl_fold.configure(text="▾ hide" if self.is_open else "▸ show")
        if self.is_open:
            self.body.pack(fill=tk.X, padx=14, pady=(0, 8))
            self.btn_more.pack(fill=tk.X, padx=14, pady=(0, 12))
        else:
            self.body.pack_forget()
            self.btn_more.pack_forget()

    def toggle(self):
        self.is_open = not self.is_open
        save_setting("guide_open", self.is_open)
        self._apply_open()

    def _more(self):
        if self.on_more and self.mode:
            self.on_more(self.mode)

    def _images(self, mode):
        if mode not in self._cache:
            g = GUIDE[mode]
            pic = ctk_image(schematic(mode, 300, 215))
            eqs = [(ctk_image(equation_image(t, 17)), cap) for t, cap in g["eqs"]]
            self._cache[mode] = (pic, eqs)
        return self._cache[mode]

    def set_mode(self, mode):
        if mode == self.mode or mode not in GUIDE:
            return
        self.mode = mode
        m = th.MODES[mode]
        from dropix_steps import glyph_image
        self._glyph = glyph_image(m["icon"], m.get("on", th.WHITE), 16)
        self.tile.configure(image=self._glyph, fg_color=m["tile"])
        self.lbl_mode.configure(text=m["name"])
        pic, eqs = self._images(mode)
        self.pic.configure(image=pic)
        self.lbl_what.configure(text=GUIDE[mode]["what"])
        for w in self.eq_box.winfo_children():
            w.destroy()
        for img, cap in eqs:
            ctk.CTkLabel(self.eq_box, text="", image=img, anchor="w").pack(anchor="w", pady=(4, 0))
            th.LLabel(self.eq_box, text=cap, font=th.F(th.SZ["small"]), text_color=th.INK_SOFT,
                      anchor="w").pack(anchor="w", pady=(0, 2))
        self._on_size()


# ----------------------------------------------------------------------------- the page in the middle
class GuidePage(ctk.CTkScrollableFrame):
    """Everything about one method, to read: shown in the middle of the window by Read more."""

    def __init__(self, master, mode):
        super().__init__(master, fg_color=th.WHITE, corner_radius=0, scrollbar_button_color=th.SAND)
        self.mode = mode
        g, m = GUIDE[mode], th.MODES[mode]
        self._imgs = []
        S = th.SZ
        top = tk.Frame(self, bg=th.WHITE)
        top.pack(fill=tk.X, padx=16, pady=(8, 4))
        img = ctk_image(schematic(mode, 430, 310))
        self._imgs.append(img)
        ctk.CTkLabel(top, text="", image=img, fg_color=m["tint"], corner_radius=th.RAD).pack(side=tk.LEFT, anchor="n")
        side = tk.Frame(top, bg=th.WHITE)
        side.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(18, 0))
        th.LLabel(side, text=m["name"], font=th.F(S["title"] + 4, "bold"), text_color=m["ink"],
                  anchor="w").pack(fill=tk.X)
        self._wrap = [th.LLabel(side, text=g["what"], font=th.F(S["body"]), text_color=th.INK, anchor="w",
                                justify="left", wraplength=380)]
        self._wrap[-1].pack(fill=tk.X, pady=(6, 10))
        for t, cap in g["eqs"]:
            im = ctk_image(equation_image(t, 20))
            self._imgs.append(im)
            ctk.CTkLabel(side, text="", image=im, anchor="w").pack(anchor="w", pady=(4, 0))
            th.LLabel(side, text=cap, font=th.F(S["small"]), text_color=th.INK_SOFT, anchor="w").pack(anchor="w")

        self._section("How DropIX measures it")
        for k, s in enumerate(g["steps"], 1):
            self._item("%d." % k, s)
        self._section("Symbols")
        for a, b in g["symbols"]:
            self._item(a, b, bold=True)
        fits = fits_of(mode)
        if fits:
            self._section("What you can choose")
            for a, b in fits:
                self._item(a, b, bold=True)
        self._section("Good to know")
        for s in g["tips"]:
            self._item("•", s)
        self._section("References")
        for s in g["refs"]:
            self._item("•", s, soft=True)
        tk.Frame(self, bg=th.WHITE, height=16).pack()
        self.bind("<Configure>", self._on_size)

    def _section(self, title):
        f = tk.Frame(self, bg=th.WHITE)
        f.pack(fill=tk.X, padx=16, pady=(16, 4))
        th.LLabel(f, text=title, font=th.F(th.SZ["title"], "bold"), text_color=th.INK, anchor="w").pack(fill=tk.X)
        tk.Frame(f, bg=th.LINE, height=1).pack(fill=tk.X, pady=(4, 0))

    def _item(self, key, text, bold=False, soft=False):
        f = tk.Frame(self, bg=th.WHITE)
        f.pack(fill=tk.X, padx=16, pady=2)
        f.grid_columnconfigure(1, weight=1)
        th.LLabel(f, text=key, font=th.F(th.SZ["body"], "bold" if bold else "normal"), text_color=th.INK,
                  anchor="nw", justify="left", width=120 if bold else 24).grid(row=0, column=0,
                                                                                                sticky="nw")
        lb = th.LLabel(f, text=text, font=th.F(th.SZ["body"]), text_color=th.INK_SOFT if soft else th.INK,
                       anchor="nw", justify="left", wraplength=600)
        lb.grid(row=0, column=1, sticky="new", padx=(8, 0))
        self._wrap.append(lb)

    def _on_size(self, e=None):
        w = self.winfo_width()
        if w > 1:
            w = w / th.EFF[0]
            for lb in self._wrap[1:]:
                lb.configure(wraplength=max(240, w - 200))
            self._wrap[0].configure(wraplength=max(200, w - 500))
