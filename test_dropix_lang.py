"""Tests of the Thai texts of the DropIX window (no window needed): python test_dropix_lang.py"""
import re

import dropix_ca as cca
import dropix_lang as L
import dropix_pd as cpd
import dropix_sa as sa
from dropix_guide import GUIDE

THAI = re.compile("[\u0e01-\u0e5b]")


def th(t):
    L.set_lang("TH")
    try:
        return L.tr(t).replace("\u200b", "")
    finally:
        L.set_lang("EN")


def test_long_texts_have_thai():
    """A changed English text needs its Thai changed too, or that text silently stays English."""
    texts = [v for d in (cpd.METHOD_INFO, cca.METHOD_INFO, sa.METHOD_INFO, sa.SOURCE_INFO) for v in d.values()]
    for g in GUIDE.values():
        texts += [g["what"]] + g["steps"] + g["tips"] + [c for _e, c in g["eqs"]] + [b for _a, b in g["symbols"]]
    missing = [t for t in texts if not THAI.search(th(t)) and re.search("[A-Za-z]{4}", t)]
    assert not missing, missing


def test_numbers_and_names_survive():
    assert th("frame 133 · 00:26:400 · chosen for you") == "เฟรม 133 · 00:26:400 · เลือกให้เอง"
    t = th("mean of 7 drops, s.d. 1.41 mN/m, each at 80–95 % of its life")
    assert "7" in t and "1.41 mN/m" in t and "80–95 %" in t
    assert th("surface tension of every frame · test-4.mp4").endswith(" · test-4.mp4")
    assert th("  Original video") == "  วิดีโอต้นฉบับ"
    for same in ("66.45 mN/m", "0.19 px", "20261225_165657_test-4-MN-VIDEO.mp4", "", "✓", "12", "Young-Laplace"):
        assert th(same) == same, same


def test_english_is_untouched_and_no_marks_are_left():
    L.set_lang("EN")
    assert L.tr("Open the video") == "Open the video"
    assert not [k for k in L.TH if "|" in th(k)]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn(); print("ok  ", name)
    print("all tests passed")
