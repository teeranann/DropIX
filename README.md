# DropIX — drop shape analysis software

A desktop app (Python · Tkinter · OpenCV · SciPy) for **drop-shape analysis** from images
and videos: contact angle, **sliding angle** and surface tension. DropIX (Drop **I**mage e**X**plorer; formerly DropYod / YodYod: named YodYod until 26 November 2026, DropYod until 30 November 2026) is the
successor of CASTA v2 (Contact Angle & Surface Tension Analyzer); everything CASTA v2 did is still here.

**Version 1.1.7** (26 December 2026). Windows; Python 3.8 (32- or 64-bit) to 3.13.

1.1.7: reflected light no longer pulls the Young–Laplace fit of a hanging drop. A reflection at the edge makes a notch, at
the same place in every drop; the pieces of the edge that lie far from the fit are now left out (drawn in orange, and
"edge left out (glare)" in the result), and the left and the right edge are fitted on their own with one axis. On synthetic
drops with such notches the error they add falls from several mN/m to about 0.2 mN/m. **γ of videos with reflections changes**: on
the videos of the lab it is 0.2–1.2 mN/m lower than with 1.1.6, so measure a series again with one version.
The outlines are shared between the frames, so the fits of a video are several times faster.

1.1.6: surface tension of a video of many drops ("Every drop", before: "Every frame"):
- All frames of the video in one picture, with a box drawn around the largest drop and its needle: check it, press Crop.
- The start and the fall of each drop come from the row of its lowest point (not from the sum of the brightness, which
  also changes with the light); a frame in which the light was blocked is skipped.
- Only the frames at 75–95 % of each life are fitted, so it is several times faster. A switch adds the other frames.
- The result is the mean of the drops ± s.d. between them, with nd (drops) and n (frames); the mean ± s.d. of the frames
  is shown beside it. Two plots over one time axis: the length of the drop with each start and fall, and γ.
- Warnings: too few frames per drop, and a drop far from the others (it stays in the mean).

1.1.5: TH / EN beside About changes the language of the window at once (tables, CSV files and plots stay English);
A− / A+ change the size of the contents, which now follows the screen (85 % on 1600 × 900).
"Every frame" (surface tension) reports the mean ± s.d. of the drops, each at 80–95 % of its life, instead of the
mean of all frames, which also counted small and falling drops.
1.1.4: surface tension: the frame to measure is found by itself; the crop step says to keep the needle in the box and
checks it; the needle OD starts at 0.5 mm, a changed OD corrects the scale, and the batch takes the same OD.
1.1.3: the Young–Laplace fit is about 10 times faster ("Every frame" and the batch). γ agrees with 1.1.2 within
0.2 % on a real video, and within about 1 % for very small drops (Bo below 0.05), which are not reliable anyway.
1.1.2: a sharp taskbar icon on Windows 7 (it was the 16 px icon stretched to 32 px).
1.1.1: DropIX has its own taskbar button and icon (Windows App ID `BUU.Chemistry.DropIX`), apart from DSA Camera.
1.1.0 changes the look only (the results are the same as 1.0.1): the look of Likit (palette "Daylight"): a warm
light page, white cards with a soft shadow, blue pill buttons, the Lexend font, and a new icon (`assets/`).

- **Tilting stage → sliding angle** (new, Step 7): the tilt of every frame, the moment the drop goes, the sliding
  angle; with contact-line tracking also the advancing and receding angles just before the drop slides

- **Sessile drop → contact angle**, fully automatic (baseline, drop edge, fit), on one frame or on **every frame of
  a video**; nine fits: **Young–Laplace** (recommended), Young–Laplace L/R (asymmetric drops), Parabola,
  Polynomial, Robust, Conic L/R, Ellipse, Circle, Height–width, and **⚖ Compare all fits** side by side
