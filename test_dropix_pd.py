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


def test_outlier_rejection():
    recs = [dict(label="a", conc_mM=1.0, gamma_fit=v, DE_mm=3.0, S=0.7, rms_px=0.5, t=i) for i, v in enumerate([50.1, 50.3, 49.8, 50.0, 58.0, 50.2, 49.9])]
    r = cpd.summarise(recs, 1.5, 3.0)[0]
    assert r["n_rejected"] == 1 and abs(r["gamma"] - 50.05) < 0.05


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok  ", name)
    print("all tests passed")
