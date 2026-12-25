"""Regression tests for the pendant-drop engine (no GUI needed).
Run:  python test_dropix_pd.py        (or: pytest test_dropix_pd.py)
A synthetic drop of known surface tension is rasterised, blurred and made noisy, and the engine must
return the input value; the isotherm tools are checked on a synthetic isotherm.
"""
import numpy as np
import dropix_pd as cpd


def test_full_fit_recovers_surface_tension():
    for gamma, bo, scale in [(72.0, 0.30, 200.0), (72.0, 0.28, 120.0), (40.0, 0.30, 200.0), (55.0, 0.25, 260.0)]:
        img, true = cpd.synthetic_drop_image(gamma=gamma, bo=bo, px_per_mm=scale, seed=1)
        res, prof = cpd.analyse_image(img, 1.239, 997.0)
        err = 100 * (res["gamma_fit"] / gamma - 1)
        assert abs(err) < 1.5, "gamma %.2f for input %.1f (%.2f %%) at %.0f px/mm" % (res["gamma_fit"], gamma, err, scale)
        assert abs(res["px_per_mm"] / scale - 1) < 0.01, "needle scale %.2f vs %.1f" % (res["px_per_mm"], scale)
        assert res["rms_px"] < 1.0


def test_outline_is_exact():
    """The fast outline against a slow one with very tight tolerances, over the Bond numbers of real drops."""
    import math
    from scipy.integrate import solve_ivp
    for bo in (0.03, 0.08, 0.2, 0.35, 0.6):
        def rhs(s, y):
            return [math.cos(y[2]), math.sin(y[2]), 2.0 - bo * y[1] - math.sin(y[2]) / y[0]]
        x, z = cpd.ba_profile(bo)
        ref = solve_ivp(rhs, (1e-4, 3.0), [1e-4, 5e-9, 1e-4], method="DOP853", dense_output=True, rtol=1e-12, atol=1e-13)
        xr, zr, phi = ref.sol(np.linspace(0.002, 3.0, 4000))
        up = (phi < math.radians(150)) & (zr < 0.98 * z.max()) & (np.cumsum(phi > math.radians(150)) == 0)
        assert np.abs(np.interp(zr[up], z, x) - xr[up]).max() < 1e-4, bo


def test_two_diameter_constants():
    img, true = cpd.synthetic_drop_image(gamma=72.0, bo=0.30, px_per_mm=250.0, seed=2)
    res, prof = cpd.analyse_image(img, 1.239, 997.0)
    assert abs(res["gamma_A_exact"] / 72.0 - 1) < 0.03                 # corrected constants: within 3 %
    assert 0.03 < res["gamma_A_goy"] / 72.0 - 1 < 0.10                # transcribed constants: 3-10 % high


def test_two_line_cmc_and_warnings():
    c = np.array([0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 15])
    cmc, slope, plat = 8.0, -14.0, 38.0
    g = np.where(c < cmc, plat + slope * np.log(c / cmc), plat) + np.random.default_rng(0).normal(0, 0.3, len(c))
    f = cpd.two_line_cmc(c, g)
    assert abs(f["cmc"] - cmc) < 0.6 and abs(f["slope"] - slope) < 1.0
    assert abs(f["Gmax"] - 14.0e-3 / (2 * 8.314 * 298.15) * 1e6) < 0.25
    assert cpd.isotherm_warnings(c, g, f) == []
    assert any("wrong order" in w for w in cpd.isotherm_warnings(c[::-1], g, None))
    f2 = dict(f); f2["plateau"] = 21.0
    assert any("scale" in w for w in cpd.isotherm_warnings(c, g - 17, f2))
    # the line above the CMC has a free slope and the points within 10 % of the CMC are not fitted
    g3 = np.where(c < cmc, plat + slope * np.log(c / cmc), plat - 3.0 * np.log(c / cmc))
    f3 = cpd.two_line_cmc(c, g3)
    assert abs(f3["cmc"] - cmc) < 0.1 and abs(f3["slope"] - slope) < 0.1 and abs(f3["slope2"] + 3.0) < 0.1 and abs(f3["plateau"] - plat) < 0.1
    assert f3["c_lo_end"] <= 0.9 * f3["cmc"] and f3["c_hi_start"] >= 1.1 * f3["cmc"]


