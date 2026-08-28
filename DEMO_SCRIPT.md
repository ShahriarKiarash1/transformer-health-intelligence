# Demo materials — Transformer Health Intelligence

Recording setup: laptop at 1440×900 or larger, browser at 100 % zoom,
`python run.py`, press **Restart** so the app sits at 05 Jan 2022, speed 1×.
One full playback lasts ≈ 55 s (≈ 45 s of history, a ¾-second hand-off pause,
≈ 9 s of forecast) — sized so narration, not waiting, sets the pace.

---

## A. 30-second click-by-click walkthrough

1. **0:00 — opening frame (no clicks).** App paused at 05 Jan 2022: Duval
   triangle center-stage, status card showing *Normal / Stable operation /
   T1*, gas panel, trend chart and timeline below, hint pill visible.
2. **0:04 — press ▶ (or space).** Marker starts crossing the triangle,
   leaving a cyan trail; the date counter runs; the veil on the timeline
   retreats.
3. **0:10 — hover the timeline diamonds** while it plays: tooltips name the
   milestones (Early change detected · Sustained shift into T2 · Elevated
   fault signature · Enters T3 · AI forecast).
4. **0:15 — click 2× speed** to compress 2024–2025, then back to 1× as the
   marker approaches the T2/T3 boundary; watch the T3 polygon flash as the
   region flips and the risk badge steps to High.
5. **0:22 — the hand-off.** Playback pauses itself for a beat at
   26 Aug 2026; the violet **AI projection** badge appears; dashed path,
   hollow diamonds and widening 80 % ellipses walk forward; the right panel
   switches to forecast mode with probability bars.
6. **0:28 — end frame.** Scrub back and forth across the boundary once to
   show history and projection are one continuous, inspectable timeline.
   Click **ⓘ** for the region legend if asked.

---

## B. Spoken demo script (~110 seconds)

Cues in brackets are what's on screen; timings assume you start talking a few
seconds before pressing play and let the app run at 1× throughout.

**[Paused at 05 Jan 2022 — 0:00]**
"This is Transformer Health Intelligence — a working demo I built around a
single question: can we turn routine dissolved-gas lab results into an early,
explainable warning? On screen is TX-1047, a fictional 345 kV autotransformer
with four and a half years of synthetic biweekly oil samples. The triangle is
Duval Triangle 1 — the standard map for classifying transformer faults from
three hydrocarbon gases."

**[Press play — marker drifting in T1, 2022–2023 — 0:20]**
"Every two weeks a sample lands, and the AI pipeline classifies it, checks
gas levels and growth rates, and writes the one-line interpretation you see
on the right. Through 2022, everything's normal. But in early 2023 the system
flags something a human scanning lab reports would likely miss: ethylene
rising twenty-plus percent every six months — while every absolute value
still looks acceptable. Risk steps to Watch on trend alone."

**[Marker crosses into T2, late 2023–2024 — 0:45]**
"By late 2023 the operating point has pushed into T2 — a developing thermal
fault in the three-to-seven-hundred-degree range — and it *stays* there, so
the system latches 'persistent degradation' instead of flapping on noisy
boundary samples. Through 2024 and 2025 you can watch ethylene take over the
gas signature — the trail tells the story better than any table."

**[Marker approaches and crosses T3, early 2026; risk = High — 1:05]**
"In February 2026 it crosses into T3 — severe overheating — and risk goes
High. Notice we didn't need a single alarming reading to get here; the
*trajectory* was the signal all along."

**[Hand-off pause → AI projection badge, dashed path, ellipses — 1:20]**
"And here's the part I care most about: history ends, and the model takes
over. A damped-trend exponential-smoothing model — fit per gas on log
concentrations, fully inspectable — projects sixteen weeks ahead. The dashed
path is the median; the ellipses are eighty-percent uncertainty from
Monte-Carlo trajectories pushed through the same Duval math."

**[End frame: probability bars, backtest line — 1:35]**
"The bottom line for an operator: ninety-four percent of simulated
trajectories sit in T3 by mid-December, ethylene up another quarter — so
accelerate sampling and plan the inspection now, not after a failure. It's
honest AI: back-tested against the last three months, beating persistence on
every gas, uncertainty always on screen — decision support, not a black-box
failure oracle."

---

## C. Anticipated questions

**"What is the AI actually doing here?"**
Three things, all in the Python pipeline. First, deterministic diagnostics: it
normalizes each sample onto Duval Triangle 1 and classifies it against the
published zone geometry, which is unit-tested and Monte-Carlo cross-validated.
Second, stateful assessment: latched phase and risk machines that combine
trend (180-day ethylene growth), persistence (consecutive classifications),
and absolute IEEE-style screening limits — that's what turns noisy samples
into a stable narrative. Third, the predictive layer: a damped-trend ETS model
per gas on log concentrations, with 1 200 correlated Monte-Carlo trajectories
propagated through the triangle transform to get region *probabilities*,
because the transform is nonlinear so you can't just map the interval
endpoints. Deliberately no deep learning — 122 points per gas is exactly where
a well-specified classical model wins, and every parameter is explainable to
the engineer who has to trust it.

**"Why is this more useful than the traditional DGA workflow?"**
Traditional review is snapshot-based: a lab report lands, someone compares
numbers to limit tables, and files it. Each snapshot here looked individually
acceptable for years — the information was in the *trajectory*: direction,
velocity, persistence. This system watches that continuously, flags the trend
nearly three years before the T3 crossing, explains itself in plain
language at every step, and adds a forward view with quantified uncertainty
so maintenance can be scheduled on evidence rather than after an alarm.
It compresses four years of reports into a sixty-second, reviewable story —
that's the difference between data you store and data you act on.

**"How would you productionize this for thousands of transformers?"**
The demo already has the right seam: modelling is fully separated from
presentation behind a JSON contract. Scaling that: land lab results and
online-monitor streams in a time-series store; run the pipeline as scheduled
per-asset jobs — embarrassingly parallel, one small model per gas per asset,
so a fleet of thousands is cheap CPU work, with per-asset parameters and
backtest scores versioned in a model registry. Add fleet-level layers the
single-asset demo doesn't need: cross-asset ranking to produce a daily
'top-N drifting units' worklist, alert routing with hysteresis mirroring the
latching logic, and drift monitoring that flags regime changes for refit.
Serve the same payloads through a fleet dashboard, and keep humans in the
loop — the system prioritizes engineering attention, it doesn't replace it.
Same math, same explainability; the hard parts at scale are data plumbing,
backtesting discipline, and trust — which is why the demo leads with
validation and uncertainty rather than a magic score.