- **Pendant drop → surface tension**
  - **Route A** two-diameter method γ = Δρ g DE² / H with 1/H = a·S^b. Default constants are the
    exact fit to the Bashforth–Adams tables (a = 0.3136, b = −2.636); the teaching constants
    (a = 0.345, b = −2.5) are kept as a preset for comparison (they overestimate γ by 5–9 %).
  - **Route B (new, recommended)** full axisymmetric **Young–Laplace fit** of the sub-pixel drop
    contour (R0, Bo, apex) → γ = Δρ g R0²/Bo, with rms residual and overlay of the fitted profile.
  - **Auto scale** from the sub-pixel width of the needle in the same image (enter the needle OD).
  - **Batch** (new): several videos → every drop detected automatically → frame at a chosen
    fraction of the drop time fitted → per-drop and per-video CSV → **γ–ln c isotherm, CMC,
    Γmax and A_min** (two straight lines with free slopes, points within 10 % of the CMC not fitted; Gibbs equation).

## The window (27 November 2026)
Full screen, four panels, one bright colour per method (contact angle sky, surface tension amber, sliding angle green):
- **Top bar:** the three methods.
- **Left, numbered steps of the method:** a green ✓ when a step is done, with what was done (the file, the frame, the
  crop, the result); the step to do now is outlined in the method's colour and open; optional steps are marked.
  - Contact angle: open video → pick the frame → measure (Auto; crop or by hand folded) → every frame / compare fits
    (optional) → save.
  - Surface tension: open video (the frame is chosen by itself) → crop (drop and needle) → needle and liquid → measure (Young–Laplace
    or two-diameter) → many videos → isotherm / CMC (optional) → save.
  - Sliding angle: open video → settings → find the sliding angle → several videos (optional) → save.
- **Middle:** the original video with the player (top) and the analysed picture with the fit (bottom). A whole-video
  analysis (sliding angle, every frame, compare fits, pendant batch) takes the whole middle — no pop-up windows.
- **Width:** the middle is just wide enough for the two pictures at the video's shape; the results column takes the rest.
- **Right:** the result card in the method's colour (the number large, stat tiles, warnings) and every result of the
  session, to copy or save as one CSV (`ca_*`, `st_*`, `sa_*` columns).
- **Over time** (results column): plot and table of the last whole-video analysis — contact angle of every frame
  (θ left / right / mean), surface tension of every drop (length of the drop and γ, one above the other), sliding angle (tilt of every frame and the contact points), pendant batch (γ against drop age).
  Copy or save it as CSV.
- **Sizes:** one font scale for the whole app, drawn for a 1920-px-wide screen and enlarged by the same factor on a
  bigger one (×2 on a 4K screen).
- **Scale:** opening another video clears the scale of the last one. The sliding-angle part takes its 1 mm from the
  video's own `_info.json` or drop volume.
- Look: `dropix_theme.py` (every colour, radius, shadow and font of the app). Steps: `dropix_steps.py`. Thai texts: `dropix_lang.py`. Results
  column: `dropix_results.py`.
- Fonts: Lexend and Noto Sans Thai Looped in `fonts/` (SIL Open Font License 1.1, the licences are beside them),
  loaded for DropIX only, never installed in Windows; without them the app uses Segoe UI.
- Icon: `assets/dropix.ico` (16–256 px) and the PNGs, drawn by `assets/make_dropix_icon.py`.

## New in DropIX 1.0: sliding angle (25 November 2026)
Method of Nongnual, Kaewpirom & Damnong, *ACS Omega* 2022, 7, 13178 (MATLAB `slidingangle.m` v2.2), in Python, with
these additions. Engine `dropix_sa.py` (no GUI), window `dropix_slide.py`, tests `test_dropix_sa.py`.

1. **Tilt of every frame** (θ_T), from one of these sources:
   - **Picture**: the straight edge of the stage in a strip along the left (or right) side and the top of the picture,
     compared with the first frame.
     - The edge points are sub-pixel, found with RANSAC and then fitted by total least squares, so the line also works
       up to 90°. v2.2 fitted y = a x + b, which fails near vertical and was cut at 85°.
     - The strip is 15 % of the width (100 px on the 684 px picture of the paper). The side is found automatically.
   - **Table log**: the table angle DSA Camera writes in `<video>_times.csv` (column `table_deg`). This is needed when
     the camera tilts with the table, because then nothing turns in the picture.
   - **Speed**: speed × time, entered by hand.

   A straight line θ_T = v t + c through the frames between 1° and 85° gives the speed (°/s and °/frame), its scatter
   and the lag. The program warns when the speed is not constant.
