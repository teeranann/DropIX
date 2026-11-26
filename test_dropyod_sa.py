"""Regression tests of the sliding angle engine (python test_dropyod_sa.py, about 3 minutes).

Synthetic tilting-stage videos with a known sliding angle, and the sample video of the paper
(X-SampleVideo.avi from github.com/teeranann/slidingangle; set SA_SAMPLE_VIDEO to its path, or put it next to this file
or in ../../Software/2026-slidingangle)."""
import math
import os
import sys
import tempfile

import cv2
import numpy as np

import dropyod_sa as sa

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="dropyod_sa_")


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def test_line_angle_0_to_90():
    """The stage line in the picture: within 0.05 deg from 0 to 90 deg (the y = a x + b fit of v2.2 fails near 90)."""
    H, W, ss = 536, 684, 4
    yy, xx = np.mgrid[0:H * ss, 0:W * ss] / ss
    px, py = 220.0, 380.0
    for ang in (0.0, 15.0, 45.0, 70.0, 85.0, 89.0, 90.0):
        a = math.radians(ang)
        qy = py - math.sin(a) * (xx - px) + math.cos(a) * (yy - py)
        img = np.where(qy > 330.0, 25.0, 200.0).reshape(H, ss, W, ss).mean(axis=(1, 3))
        img = np.clip(cv2.GaussianBlur(img, (0, 0), 1.0) + np.random.default_rng(1).normal(0, 2, img.shape), 0, 255)
        r = sa.stage_line(img.astype(np.uint8), 100, "left")
        check(r is not None, "no line at %g deg" % ang)
        got = (r["angle"] - ang + 90) % 180 - 90
        check(abs(got) < 0.05, "line at %g deg read %.3f off" % (ang, got))


def test_sliding_drop_picture():
    """Stage turns in the picture: speed, lag, pivot, SA from the contact line and from the brightness, angles."""
    p = os.path.join(TMP, "slide_pic.avi")
    sa.synthetic_tilt_video(p, sa=30.0, speed=4.0, lag=0.4, tilt_max=45.0)
    r = sa.analyse(p, contact=True)
    f, c = r["fit"], r["contact"]
    check(r["source"] == "Picture", r["source"])
    check(abs(f["speed"] - 4.0) < 0.02 and abs(f["lag"] - 0.4) < 0.05, "speed %.3f lag %.3f" % (f["speed"], f["lag"]))
    check(c["pivot"] is not None and math.hypot(c["pivot"][0] - 220, c["pivot"][1] - 380) < 3, "pivot %s" % (c["pivot"],))
    check(c["downhill"] == 1, "downhill")
    check(30.0 - 0.05 <= c["sa_rear"] <= 30.35, "contact lines first move %.2f" % c["sa_rear"])
    # no px/mm here: 1 mm is taken as 1/4 of the base (150 px -> 37.5 px), reached sqrt(2 * 37.5 / 4000) s after SA
    sa_iso = 30.0 + 4.0 * math.sqrt(2 * 37.5 / 4000.0)
    check(abs(c["sa_rolloff"] - sa_iso) < 0.25, "SA roll-off %.2f (expected %.2f)" % (c["sa_rolloff"], sa_iso))
    check(c["px_per_mm"] is None and any("No px/mm" in w for w in r["warnings"]), "no scale: %s" % c["scale_source"])
    check(30.0 <= r["sa_bright"] <= 31.6, "SA brightness %.2f (the drop leaves later than it starts)" % r["sa_bright"])
    check(abs(c["theta_adv"] - 87.0) < 2 and abs(c["theta_rec"] - 63.0) < 2,
          "advancing %.1f receding %.1f" % (c["theta_adv"], c["theta_rec"]))


def test_camera_tilts_with_table():
    """Nothing turns in the picture: the angle comes from the table log (Auto) or from the speed."""
    p = os.path.join(TMP, "slide_cam.avi")
    sa.synthetic_tilt_video(p, sa=20.0, speed=2.0, lag=0.4, tilt_max=30.0, camera_tilts=True)
    r = sa.analyse(p, contact=True)
    check(r["source"] == "Table log", r["source"])
    check(19.95 <= r["contact"]["sa_rear"] <= 20.2, "contact lines first move %.2f" % r["contact"]["sa_rear"])
    check(20.1 <= r["contact"]["sa_rolloff"] <= 20.5, "SA roll-off %.2f" % r["contact"]["sa_rolloff"])
    r2 = sa.analyse(p, source="Speed", speed=2.0, t_start=0.4)
    check(abs(r2["sa_bright"] - r["sa_bright"]) < 0.02, "speed %.2f vs log %.2f" % (r2["sa_bright"], r["sa_bright"]))
    try:
        sa.analyse(p, source="Picture")
        check(False, "Picture must refuse a video in which nothing turns")
    except ValueError:
        pass


