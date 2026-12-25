

https://github.com/user-attachments/assets/26c5d3f7-ae99-4d70-8054-691655fae29e

# Can a table steady a crane?

**Predicting where a crane's swinging load will be one second from now, using data the crane already records.**

Overhead cranes carry heavy loads on a rope through factories, warehouses and ports. Every time the crane starts or stops, the load swings like a pendulum, and it cannot be set down safely until the swing has died out. Cranes have *anti-sway* control to cancel the swing, but it only works if someone types in the correct length of the rope and the slings that hold the load, and that length changes with every load. When the number is wrong, the load keeps swinging: the crane waits, the operator slows down, or someone steadies the load by hand, and a swinging load can hit shelving or people.

This project explores a different idea: let the crane learn the swing from its own sensor readings and **forecast where the load will be one second ahead**, so it can warn or wait before an unsafe set-down. The forecast uses **TabPFN**, an AI model that learns from a table of examples instead of being trained. The crane's normal anti-sway control stays in charge; the forecast is an extra safety layer on top.

Personal project, in progress since Nov 2026 · tested on recorded data from a small lab crane and on a full-size crane in the MuJoCo physics simulator · Python · TabPFN · MuJoCo

### ▶ Explainer video (2 min)

https://github.com/user-attachments/assets/f6f51880-5eaf-4d79-bb7c-df5b5acb7475