2. **When the drop goes**, by one of two methods:
   - **Brightness** (the published method): peaks of the frame-to-frame difference and gradient of the summed picture,
     with the rules of v2.2. The last peak is taken. Every peak is listed and another one can be chosen.
   - **Contact line** (new, optional; crop the drop if the picture is busy):
     - Every frame is turned back by its tilt about the pivot of the stage (the pivot is found from the stage lines).
     - The contact points are then found with `dropix_ca` (from the outline alone where the edge cannot be fitted).
     - **SA follows ISO 19403-7: the drop has rolled off once BOTH three-phase points (rear and front) have moved at
       least 1 mm downhill of where they were at rest** (and still are 2 frames later). A drop that only deforms,
       creeps a little and stops, or whose rear recedes while the front stays pinned, has not rolled off.
     - 1 mm in px: the scale entered, else `px_per_mm` in `_info.json`, else from the drop itself (its volume in px³
       at rest against the dosed volume in `_info.json`; 1 µL = 1 mm³). With none of these, 1 mm is taken as ¼ of the
       base and a warning is shown. The KRÜSS 40 px rule is not used: px depend on the camera and the zoom.
     - Also reported: the first move of each line, the angle from which both move (depinning) and from which the drop
       keeps sliding.
     - The advancing (front) and receding (rear) angles come from the 3 frames before depinning (Young–Laplace L/R).
     - The Furmidge balance m g sin SA = k γ w (cos θR − cos θA) gives k as a check (γ and ρ needed).
     - A contact point that the turning stage takes out of the picture is not a move: the drop is followed only while
       it is in view, and the program says so.
3. **SA** = v t + c at that frame, as in the paper. The tilt measured in that frame is shown next to it.
   **The SA reported** (headline of the window, first line of the summary, `sa_deg` in tables): the ISO roll-off when
   the contact line is tracked, else the brightness jump. When the drop did not slide (pinned, out of view, no drop)
   no SA is reported and the reason is given.
4. **Several videos** (button *📚 Several videos …* or the command line): the same settings on each, one row per
   video (SA, how, ISO roll-off, depinning, keeps sliding, brightness, θ adv / rec, hysteresis, px/mm, warnings).
   Double-click a row to see that video. Command line:
   `python dropix_sa.py --contact --csv sliding_angles.csv "D:\data\*-VIDEO.mp4"`

DSA30 videos of 25 November 2026 (water, 1.709°/s, contact line, scale from the dosed volume):

| video | SA (ISO roll-off) | both lines move | keeps sliding | note |
|---|---|---|---|---|
| T5 | none | – | – | stuck; zoomed in, the drop leaves the picture at 16.7° |
| T6 | none | 30.1° | – | moves less than 1 mm, stuck up to 88° |
| T7 | none | – | – | no drop |
| T8 | none | – | – | rear recedes from 35°, front pinned |
| T9 | **34.6°** | 31.5° | 31.5° | drawn out, the rear lags |
| T10 | **27.4°** | 21.8° | 25.4° | creeps, pauses, slides |

Accuracy (`test_dropix_sa.py`):
- **Stage line**: within 0.011° from 0° to 90°.
- **Synthetic sliding drop** (true SA 30.0°, 0.16°/frame, slides with 4000 px/s²):
  - Contact line: both lines move at 30.25°; ISO roll-off (1 mm = 37.5 px, ¼ of the base) at the time the slide
    needs to cover it, 30.6°.
  - Brightness: 31.2°, because a drop that slides is seen *leaving* later than it starts.
  - Advancing / receding: 87.0 / 63.1° (true 87 / 63).
- **Camera tilting with the table** (table log): both lines move at 20.08° (true 20.0).
- **Sample video of the paper** (`X-SampleVideo.avi`): drop leaves at 17.56 s, 2.395°/s (0.096°/frame), SA 41.06°.
  The scatter of the tilt about the line is 0.060°.

