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


def test_reflected_light_does_not_pull_the_fit():
    """Notches in the edge as in the videos of the lab (right shoulder, left side): γ stays, and they are left out."""
    for scale, bo in ((112.0, 0.18), (50.0, 0.18), (112.0, 0.13)):
        img, _t = cpd.synthetic_drop_image(gamma=72.0, bo=bo, od_mm=0.5, px_per_mm=scale, seed=1)
        clean = cpd.profile(img, 0.5, px_per_mm=scale)
        res0, _s = cpd.fit_profile(clean)
        assert res0["skipped"] < 0.05, res0["skipped"]
        p = dict(clean); z = (p["y_apex"] - p["y"]) / (p["xr"] - p["xl"]).max()
        notch = lambda c, w, d: d * np.exp(-0.5 * ((z - c) / w) ** 2)
        up = min(1.04, 0.88 * z.max())                      # the rows next to the needle are not fitted at all
        p["xr"] = p["xr"] - notch(up, 0.02, 4.0)
        p["xl"] = p["xl"] + notch(0.46, 0.01, 1.0) + notch(0.55, 0.01, 1.0) + notch(0.64, 0.01, 1.0)
        res, _s = cpd.fit_profile(p)
        assert abs(res["gamma_fit"] - res0["gamma_fit"]) < 0.4, (scale, bo, res["gamma_fit"], res0["gamma_fit"])
        assert abs(res["DE_px"] - res0["DE_px"]) < 0.3 and abs(res["S"] - res0["S"]) < 0.005
        assert 0.03 < res["skipped"] < 0.3 and len(cpd.overlay_points(p, res)["skipped"]) >= 3
        worst = np.argmax(notch(up, 0.02, 4.0))
        assert not p["used_r"][worst] and p["used_l"][worst]


def test_a_bad_outline_is_still_a_poor_fit():
    """An outline that is no hanging drop: leaving points out must not make it look like a good one."""
    img, _t = cpd.synthetic_drop_image(gamma=72.0, bo=0.18, od_mm=0.5, px_per_mm=112.0, seed=1)
    p = cpd.profile(img, 0.5, px_per_mm=112.0); z = np.linspace(0, 1, len(p["y"]))
    p["xr"] = p["xr"] + 12 * np.sin(9 * z); p["xl"] = p["xl"] + 9 * np.cos(14 * z)
    assert cpd.fit_profile(p)[0]["rms_px"] > 1.5


def test_shared_outlines_are_as_good():
    for bo in np.linspace(0.031, 0.5, 60):
        (x, z), (xe, ze) = cpd.outline(bo), cpd.ba_profile(bo)
        for up, most in ((ze < 2.0, 1e-6), (ze < 2.6, 3e-4)):              # the drop, and the sharp neck of a small one
            assert np.abs(np.interp(ze[up], z, x) - xe[up]).max() < most, bo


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


def growing(lives, fps=5.0, wait=0, bare=100.0):
    """Row of the lowest point in a video: a bare needle for `wait` frames, then drops of the given lives (frames)."""
    tip = [bare] * wait
    for n in lives:
        tip += list(bare + 10 + 200 * np.sqrt(np.arange(n) / 100.0))
    return np.arange(len(tip)) / fps, np.array(tip)


def test_cut_drops():
    t, tip = growing([100, 100, 100, 40], wait=200)      # the video ends while the fourth drop is still small
    tip[250] = np.nan                                    # one frame without light
    drops, left = cpd.cut_drops(t, tip)
    assert [(d["i0"], d["i1"], d["fell"]) for d in drops][1:] == [(300, 399, True), (400, 499, True)] and left == 1, (drops, left)
    assert 199 <= drops[0]["i0"] <= 201 and drops[0]["i1"] == 299      # the wait of the bare needle is not its life
    k = cpd.life_frames(drops[1], t)
    assert k[0] == 375 and k[-1] == 394
    # few frames per drop, and none of them at 75-95 %: the nearest one counts
    t, tip = growing([4, 4, 4]); drops, left = cpd.cut_drops(t, tip * 1.0)
    assert len(drops) == 3 and all(len(cpd.life_frames(d, t)) == 1 for d in drops)
    still, left = cpd.cut_drops(np.arange(50) / 5.0, 200.0 + np.arange(50) % 2)
    assert len(still) == 1 and not still[0]["fell"] and left == 0       # a drop that hangs still is one drop
    assert cpd.cut_drops([], []) == ([], 0) and cpd.cut_drops([0, 1, 2], [np.nan] * 3) == ([], 0)