<sub>Player not loading? [Watch it in the browser](https://piranish.github.io/tabpfn-crane-antisway/results/explainer.mp4).</sub>

| The crane | Live forecast | Closed-loop test | Live pick and place |
|---|---|---|---|
| ![crane](docs/img/crane_scene.jpg) | ![forecast](docs/img/forecast.gif) | ![closed loop](docs/img/closed_loop.jpg) | ![cycles](docs/img/live_cycles.jpg) |
| MuJoCo overhead crane: trolley, rope, hook, slings, 2 m beam, racks beside two bays | Ghost = TabPFN's predicted load position 1 s ahead, next to the physics model | Left: industry anti-sway set for the wrong sling; right: TabPFN choosing the setting (simulation) | Live pick and place: wrong setting in cycle 1, right setting from cycle 5, 7 of 9 OK |

> Proposed implementation, still in progress. The tests use recorded data from a lab-scale crane and a MuJoCo simulation; nothing has run on a full-size crane yet (see [What is real and what is simulated](#what-is-real-and-what-is-simulated)).

| Page | What it covers | Live | Source |
|---|---|---|---|
| **Crane Sway**: full project report | TabPFN, the crane and anti-sway, the proposed implementation, the tests on the real lab crane and in MuJoCo (forecast, closed loop, live pick and place, set-down timing, which inputs matter), limitations, improvements, glossary, sources | [open](https://piranish.github.io/tabpfn-crane-antisway/docs/report.html) | [`docs/report.html`](docs/report.html) |
| **Explained in pictures** | the whole idea in diagrams | | [`EXPLAINED.md`](EXPLAINED.md) |
| **Result files** | what each file in `results/` is and which script made it | | [`results/README.md`](results/README.md) |

Also: dataset search and credit [`DATASETS.md`](DATASETS.md).

---

## The problem

**Anti-sway control** (input shaping) splits each push of the crane into two half pushes, timed half a swing apart, so the two swings cancel. The timing comes from the pendulum length: rope, hook and sling. The rope length is known from the hoist, but the **sling between the hook and the load is typed in by hand** and changes with every load. A sling typed in as 0.5 m that is really 2.0 m leaves about 10 cm of swing. Even on a real lab crane, the textbook pendulum model is off in every run: the load swings as if the rope were 12–17 cm longer.

## The proposed solution

Instead of relying on a typed-in number, use what the crane already measures, and give it a short look into the future: **physics controls the swing, TabPFN forecasts it.**

- **Sense.** Every 0.1 s, the rope angle, the trolley and hoist encoders, the load cell and the crane's own planned move become one row in a table (12 numbers).
- **Predict.** TabPFN, a model pre-trained once on millions of synthetic tables, reads the crane's past rows as examples and predicts the load position 1 s ahead, with a 90% range. There is no training step: a new load is handled by adding its rows.
- **Control.** An adaptive anti-sway shaper, tuned to the measured swing period, stays in charge of the crane's motion.
- **Guard.** The forecast checks whether the load will stay inside the safe zone, and warns the operator or holds the set-down if it will not.

```mermaid
flowchart LR
  S[Crane sensors] --> A[Adaptive anti-sway<br/>tuned to the measured swing period]
  A --> M[Crane motion]
  S --> P[TabPFN forecast<br/>load in 1 s + 90% range]
  P --> C{Safety check:<br/>forecast inside the safe zone?}
  C -- no --> X[Warn the operator<br/>or hold the set-down]
```

### How the pieces work together

1. **Lift-off.** As the load is lifted, the crane measures its swing period; the adaptive shaper uses it in place of the typed-in sling length.
2. **Every 0.1 s during the move.** The newest sensor row goes to TabPFN together with the crane's earlier rows; TabPFN returns where the load will be in 1 s and how sure it is.
3. **Before set-down.** If the forecast range leaves the safe zone, the set-down is held or the operator is warned; otherwise the crane continues as normal.
4. **After every move.** The real outcome is added to the table, so the next forecast for this load has more of its own examples.

### Why a tabular foundation model

- **No training loop:** the weights never change; adapting to a new load means adding rows, which takes a few seconds of data.
- **Uncertainty built in:** every prediction comes as a distribution, so a safety check can use a range instead of a single guess.
- **Small data:** a crane produces a few thousand rows, not millions; TabPFN is built for tables of that size.
- **No typed-in sling:** the sling length is never an input; the model reads it from how the load moves.

## What it could achieve, if it holds up

*Goals of the proposed implementation, not results. Each one still needs testing on a full-size crane.*

- **Less dependence on typed-in settings:** the forecast reads the swing from motion, so a wrong or missing sling entry would matter less.
- **An early warning before set-down:** a 1-s forecast with a range could warn or hold before an unsafe touchdown.
- **New loads without retraining:** a load the system has never seen is handled by adding its rows.
- **No new hardware:** it uses signals an industrial crane already records.
- **A safety layer, not a replacement:** classical control keeps the crane; the forecast only advises.

### Status of each part

| Part | What was tested | Status |
|---|---|---|
| Adaptive anti-sway (ZV shaper, measured period) | fastest strategy in the 5-seed simulation benchmark | tested in simulation |
| TabPFN forecast with 90% range | followed the swing on recorded lab-crane data and in simulation, and took in a new load from 5 s of its rows (observations 1–4) | tested on recorded lab-crane data and in simulation |
| Safety check on the forecast | as a speed-up on top of adaptive anti-sway: no gain. 8 of 12 loads are already settled on arrival; on the other 4, early release saves ~1.5 s each but only 1 of 4 touches down below 5 cm/s (physics gate: 2 of 4) | keep it as a guard (warn or hold), not a speed-up. Fault tests (observation 9): with a speed check, the TabPFN guard held all 72 faulty-sensor moves (physics guard: 3 unsafe, settle rule: 4 unsafe); with a healthy sensor the physics guard was safer (2 vs 7 of 36 unsafe); a gust during lowering defeated every strategy |
| TabPFN choosing the anti-sway setting | 5-seed closed-loop benchmark against classical shapers | a classical adaptive shaper did better; not part of the proposed design |

## Background

### TabPFN

TabPFN (Tabular Prior-data Fitted Network) is a transformer pre-trained once on millions of synthetic tables. Given a table of example rows (the **context**), it predicts a missing column for new rows in a single forward pass, with no training loop and with a full predictive distribution.

| | |
|---|---|
| Model | TabPFN 3.5 (`n_estimators=1`), run locally on a GTX 1650 laptop GPU |
| Output | a distribution per prediction; quantiles used: 5 / 50 / 95% (forecast) and 50 / 99% (safety rule) |
| Speed | about 130 ms per live forecast; `fit_mode="fit_with_cache"` encodes the context once |
| Never done | fine-tune it: its weights never change; adapting means adding rows |

### The crane, real and simulated

- **Overhead crane:** a trolley on a rail carries the load on a rope, a hook and slings. Every start and stop makes it swing like a (double) pendulum, period T = 2π√(L/g).
- **Anti-sway (ZV input shaping, Singer & Seering 1990):** each push is split into two half pushes, half a swing apart, so the swings cancel. It needs the pendulum length, including a **sling length someone types in**; typed 0.5 m, real 2.0 m leaves 10 cm of swing.
- **Real lab crane:** Nazarbayev University tower crane dataset, 33 runs at 100 Hz, cables 0.1–0.8 m, three payloads (CC BY 4.0).
- **MuJoCo crane:** rail, trolley, rope, hook, slings, 2 m beam, racks with 0.45 m clearance; a free beam for pick and place.

| Forecast inputs (12, every 0.1 s) | | Output | |
|---|---|---|---|
| swing now, 0.2 s and 0.5 s ago, rate, largest in 2 s | 5 | load offset from the trolley, 1 s ahead | 5 / 50 / 95% |
| trolley position, speed, acceleration | 3 | | |
| rope length, payload | 2 | | |
| planned trolley move over 0.5 s and 1 s | 2 | | |

The **sling length is never an input**: TabPFN reads it from how the load moves.

## How the proposed implementation works

```mermaid
flowchart LR
  S[Crane sensors<br/>+ planned move] -- 12 numbers / 0.1 s --> R[One row]
  T[(The crane's table<br/>3,000 fleet rows<br/>+ its own rows)] --> P[TabPFN]
  R --> P
  P -- load in 1 s + 90% range --> U[Green ghost<br/>safety check]
  P -- wait + swing per setting --> A[Anti-sway setting<br/>shortest safe wait]
  A --> C[MuJoCo crane]
  C -- 1 s later: the true outcome --> T
```

### Data

| Source | What | Rows | Used for |
|---|---|---|---|
| Real lab crane | 13 trolley runs, 99 s each at 100 Hz | ~12,500 rows at 10 Hz | forecast on held-out runs (cable length, beam payload, hoisting) |
| MuJoCo fleet | 40 back-and-forth jobs, random rope / sling / payload / speed | 3,000 sampled | context for the live forecast |
| MuJoCo commissioning | 120 single moves with random anti-sway settings | 120 | context for the anti-sway choice |
| MuJoCo grid | 81 runs: rope × sling × payload × speed | 19,440 predictions | parameter effects (report 4b) |

### One anti-sway decision

TabPFN predicts **one target column**, so each candidate setting is one query row; the crane asks once per move, while the beam is being lifted.

```
context row:  [sway period, speed, tuning error] -> wait, swing left      120 commissioning moves + this load's moves (x5)
query rows:   [measured period, speed, error for off, 0.5 ... 3.0 m]       7 rows -> wait + swing (50%, 99%) each
choice:       shortest (shaper delay + wait) whose 99% swing < 0.45 m      settings already tried on this load use their measured result
```

### Experiments

| Exp | Question | Mode | Script |
|---|---|---|---|
| 1 | Forecast 0.5 / 1 s ahead on held-out real-crane runs: physics vs trees vs TabPFN | offline, real data | `exp1_real.py` |
| 2 | Adapt to an unseen payload by adding rows; physics + TabPFN | offline, real data | `exp2_real.py` |
| 3 | Forecast on a full-size crane with a held-out load | MuJoCo | `mujoco_demo.py` |
| 4 | 81-setting grid; which parameters matter | MuJoCo | `playground_precompute.py`, `influence.py` |
| 5 | Which inputs can be dropped | offline | `ablation.py` |
| 6 | TabPFN chooses speed and anti-sway, 12 new loads | closed loop | `mujoco_closed_loop.py` |
| 6b | Same, 5 seeds, against fair baselines (robust and adaptive shapers) and gradient-boosted trees | closed loop | `benchmark.py` |
| 7 | Time the set-down instead of killing the swing; `--adaptive`: same gates on top of the adaptive shaper | offline | `setdown_advisor.py` |
| 8 | Live pick and place, TabPFN chooses the anti-sway | live window | `live_pick_place.py --auto-tune` |
| 9 | Safety guard under faults: period sensor reads 20% low / 25% high, or a gust; 3 seeds, 144 moves | offline, MuJoCo | `fault_guard.py` |

## Observations from the tests

*Observations from this setup (recorded lab-crane data and a MuJoCo simulation), not validated on a full-size crane.*

**1 · Forecast on the real lab crane.** Mean error at the payload 1 s ahead (cm), whole runs held out:

| Held out | Fitted pendulum | Standard ML (boosted trees) | TabPFN | Physics + TabPFN |
|---|---|---|---|---|
| new cable length (0.5 m) | 0.34 | 1.30 | 1.52 | **0.19** |
| new payload (beam) | 0.57 | 0.48 | **0.35** | 0.36 |
| hoisting during travel | 0.82 | 1.20 | 0.81 | **0.78** |

**2 · Adapting to the unseen beam.** After 5 s of its rows: TabPFN 0.30 → 0.10 cm, its 90% range from 32% to 91% reliable; trees 0.37 cm, refitted pendulum 0.50 cm.

**3–4 · Full-size crane (MuJoCo).** Over 81 settings: TabPFN 0.8 cm vs physics 2.2 cm. Hidden 2.5 m sling: 0.7 vs 4.7 cm. Short sling (typed value right): physics is closer, 0.73 vs 0.94 cm.

**5 · Inputs.** The forecast needs all 12 (5 "physics" inputs nearly double the error); the anti-sway choice is as good with 3 (sway period, speed, tuning error).

**6 · Closed loop, 12 new loads.**

| Strategy | Time | Moves / h | Mean wait | Collisions |
|---|---|---|---|---|
| Industry anti-sway (set for 0.5 m) | 403 s | 107 | 19.9 s | 0 |
| Slow and safe (40%) | 333 s | 130 | 1.5 s | 0 |
| TabPFN chooses | 261 s | 166 | 7.4 s | 0 |

**6b · Fair baselines, 5 seeds × 12 loads** (mean ± 95% interval; all collision-free). The comparison above uses a shaper set for the wrong sling. A real controller can do better with the **same signal TabPFN gets**, the lift-off sway period:

| Strategy | Time for 12 loads | Moves / h | Max swing |
|---|---|---|---|
| Industry anti-sway (ZV, set for 0.5 m) | 432 ± 30 s | 100 | 0.26 m |
| Slow and safe (40%) | 331 ± 4 s | 131 | 0.08 m |
| Robust shaper (ZVD), set for 0.5 m | 205 ± 1 s | 210 | 0.07 m |
| **Adaptive shaper (ZV, measured period)** | **187 ± 5 s** | **231** | 0.11 m |
| Adaptive + robust (ZVD, measured period) | 211 ± 1 s | 204 | 0.01 m |
| TabPFN chooses | 264 ± 25 s | 164 | 0.20 m |
| TabPFN chooses, measured-period shaper allowed | 261 ± 19 s | 166 | 0.20 m |
| Gradient-boosted trees choose | 277 ± 42 s | 158 | 0.21 m |

Paired per seed, TabPFN took +41% ± 16% longer than the adaptive ZV shaper and +25% ± 12% longer than adaptive ZVD. Even the robust shaper with the *wrong* length was faster. Trees and TabPFN are not significantly different here. Seed 7 reproduces the original 261 s. Conclusion: once the sway period is measured, physics already knows the pendulum, and the learned decider adds nothing; TabPFN's place is predicting the swing (observations 1–4), not replacing the shaper.

**7 · Timing the set-down.** TabPFN put the touchdown inside ±5 cm on 12/12 moves (physics 4/12), but every early touchdown still moved 13–15 cm/s sideways: not safe. The swing has to be killed. On top of the adaptive shaper (`--adaptive`, same 12 loads) there is little left to gain: 8 of 12 loads are settled on arrival, and on the other 4 the forecast gate saves 6.2 s in total but only 1 of 4 touchdowns is below 5 cm/s (physics with the measured period: 7.1 s, 2 of 4). The forecast's role at set-down is a guard, not a speed-up.

**8 · Live pick and place** (real sling 2.0 m): 9 cycles, settings 0.5, 1.5, 1.5, 1.0, then 1.5 m for the rest; mean 49.6 s vs about 68 s with the typed-in 0.5 m; 7 of 9 placed within ±5 cm.

**9 · Guard under faults** (`fault_guard.py`; 12 loads × 3 seeds × 4 conditions = 144 moves, simulation). Conditions: healthy period sensor, sensor reads 20% low, reads 25% high, and a gust (a 1-s push on the load 0.5–2.5 s after arrival). Safe touchdown = within ±5 cm and below 5 cm/s after a 1-s lowering. Unsafe touchdowns out of 36 per condition (held = never released; the operator takes over):

| Strategy | Healthy | 20% low | 25% high | Gust |
|---|---|---|---|---|
| Lower on arrival | 12 | 36 | 36 | 11 |
| Today's settle rule (±5 cm for 1 s) | 13 | 2 (34 held) | 2 (34 held) | 14 |
| Physics forecast, single check | 12 | 36 | 36 | 10 |
| TabPFN forecast, single check | 13 | 36 | 36 | 11 |
| Physics forecast, inside ±5 cm for 1 s + speed check | 2 (6 held) | 3 (33 held) | 0 (36 held) | 7 (7 held) |
| TabPFN forecast, inside ±5 cm for 1 s + speed check | 7 (5 held) | 0 (36 held) | 0 (36 held) | 9 (5 held) |

Observed: a single forecast check is not a guard, because a large swing passes the centre twice per period. Holding for 1 s and checking the forecast speed made both forecasts much safer. With a faulty period sensor the TabPFN guard held all 72 moves while the physics guard, which uses the faulty period, let 3 through; with a healthy sensor the physics guard was safer (2 vs 7 unsafe, most of TabPFN's just over 5 cm/s). A gust that arrives after a strategy has released still lands the load unsafely: no strategy here handles it, which would need a check during the lowering itself. Three seeds, simulation only.

**Limits:** real data is a lab-scale crane; the full-size results are simulation, one seed each except the 5-seed benchmark (6b); a classical adaptive shaper did better than TabPFN at choosing the anti-sway; no strategy collided, so the differences shown are time, not safety; TabPFN-3.5 weights are non-commercial.

## What is real and what is simulated

| | Status |
|---|---|
| Forecast on the lab crane | **Real recorded data** from a lab-scale tower crane (public Nazarbayev University dataset, CC BY 4.0), evaluated offline; not run live on that crane |
| Full-size overhead crane | **Simulated** in MuJoCo (rail, trolley, rope, hook, slings, beam, racks) |
| Closed loop, benchmark, set-down tests, live pick and place | **Simulated** in MuJoCo |
| Anti-sway shapers (ZV, ZVD) | standard published methods (Singer & Seering 1990), implemented in the simulation |
| Safety guard against faults | **Simulated**: wrong period sensor and gusts, 3 seeds, 144 moves (observation 9); gusts not handled by any strategy |
| Not done | full-size crane test, live sensor hardware, any safety certification |
| Explainer video | narrated with a text-to-speech voice (Piper); real-world crane photos from Wikimedia Commons (CC BY-SA 4.0) |

## Run the live demo on another machine

Everything the demo needs is in this folder: the code, the cached tables TabPFN reads (`results/live_fleet_rows.json`, `results/pickplace_decision_fleet.json`) and launchers. Only your own TabPFN key stays out of git.

1. **Get the code:** `git clone https://github.com/Piranish/tabpfn-crane-antisway.git && cd tabpfn-crane-antisway`
2. **Install uv** (once): https://docs.astral.sh/uv/getting-started/installation/
3. **TabPFN key:** log in at https://platform.priorlabs.ai, accept the **TabPFN-3.5** licence, copy your API key, and create `.env` in the repo root containing one line, `TABPFN_TOKEN=yourkey` (no quotes, no `< >`). `.env` is git-ignored.
4. **Start the demo.** The first run creates `.venv`, installs the packages (needs internet, a few minutes) and downloads the TabPFN weights once.
   - Linux / macOS: `./run_live.sh`
   - Windows (PowerShell, in the repo folder): `powershell -ExecutionPolicy Bypass -File run_live.ps1`
5. **Pre-flight check** (after the first start): `.venv/bin/python check_setup.py` (Windows: `.venv\Scripts\python.exe check_setup.py`). Every line should say OK.

Options: `./run_live.sh predict` = live forecast only; extra flags are passed through, e.g. `./run_live.sh pick --stopped` (start idle, Enter to begin) or `--manual` (one cycle per Enter).

**Before a demo:** start the window 3–5 minutes early and let it run. The first cycles are TabPFN trying settings; from about cycle 5 it keeps the right one, and the cycle table (bottom right) shows the learning. An NVIDIA GPU makes the green forecast ghost smooth. Without one it runs on CPU and the ghost lags; everything else works. On macOS the launcher uses `mjpython`, which MuJoCo's viewer requires.

**In the window:** dark blue = real beam; green = TabPFN's predicted position in 1 s; orange = physics model with the typed-in 0.5 m sling. Top left: mode, state, current cycle timer. Top right: both forecasts, the last 1-s check, the anti-sway setting and what's expected for this move (TabPFN prediction, or measured if already tried on this load). Bottom right: every cycle's time, expected → actual wait, placement, OK/MISS.

## Run it

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
python3 -I data_tools/download_dataset.py           # lab-crane data, 11 MB, CC BY 4.0
set -a; . ./.env; set +a; export TABPFN_NO_BROWSER=1       # TABPFN_TOKEN; accept the TabPFN-3.5 licence first
.venv/bin/python exp1_real.py                 # 3 held-out tests, 4 predictors (~2 min)
.venv/bin/python exp2_real.py                 # adaptation curve + physics+TabPFN (~5 min)
MUJOCO_GL=egl .venv/bin/python mujoco_crane.py --check --frame
MUJOCO_GL=egl .venv/bin/python mujoco_demo.py # fleet data, held-out job, TabPFN, video (~5 min)
MUJOCO_GL=egl .venv/bin/python mujoco_closed_loop.py   # closed loop, 3 strategies x 12 loads + video (~10 min)
MUJOCO_GL=egl .venv/bin/python benchmark.py            # fair baselines, 9 strategies x 5 seeds x 12 loads (~15 min)
MUJOCO_GL=egl .venv/bin/python playground_precompute.py # 81-setting grid + fleet rows (~2 min)
MUJOCO_GL=egl .venv/bin/python render_clip.py --rope 5.2 --sling 2.8 --payload 0.7 --speed 0.9
MUJOCO_GL=egl .venv/bin/python render_clip.py --plain --rope 4.5 --sling 2.5 --out results/clip_plain_swing.mp4
.venv/bin/python make_video.py                 # narrated explainer -> results/explainer.mp4 (needs a Piper voice, see the script)
MUJOCO_GL=glfw .venv/bin/python live_crane.py      # LIVE 3D window: TabPFN predicts 1 s ahead in real time
MUJOCO_GL=glfw .venv/bin/python live_pick_place.py # LIVE pick and place with anti-sway tuning keys
MUJOCO_GL=glfw .venv/bin/python live_pick_place.py --manual   # one cycle per Enter; --stopped starts idle
MUJOCO_GL=glfw .venv/bin/python live_pick_place.py --auto-tune # TabPFN chooses the anti-sway setting (key 3)
MUJOCO_GL=egl .venv/bin/python fault_guard.py      # safety guard under faults (wrong period sensor, gust), 144 moves (~20 min)
```

`python3 -I exp1_real.py --no-ml` runs only the physics baselines, with the standard library.

## Files

| File | What |
|---|---|
| `real_data.py` | loads the lab-crane runs into 10 Hz rows (12 features, targets +0.5 s / +1.0 s); pendulum baseline |
| `exp1_real.py`, `exp2_real.py` | real-data experiments; results in `results/*.json` |
| `mujoco_crane.py`, `mujoco_demo.py` | MuJoCo overhead crane (rail, trolley, rope, hook, slings, beam), demo and video |
| `mujoco_closed_loop.py` | closed loop: TabPFN chooses speed and anti-sway tuning per move, vs. industry anti-sway; ZV and robust ZVD shapers |
| `fault_guard.py` | safety guard under faults (wrong period sensor, gust): lowering on arrival, the settle rule, physics and TabPFN guards (single check, 1 s in a row, plus speed check) |
| `benchmark.py` | fair-baseline benchmark: adaptive and robust shapers, TabPFN, gradient-boosted trees, 5 seeds with 95% intervals |
| `live_pick_place.py` | **live pick and place**: hoist lowers, grabs the beam (weld), lifts, travels, settles, places it in the other bay, releases, repeats; Enter start/stop, 1 auto / 2 manual; ←/→ change the anti-sway's assumed sling (wrong 0.5 m: 69.5 s cycle; right 2.0 m: 47 s) |
| `live_crane.py` | **live** MuJoCo window: the crane shuttles between bays, TabPFN's 1-s-ahead ghost updates in real time; change rope/sling/payload/speed with keys (Up/Down, PgUp/PgDn, Home/End, Ins/Del) or by typing `rope 5` in the terminal |
| `playground_precompute.py`, `render_clip.py` | 81-setting grid with precomputed predictions, and an MP4 clip for any parameters |
| `make_figures.py` | figures in `figures/` from the saved results (no simulation needed) |
| `make_video.py` | the narrated explainer video `results/explainer.mp4` (Piper TTS voice, photos in `docs/img/real/`) |
| `docs/` | `report.html` (the full project report) and `img/` (README pictures) |
| `data_tools/` | dataset download, the period check (measured vs. textbook pendulum), an xlsx reader |
| `DATASETS.md` | dataset search and citation |

## Origin and credits

The project started in November 2026 as part of a team hackathon repository with [Jaseelkt007](https://github.com/Jaseelkt007) ([`priorlab_berlin_hack`](https://github.com/Jaseelkt007/priorlab_berlin_hack), branch `crane`); the crane work there was written by [Piranish](https://github.com/Piranish). Further work after the event, by Piranish, in this repository: the standalone project, the fair-baseline benchmark (robust and adaptive input shapers, 5 seeds, 95% intervals), the licence-free gradient-boosting comparison and the revised conclusions.

TabPFN: Hollmann et al., *Accurate predictions on small data with a tabular foundation model*, Nature 2025; model and weights by Prior Labs (TabPFN-3.5, non-commercial licence). Input shaping: Singer & Seering 1990 (ZV and the robust ZVD shaper).

Parts of the code and documentation were written with AI assistance (Claude); the design, experiments and conclusions were reviewed by the author.

## Data and credit

Lab tower-crane dataset: Alhassan, A., Arif, S. M. U., Talapiden, K., Shehu, M. A., Haruna, A., Do, T. (2025). *Trajectories and Payload Oscillations Data of Tower Crane Systems with varied Payload Masses, Shapes, and Cable Lengths for Machine Learning-Based Control, System Identification, and Industrial Automation*. Mendeley Data, V2. https://doi.org/10.17632/x69hyyv3zw.2, licensed CC BY 4.0. It is not stored in this repo: `data_tools/download_dataset.py` fetches it.

## License

Code: MIT, see [`LICENSE`](LICENSE). Not covered by it: the TabPFN-3.5 weights (Prior Labs, non-commercial licence, not included; downloaded with your own key), the lab-crane dataset (CC BY 4.0, downloaded by `data_tools/download_dataset.py`), and the photos in `docs/img/real/` (CC BY-SA 4.0, see [`CREDITS.md`](docs/img/real/CREDITS.md)); the video `results/explainer.mp4` contains those photos and is shared under CC BY-SA 4.0.

---

<p align="center"><b><i>Physics keeps control. The forecast looks one second ahead.</i></b></p>