When to use which:
- Drops that roll off at once (superhydrophobic samples, fabrics, masks): brightness.
- Drops that slide slowly on smooth samples: the contact line, which reads the true onset and also gives the
  hysteresis.

## New in CASTA v2 (November 2026)
- Batch window: double-click a video to see every fitted drop with its contour and fitted profile; each drop is
  marked kept / rejected (poor fit, or outlier beyond 3 robust s.d. and at least 1 mN/m from the median).
- Plot of surface tension versus drop age (a negative slope means the surface is still adsorbing: slow the feed).
- Save / load a batch session (JSON).
- Isotherm window warns about the mistakes seen in two years of student reports: wrong scale (surface tension at the CMC outside
  30-46 mN/m), slope steeper than the Gibbs bound, concentrations in the wrong order, too few points below the CMC.
- `test_dropix_pd.py`: regression tests on synthetic drops (the fit must return the input surface tension within 1.5 %).

## New: contact angle (18 November 2026)
- **⚡ Auto: baseline + edge + angle** (Step 6): one click on the frame shown (crop optional). The baseline is the
  sample surface found in the picture (a straight line, tilt allowed; B1, B2 are placed on the contact points and can
  be dragged + *Apply Baseline*). Step through a video and press Auto again: the same crop and turn are used.
- **🎞 Analyze all frames (video)**: every frame (or every n-th) measured automatically with the crop, turn and
  brightness of the main window; table, plot of θ against time, CSV (θ left / right / mean, base, height, volume in
  px and, with a scale, mm and µL). Frames without a drop, specks, scratches and frames that jump away from their
  neighbours are marked, not counted.
- **Young–Laplace fit** of the sessile drop (apex, apex radius, Bond number) to all sub-pixel edge points: the only fit
  that stays right for gravity-flattened drops. Synthetic drops 10–150°, Bo 0.5 and 1.5: within 0.05°. At 130° the
  other fits read low: Parabola −1.2 to −2.2°, Ellipse −6 to −10°, Circle −16 to −28°, Height–width −13 to −23°.
- **Parabola / Robust fixed**: v1 fitted y(x) to the top edge, which cannot turn vertical (a 90° drop read ~65°,
  a 130° drop ~76°). Now a quadratic in a local frame along the edge at each contact point (above 90° too).
- Drop edge: sub-pixel along rows and columns (steep and flat drops), bright reflection inside filled, needle cut,
  dirt / ledges touching the foot cut at the valley or where the edge turns flat.
- Engine `dropix_ca.py` (no GUI), window `dropix_video.py`, tests `test_dropix_ca.py`.

### Every fit (18 November 2026, later)
Nine fits, the Krüss DSA4 names in brackets. The line under *Fit* says what the chosen one does.

| Fit | What it is | Use it for |
|---|---|---|
| **Young–Laplace** | whole outline, gravity included [Young-Laplace] | symmetric drops of any size (recommended) |
| **Young–Laplace L/R** (new) | Young–Laplace on the left and right half on their own | asymmetric drops: tilted plate, advancing / receding |
| Parabola | quadratic along the edge at each contact point | quick, both sides apart |
| **Polynomial** (new) | robust cubic along a longer piece of edge [Tangent-2] | as Parabola, less sensitive to one bad point |
| Robust | Parabola with outlier weights | dirty edges |
| **Conic L/R** (new) | an ellipse through each half [Tangent-1] | asymmetric drops, quick |
| Ellipse | one ellipse through the whole outline [Ellipse] | small drops |
| Circle | spherical cap [Circle] | small drops only |
| Height–width | height and base of a spherical cap [Height-width] | small drops only |

- **⚖ Compare all fits** (Step 6): every fit on the drop shown (or on the edge points edited with ✏ / 🧹) in one
  table, with the recommended value: Young–Laplace, or Young–Laplace L/R when left and right differ by more than 2°.
  Fits more than 2° from it are named. *Use the selected fit* draws that fit; *Copy table* for Excel.