def test_drop_results_count_drops_not_frames():
    t, tip = growing([100, 100, 400]); drops, _left = cpd.cut_drops(t, tip)
    recs = []
    for j, d in enumerate(drops):
        for i in cpd.life_frames(d, t):
            recs.append(dict(t=t[i], drop=j, ok=True, gamma=[70.0, 72.0, 77.0][j], DE_mm=2.5, Bo=0.2))
    recs.append(dict(t=0.0, drop=None, ok=True, gamma=20.0, DE_mm=1.0, Bo=0.01))      # another frame: not in the result
    recs[0]["ok"], recs[0]["gamma"] = False, float("nan")
    res, tot = cpd.drop_results(recs, drops)
    assert tot["nd"] == 3 and abs(tot["mean"] - 73.0) < 1e-9 and abs(tot["sd"] - np.std([70, 72, 77], ddof=1)) < 1e-9
    assert tot["n"] == len(recs) - 2 and tot["mean_frames"] > 74      # the long drop has most of the frames
    assert cpd.drop_results([], [])[1]["nd"] == 0


def test_measure_drops_from_a_video():
    """Drops of known gamma that grow and fall; the light is blocked in one frame: all found, and the picture of all
    frames still shows the largest drop."""
    import os, tempfile, cv2
    sizes = [0.04, 0.07, 0.10, 0.13, 0.15, 0.16, 0.17, 0.18]
    imgs = []
    for bo in sizes:
        im, _t = cpd.synthetic_drop_image(gamma=72.0, bo=bo, od_mm=0.5, px_per_mm=50.0, seed=4)
        ns = cpd.needle_scale(im, 0.5); x0 = 210 - int((ns["xl"] + ns["xr"]) / 2)
        c = np.full((420, 420), int(np.percentile(im, 90)), np.uint8)
        c[:im.shape[0], x0:x0 + im.shape[1]] = im
        imgs.append(c)
    path = os.path.join(tempfile.mkdtemp(), "drops.avi")
    w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 4.0, (420, 420))
    for n, k in enumerate(k for _d in range(3) for k in range(len(sizes)) for _h in range(2)):
        w.write(cv2.cvtColor(imgs[k] if n != 20 else np.full((420, 420), 5, np.uint8), cv2.COLOR_GRAY2BGR))
    w.release()
    scan = cpd.scan_video(path, picture=True)
    assert np.isnan(scan["tip"][20]) and scan["picture"].mean() > 100
    box = cpd.crop_box(scan, (420, 420))
    assert cpd.needle_in_crop(imgs[-1][box[1]:box[3], box[0]:box[2]]) == "", box
    m = cpd.measure_drops(path, box, 0.5)
    assert m["totals"]["nd"] == 3 and abs(m["totals"]["mean"] - 72.0) < 1.5, m["totals"]
    assert len(m["records"]) < scan["n"] / 2 and m["length_mm"] is not None
    assert len(cpd.measure_drops(path, box, 0.5, whole=True)["records"]) == scan["n"]


def test_outlier_rejection():
    recs = [dict(label="a", conc_mM=1.0, gamma_fit=v, DE_mm=3.0, S=0.7, rms_px=0.5, t=i) for i, v in enumerate([50.1, 50.3, 49.8, 50.0, 58.0, 50.2, 49.9])]
    r = cpd.summarise(recs, 1.5, 3.0)[0]
    assert r["n_rejected"] == 1 and abs(r["gamma"] - 50.05) < 0.05


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok  ", name)
    print("all tests passed")