def test_bright_stripe_inside_the_sample():
    """DSA30 look-alike (2026-11-25): a dark sample with a bright stripe inside it, the stage turning in the picture and
    the table angle in _times.csv. The baseline is the top of the sample, not the stripe (it was found 50 px too low
    and no drop was tracked); the picture is levelled with the smooth table angle."""
    p = os.path.join(TMP, "slide_stripe.avi")
    sa.synthetic_tilt_video(p, sa=25.0, speed=3.0, lag=0.4, tilt_max=35.0, stripe=(40, 12), log=True, px_per_mm=40.0)
    f0 = sa._read_frames(p, [0])[0]
    y_mid, slope = sa.cca.find_surface(f0)
    check(abs(y_mid - 330.0) < 1.0 and abs(slope) < 0.005, "surface y %.1f slope %.4f (stripe at 370)" % (y_mid, slope))
    r = sa.analyse(p, contact=True)
    c = r["contact"]
    check(r["source"] == "Table log" and r["pic_seen"], "source %s, picture turns %s" % (r["source"], r["pic_seen"]))
    check(c["pivot"] is not None and math.hypot(c["pivot"][0] - 220, c["pivot"][1] - 380) < 3, "pivot %s" % (c["pivot"],))
    check(25.0 - 0.05 <= c["sa_rear"] <= 25.4, "contact lines first move %.2f" % c["sa_rear"])
    # ISO 19403-7: both contact points 1 mm (40 px, from _info.json) down: sqrt(2 * 40 / 4000) s after SA
    sa_iso = 25.0 + 3.0 * math.sqrt(2 * 40.0 / 4000.0)
    check(c["px_per_mm"] == 40.0 and "_info.json" in c["scale_source"], "scale %s %s" % (c["px_per_mm"], c["scale_source"]))
    check(abs(c["sa_rolloff"] - sa_iso) < 0.2, "SA roll-off %.2f (expected %.2f)" % (c["sa_rolloff"], sa_iso))


def test_slow_drift_and_pinned_front():
    """find_onset: a slow drift of a levelled picture (0.07 px/frame, as on the DSA30) and two bad outlines are not a
    move; a rear contact line that recedes while the front stays pinned is not a slide; a drop that creeps, stops and
    then slides away has its depinning (rear) and its steady sliding (steady) apart."""
    n = 120
    tilt = np.arange(n) * 0.5

    def recs(xl, xr):
        return [dict(frame=i, ok=True, message="", x_left=float(a), x_right=float(b), width_px=float(b - a))
                for i, (a, b) in enumerate(zip(xl, xr))]
    drift = 0.07 * np.arange(n)
    xl, xr = 300.0 + drift, 440.0 + drift
    xl[2:4] = 262.0                                    # the needle taken for the drop in two frames
    on = sa.find_onset(recs(xl, xr), tilt, 1, roll_px=40)
    check(on["rear"] is None and on["rear_move"] is None and on["front_move"] is None and on["rolloff"] is None,
          "drift moved: %s" % on)
    xl2 = xl + np.clip(np.arange(n) - 70, 0, None) * 1.0          # rear recedes from frame 71, front pinned
    on = sa.find_onset(recs(xl2, xr), tilt, 1, roll_px=40)
    check(on["rear"] is None and on["rear_move"] is not None and 70 <= on["rear_move"] <= 76 and on["rolloff"] is None,
          "pinned front: %s" % on)
    move = np.zeros(n)                                 # creep 3 px/frame at 60-65, stop, slide away from 80
    move[60:66] = 3.0
    move[80:] = 6.0
    xs = np.cumsum(move)
    on = sa.find_onset(recs(xl + xs, xr + xs), tilt, 1, roll_px=40)
    check(on["rear"] == on["front"] and 60 <= on["rear"] <= 62, "creep onset %s" % on)
    check(on["steady"] is not None and 80 <= on["steady"] <= 81, "steady %s" % on)
    # the creep (18 px) is under 1 mm (40 px): it rolls off once the slide has added the rest (with the drift)
    check(on["rolloff"] is not None and 81 <= on["rolloff"] <= 84, "roll-off %s" % on)