- Accuracy (`test_dropix_ca.py`, synthetic gravity-flattened drops 10–150°, Bo 0.5 and 1.5): Young–Laplace and
  Young–Laplace L/R within 0.1°. Asymmetric drops (left 30–95°, right 45–120°): Young–Laplace L/R within 0.7°,
  the symmetric fits off by 5–25°. Error of the other fits at 130°: Parabola −1 to −2.4°, Polynomial −3 to −5°,
  Conic L/R −4 to −7°, Ellipse −6 to −10°, Circle −16 to −28°.
- Speed per video frame: Young–Laplace about 100 ms, Young–Laplace L/R 150–260 ms, the others 10–20 ms.
- Limit: when a drop spreads into dirt on the sample (cA-CLA-2, the last frames), Young–Laplace L/R can follow the
  dirt's outline and give an angle where Young–Laplace refuses; check those frames (*Show selected frame*).
- DSA Camera 0.4.22 (the instrument program) has a quick live angle on the Measurement page and points here for
  the accurate value.

## Workflow (contact angle)
1. Open Video (a back-lit sessile drop: dark drop and dark sample below, bright background).
2. Optional: crop around the drop **with some of the sample below it**.
3. Step 6: choose the fit (Young–Laplace) → *⚡ Auto* for this frame, or *🎞 Analyze all frames* for the video.
4. Manual route as before: B1, B2 → Apply Baseline → (Select Drop) → Cal Drop Edge → ✏ / 🧹 → Fit Edge →
   Calculate Contact Angle (same fits).

## Run

```
pip install -r requirements.txt
python dropix.py
```
`ffmpeg` on the PATH makes the batch drop detection 3–4× faster for 4K video (optional).

## Workflow (pendant drop)
1. Open Video → pick a frame at 70–95 % of the time between two detachments.
2. Crop so that the needle enters from the top and the whole drop is on a bright background.
3. Step 4: enter the needle OD (mm) → *Auto Scale from Needle Width* (or calibrate manually).
4. Step 5: *Route B: Fit Young–Laplace profile* → γ, Bo, R0, DE, DS, S and both two-diameter values.
5. *Append to CSV* for a running table, or *Batch videos → isotherm / CMC* for a whole series.

## Files
- `dropix.py` — GUI (main window: Steps 1–7)
- `dropix_sa.py` — sliding-angle engine (tilt of every frame, brightness jump, contact line, Furmidge)
- `dropix_slide.py` — window: sliding angle of a tilting-stage video (frame viewer, plots, CSV)
- `test_dropix_sa.py` — sliding-angle tests (synthetic tilting videos; the paper's sample video if present)
- `dropix_pd.py` — pendant-drop engine (contour, Bashforth–Adams integration, least-squares fit, video drop detection, two-line CMC)
- `dropix_batch.py` — batch window (drop viewer, drop-age plot, sessions, isotherm and warnings)
- `dropix_ca.py` — sessile-drop engine (baseline, drop edge, Young–Laplace and other fits, every frame of a video)
- `dropix_video.py` — window: contact angle of every frame (table, plot, CSV)
- `test_dropix_pd.py`, `test_dropix_ca.py` — regression tests (`python test_dropix_pd.py`, `python test_dropix_ca.py`)
- `requirements.txt`

## License

This is **noncommercial open software** (not OSI "open source" — commercial use is reserved):

- **Software** (DropIX): **PolyForm Noncommercial 1.0.0** — see [`LICENSE`](LICENSE)
- **Documentation, images, sample data:** **CC BY‑NC 4.0**

You may **use, study, modify, and share** for **noncommercial** purposes
(education, research, schools, universities) **with attribution**. **Selling the
software or code, or any commercial use, is prohibited** without written
permission. See [`NOTICE`](NOTICE). For commercial licensing, contact
Teeranan Nongnual <teeranan.no@buu.ac.th>.

## Citation

If you use DropIX in academic work, please cite it — see [`CITATION.cff`](CITATION.cff).

## Author

**Teeranan Nongnual**<br>
Department of Chemistry, Faculty of Science, Burapha University, Thailand

## Funding

Burapha University (BUU) and Thailand Science Research and Innovation (TSRI).

Copyright © 2026 Teeranan Nongnual.