def test_crop_must_show_the_needle():
    img, _true = cpd.synthetic_drop_image(gamma=72.0, bo=0.25, px_per_mm=60.0, seed=3)
    assert cpd.needle_in_crop(img) == ""
    ns = cpd.needle_scale(img, 1.239)
    assert cpd.needle_in_crop(img[int(ns["y_tip"]) + 5:]) != ""          # the drop alone
    assert cpd.needle_in_crop(img[:, (ns["xl"] + ns["xr"]) // 2:]) != ""  # half the drop
    assert cpd.needle_in_crop(np.full((200, 200), 250, np.uint8)) != ""  # nothing


def test_best_frame_takes_a_large_drop():
    """Two drops that grow and fall, then a third: the frame found is late in the life of a drop."""
    import os, tempfile, cv2
    sizes = [0.04, 0.06, 0.08, 0.10, 0.12, 0.14, 0.16, 0.18]
    imgs = []
    for bo in sizes:                                    # same needle, larger Bond number = larger drop
        im, _t = cpd.synthetic_drop_image(gamma=72.0, bo=bo, od_mm=0.5, px_per_mm=50.0, seed=4)
        ns = cpd.needle_scale(im, 0.5); x0 = 210 - int((ns["xl"] + ns["xr"]) / 2)
        c = np.full((420, 420), int(np.percentile(im, 90)), np.uint8)       # all needle tips are at the same row
        c[:im.shape[0], x0:x0 + im.shape[1]] = im
        imgs.append(c)
    path = os.path.join(tempfile.mkdtemp(), "drops.avi")
    w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 4.0, (420, 420))
    seq = [k for _drop in range(3) for k in range(len(sizes)) for _hold in range(2)]
    for k in seq:
        w.write(cv2.cvtColor(imgs[k], cv2.COLOR_GRAY2BGR))
    w.release()
    k = cpd.best_frame(path, 0.5)
    assert k is not None and seq[k] >= 5, "frame %s, size %s" % (k, None if k is None else seq[k])
    blank = os.path.join(os.path.dirname(path), "blank.avi")
    w = cv2.VideoWriter(blank, cv2.VideoWriter_fourcc(*"MJPG"), 4.0, (420, 420))
    for _i in range(10):
        w.write(np.full((420, 420, 3), 235, np.uint8))
    w.release()
    assert cpd.best_frame(blank, 0.5) is None


def test_every_frame_counts_large_drops_only():
    """gamma starts too low in each drop and jumps when it falls, as in a real video: only 80-95 % of life counts."""
    recs = []
    for n in range(4):
        life = 100 if n < 3 else 40                     # the video ends while the fourth drop is still small
        for k in range(life):
            a = k / 99.0
            recs.append(dict(t=len(recs) / 5.0, ok=True, gamma=60 + 12 * min(1, a / 0.7) + n, DE_mm=1.6 + 0.9 * a, Bo=0.2 * a))
        if n < 3:
            recs[-1]["gamma"] = 200.0
            recs.append(dict(t=len(recs) / 5.0, ok=False, gamma=float("nan"), DE_mm=float("nan"), Bo=float("nan")))
    d = cpd.drops_from_frames(recs)
    assert [round(x["gamma"], 6) for x in d] == [72.0, 73.0, 74.0], d
    one = cpd.drops_from_frames(recs[:100])
    assert len(one) == 1 and abs(one[0]["gamma"] - 72) < 1e-6
    still = [dict(t=k / 5.0, ok=True, gamma=50.0, DE_mm=2.5 + 0.01 * (k % 2), Bo=0.2) for k in range(50)]
    assert len(cpd.drops_from_frames(still)) == 1       # a drop that hangs still is one drop
    assert cpd.drops_from_frames([]) == []


def test_outlier_rejection():
    recs = [dict(label="a", conc_mM=1.0, gamma_fit=v, DE_mm=3.0, S=0.7, rms_px=0.5, t=i) for i, v in enumerate([50.1, 50.3, 49.8, 50.0, 58.0, 50.2, 49.9])]
    r = cpd.summarise(recs, 1.5, 3.0)[0]
    assert r["n_rejected"] == 1 and abs(r["gamma"] - 50.05) < 0.05


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok  ", name)
    print("all tests passed")
