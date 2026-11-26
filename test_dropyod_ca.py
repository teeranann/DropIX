"""Regression tests for the sessile-drop contact angle engine (no GUI needed).
Run:  python test_dropyod_ca.py        (or: pytest test_dropyod_ca.py)
Synthetic back-lit drops of known contact angle are rasterised, blurred and made noisy, and the engine must return
the input angle. Two kinds of drops: spherical caps (no gravity) and gravity-flattened Young-Laplace drops, which
is what real drops look like; on the latter only the Young-Laplace fit stays right at high angles.
"""
import math
import os
import tempfile

import cv2
import numpy as np

import dropyod_ca as ca


def test_young_laplace_on_flattened_drops():
    for bo in (0.5, 1.5):
        for th in (10, 20, 45, 70, 90, 110, 130, 150):
            wb = 400 if th <= 20 else (240 if th <= 110 else 170)
            img = ca.synthetic_sessile(th, bo, tilt_deg=1.0, seed=1, noise=3.0, wbase=wb)
            r = ca.measure(img, None, "Young-Laplace")
            assert r["ok"], (th, bo, r["message"])
            assert abs(r["mean"] - th) < 0.3, "Young-Laplace %.2f for %d deg (Bo %.1f)" % (r["mean"], th, bo)


def test_local_fits_on_flattened_drops():
    """Parabola within 1.5 deg up to 130 deg (it reads a little low at high angles on flattened drops)."""
    for th in (20, 45, 70, 90, 110, 130):
        img = ca.synthetic_sessile(th, 0.5, tilt_deg=-0.8, seed=2, noise=2.0, wbase=240 if th <= 110 else 170)
        r = ca.measure(img, None, "Parabola")
        assert r["ok"], (th, r["message"])
        assert abs(r["left"] - th) < 1.5 and abs(r["right"] - th) < 1.5, (th, r["left"], r["right"])


def test_all_fits_on_spherical_caps_with_needle_and_reflection():
    """Above 90 deg too (v1 Parabola/Robust fitted y(x) and read a 90 deg drop as ~65 deg)."""
    for th in (40, 90, 130):
        img = ca.synthetic_drop(th, -1.2, needle=True, reflection=True, seed=3, wbase=260 if th < 120 else 200)
        for m in ca.METHODS:
            r = ca.measure(img, None, m)
            assert r["ok"], (th, m, r["message"])
            tol = 1.0 if m in ("Young-Laplace", "Young-Laplace L/R", "Ellipse", "Circle") else 2.5
            assert abs(r["mean"] - th) < tol, "%s %.2f for %d deg" % (m, r["mean"], th)


def test_asymmetric_drops_young_laplace_each_side():
    """Left and right halves of different angle (tilted plate, advancing / receding): Young-Laplace L/R within 1 deg,
    and Compare all fits recommends it."""
    for left, right, bo in ((70, 100, 0.5), (60, 85, 1.0), (95, 120, 0.6), (30, 45, 0.5)):
        img = ca.synthetic_sessile(left, bo, tilt_deg=0.7, seed=9, wbase=230, theta_right=right)
        r = ca.measure(img, None, "Young-Laplace L/R")
        assert r["ok"], r["message"]
        assert abs(r["left"] - left) < 1.0 and abs(r["right"] - right) < 1.0, (left, right, r["left"], r["right"])
        rows, summ = ca.compare_methods(img, methods=("Young-Laplace", "Young-Laplace L/R", "Parabola"))
        assert summ["best"] == "Young-Laplace L/R" and "differ" in summ["note"], summ


def test_compare_all_fits_and_polynomial():
    """Every fit runs on one flattened drop; Young-Laplace is recommended; Polynomial within 1.5 deg up to 110 deg."""
    img = ca.synthetic_sessile(110, 1.0, tilt_deg=0.5, seed=7)
    rows, summ = ca.compare_methods(img)
    assert [x["method"] for x in rows] == list(ca.METHODS) and all(x["ok"] for x in rows)
    assert summ["best"] == "Young-Laplace" and abs(summ["best_mean"] - 110) < 0.3, summ
    for th in (30, 60, 90, 110):
        r = ca.measure(ca.synthetic_sessile(th, 0.5, tilt_deg=-0.8, seed=2, wbase=240), None, "Polynomial")
        assert r["ok"] and abs(r["mean"] - th) < 1.5, (th, r["mean"])


def test_baseline_tilt_is_found():
    for tilt in (-2.0, 0.0, 1.5):
        img = ca.synthetic_sessile(80, 0.8, tilt_deg=tilt, seed=4)
        y_mid, slope = ca.find_surface(img)
        assert abs(math.degrees(math.atan(slope)) - tilt) < 0.1, (tilt, slope)
        assert abs(y_mid - 420) < 0.6, y_mid


def test_no_drop_and_scratch_are_refused():
    empty = np.full((580, 780), 200, np.uint8)                                # only the sample, no drop
    empty[420:] = 25
    empty = cv2.GaussianBlur(empty, (0, 0), 1.0)
    r = ca.measure(empty, None, "Young-Laplace")
    assert not r["ok"] and r["baseline"] is not None, r["message"]
    streak = np.full((580, 780), 200, np.uint8)
    streak[420:] = 25
    cv2.rectangle(streak, (60, 414), (200, 419), 120, -1)                   # a grey flat scratch on the sample
    streak = cv2.GaussianBlur(streak, (0, 0), 1.0)
    r = ca.measure(streak, None, "Young-Laplace")
    assert not r["ok"], r


def test_points_edited_by_hand_give_the_same_angle():
    img = ca.synthetic_sessile(75, 0.5, tilt_deg=1.0, seed=5)
    r = ca.measure(img, None, "Parabola")
    rp = ca.measure_points(r["edge"], r["baseline"], "Parabola")
    assert rp["ok"] and abs(rp["mean"] - r["mean"]) < 1.0, (rp["mean"], r["mean"])


def test_video_every_frame():
    """A short video: a drop spreading from 90 to 60 deg; every frame measured, angle follows."""
    path = os.path.join(tempfile.mkdtemp(), "spread.avi")
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (780, 580))
    truth = np.linspace(90, 60, 12)
    for th in truth:
        g = ca.synthetic_sessile(th, 0.6, tilt_deg=0.7, wbase=200 + 2 * (90 - th), seed=int(th))
        vw.write(cv2.cvtColor(g, cv2.COLOR_GRAY2BGR))
    vw.release()
    recs, info = ca.analyse_video(path, "Young-Laplace")
    assert len(recs) == len(truth) and all(r["ok"] for r in recs)
    err = np.array([r["mean"] for r in recs]) - truth
    assert np.abs(err).max() < 1.0, err


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("PASS", name)
    print("all tests passed")