def _dsa30_dir():
    for p in (os.environ.get("SA_DSA30_DIR", ""),
              os.path.join(HERE, "..", "..", "..", "Software", "2026-DSA", "data", "sliding-20261125")):
        if p and os.path.isdir(p):
            return p
    return None


def test_dsa30_videos_20261125():
    """Krüss DSA30 sliding-angle videos of 2026-11-25 (dark sample with a bright stripe, 3.35 fps, 1.709 deg/s;
    set SA_DSA30_DIR to the folder). Seen in the levelled frames: T9 rests until 31.0 deg and slides from 31.5 deg;
    T10 creeps from 21.3-21.8 deg, pauses, and keeps sliding from about 25.4 deg; on T8 only the rear line recedes
    (from about 35 deg), the front stays pinned up to 88 deg. No px/mm in _info.json: the scale comes from the dosed
    volume (12 / 20 uL, about 36 px/mm). ISO 19403-7 (both contact points 1 mm down): T9 34.6 deg (its rear lags,
    the drop draws out; frames 69-70 need the outline and the picture tilt), T10 27.4 deg, T8 none."""
    d = _dsa30_dir()
    if d is None:
        print("     (DSA30 videos not found: skipped)")
        return
    import glob
    vid = lambda tag: glob.glob(os.path.join(d, "*_%s-VIDEO.mp4" % tag))[0]
    c = sa.analyse(vid("T9"), contact=True)["contact"]
    check(30.9 <= c["sa_rear"] <= 32.0, "T9 first move %.2f" % c["sa_rear"])
    check(34.0 <= c["sa_rolloff"] <= 35.2, "T9 SA roll-off %.2f" % c["sa_rolloff"])
    check(33.0 <= c["px_per_mm"] <= 39.0 and "volume" in c["scale_source"], "T9 scale %s" % c["px_per_mm"])
    c = sa.analyse(vid("T10"), contact=True)["contact"]
    check(21.0 <= c["sa_rear"] <= 22.6, "T10 depinning %.2f" % c["sa_rear"])
    check(24.8 <= c["sa_steady"] <= 26.5, "T10 steady sliding %.2f" % c["sa_steady"])
    check(26.9 <= c["sa_rolloff"] <= 28.0, "T10 SA roll-off %.2f" % c["sa_rolloff"])
    r = sa.analyse(vid("T8"), contact=True)
    check(r["contact"]["onset"]["rear"] is None and r["contact"]["onset"]["rolloff"] is None
          and not np.isfinite(r["contact"]["sa_rolloff"]), "T8 slide reported at %.2f" % r["contact"]["sa_rolloff"])
    check(any("did not slide" in w for w in r["warnings"]), "T8 warnings %s" % r["warnings"])


def _sample():
    for p in (os.environ.get("SA_SAMPLE_VIDEO", ""), os.path.join(HERE, "X-SampleVideo.avi"),
              os.path.join(HERE, "..", "..", "..", "Software", "2026-slidingangle", "X-SampleVideo.avi")):
        if p and os.path.exists(p):
            return p
    return None


def test_sample_video_of_the_paper():
    """X-SampleVideo.avi: drop leaves at 17.56 s, 2.395 deg/s, SA 41.1 deg (slidingangle.m v2.2: same frame)."""
    p = _sample()
    if p is None:
        print("     (sample video not found: skipped)")
        return
    r = sa.analyse(p)
    check(abs(r["t_S"] - 17.56) < 0.001, "t_S %.3f" % r["t_S"])
    check(abs(r["fit"]["speed"] - 2.395) < 0.01, "speed %.3f" % r["fit"]["speed"])
    check(abs(r["sa_bright"] - 41.1) < 0.2, "SA %.2f" % r["sa_bright"])
    check(np.nanmax(r["theta"]) > 88.0, "tilt near 90 deg read %.1f" % np.nanmax(r["theta"]))


if __name__ == "__main__":
    bad = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except Exception as e:
                bad += 1
                print("FAIL", name, "-", e)
    print("all tests passed" if not bad else "%d test(s) failed" % bad)
    sys.exit(1 if bad else 0)
