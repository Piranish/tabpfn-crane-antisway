# Crane sway with TabPFN, explained in pictures

> **One line:** an overhead crane's load keeps swinging after every move. This project explores whether TabPFN, a model that
> learns from examples instead of training, can predict **where the load will be in 1 second** from the crane's own sensors,
> and whether it can choose the anti-sway setting before each move. It is work in progress, tested on recorded lab-crane
> data and in a MuJoCo simulation; the results are observations from this setup, not validated performance.

Full project report (interactive, all charts): https://piranish.github.io/tabpfn-crane-antisway/docs/report.html · source [`docs/report.html`](docs/report.html)

---

## 1. The problem

Overhead cranes carry heavy loads on a rope through factories, warehouses and ports. Every start and stop makes the load
swing like a pendulum, and it cannot be set down safely until the swing has died out. Anti-sway control can cancel the
swing, but only if it knows the length of the rope and the slings, and the sling length is typed in by hand for every
load. A wrong value leaves the load swinging. The proposed idea: the crane learns the swing from its own sensors and
forecasts where the load will be one second ahead, as a safety layer, while classical anti-sway keeps control.

![the crane](results/still_b.png)

![anti-sway: two half pushes](figures/antisway.png)

```mermaid
flowchart LR
    P["📦 Beam picked at bay 1<br/>x = 1 m"] -->|"10 m trolley move"| Q["🟨 Bay 2, between racks<br/>x = 11 m, ±5 cm to place"]
    Q --> W["⏳ Load still swinging:<br/>operator waits to set down"]
    A["🔧 Anti-sway<br/>needs the sling length,<br/>typed in by hand"] -.->|"wrong sling →<br/>swing comes back"| W
```

| Thing | Value | Why it matters |
|---|---|---|
| Rope (hoist) | 3–7 m, measured | sets how slowly the load swings |
| Sling (rigging) | 0.5–3 m, **never measured** | the anti-sway guesses it; wrong guess = 20+ s of waiting |
| Rack clearance | 0.45 m | a bigger swing hits the racks |
| Set-down rule | within ±5 cm for 1 s | the wait to shorten |

The anti-sway only knows the pendulum someone **typed in**. The goal: the crane knows how **this** load really swings.

---

## 2. The questions tested

```mermaid
flowchart LR
    IN["Crane sensors so far"] --> Q1["❓ Where is the load in 1 s?<br/><b>offset from trolley</b> + 90% range<br/>(every 0.1 s)"]
    IN --> Q2["❓ Which anti-sway setting<br/>gives the shortest safe wait?<br/><b>wait + swing left</b> per setting<br/>(once per move)"]
```

---

## 3. The proposed pipeline

```mermaid
flowchart LR
    A["MuJoCo crane<br/>rail, trolley, rope, hook,<br/>sling, beam, racks"] --> B["Pick and place cycles<br/>random rope, sling,<br/>payload, speed"]
    B --> C["Sensors<br/>rope angle, encoders,<br/>load cell, plan"]
    C --> D["Table<br/>1 row per 0.1 s<br/>12 inputs"]
    D --> E1["Physics model<br/>(pendulum, typed-in sling)"]
    D --> E2["TabPFN<br/>(examples in context)"]
    E1 --> F["Load position in 1 s<br/>+ anti-sway choice"]
    E2 --> F
```

---

## 4. Learn on some loads, test on new ones

```mermaid
flowchart TB
    subgraph REAL["Real lab tower crane (Nazarbayev Univ., CC BY 4.0)"]
        R1["33 runs, 100 Hz<br/>cables 0.1–0.8 m, 3 payloads"]
    end
    subgraph SIM["MuJoCo overhead crane"]
        F["40 fleet jobs → 3,000 rows<br/>120 commissioning moves"]
        N["new loads never in the table<br/>(long slings, light beams)"]
    end
    R1 -->|"hold out a whole run:<br/>cable 0.5 m / beam / hoisting"| T1["🎯 Test on the real crane"]
    F -->|"context"| T2["🎯 Test in MuJoCo"]
    N --> T2
```

---

## 5. What one table row looks like

```mermaid
flowchart LR
    subgraph IN["12 INPUTS: crane sensors + plan"]
        direction TB
        a["<b>Load moving now</b><br/>off · doff"]
        b["<b>Memory</b><br/>off_m02 · off_m05 · amp2s"]
        c["<b>Pendulum</b><br/>L1 (rope) · payload_t"]
        d["<b>Push</b><br/>x · dx · ddx · plan_dx05 · plan_dx10"]
    end
    subgraph OUT["OUTPUT"]
        direction TB
        o1["offset from trolley in 1 s<br/>5% · 50% · 95%"]
    end
    IN --> OUT
```

The sling length is **never** a column: TabPFN has to read it from how the load moves. The anti-sway choice uses a
second, smaller row: **sway period · speed · tuning error** → **wait** and **swing left**.

---

## 6. How TabPFN predicts (no training)

```mermaid
flowchart LR
    CTX["📚 Context: 3,000 example rows<br/>inputs + what really happened 1 s later"] --> TP["TabPFN<br/>pre-trained foundation model<br/>(v3.5, Prior Labs)"]
    Q["❓ New moment<br/>12 inputs, answer unknown"] --> TP
    TP --> O["offset in 1 s<br/>5% · 50% · 95%"]
    O -.->|"1 s later the sensor shows the truth:<br/>the row joins the table"| CTX
```

- **No training, no tuning:** "fit" stores the table; a new load is handled by adding its rows.
- **Every moment is predicted on its own**; the memory columns carry the recent history.
- **2 models:** the forecast (regression with a range) and the anti-sway choice (wait + swing, per setting).

---

## 7. The opponent: physics + anti-sway

```mermaid
flowchart LR
    S["Typed-in sling<br/>0.5 m"] --> L["Pendulum length<br/>rope + hook + sling"]
    L --> P["Physics forecast<br/>(single pendulum)"]
    L --> Z["ZV anti-sway<br/>two half pushes,<br/>half a period apart"]
```

What cranes use today: exact if the length is right, wrong when the sling or the load shape differs.

---

## 8. Observations from the tests

| Test | Physics / industry | TabPFN | Where |
|---|---|---|---|
| Forecast, new payload (beam), after 5 s of its rows | 0.54 cm (fitted pendulum) | 0.10 cm, 90% range holds 91% | real lab crane |
| Forecast, hidden 2.5 m sling | 4.7 cm | 0.7 cm | MuJoCo, 27 runs |
| Forecast, all 81 settings | 2.2 cm | 0.8 cm | MuJoCo playground |
| 12 new loads, total time | 403 s | 261 s | MuJoCo closed loop, vs shaper set for the wrong sling |
| Same, vs adaptive shaper (measured period), 5 seeds | 187 s | 264 s | MuJoCo benchmark, 5 seeds: the adaptive shaper is faster |
| Live pick and place, 9 cycles | about 68 s / cycle | 49.6 s / cycle, 7 of 9 OK | MuJoCo live |

```mermaid
flowchart LR
    A["Cycle 1<br/>only commissioning rows<br/>picks 0.5 m: 23.7 s wait"] -->|"its own move<br/>joins the table"| B["Cycles 2–4<br/>tries 1.5 m and 1.0 m<br/>1.0 s and 3.0 s wait"]
    B -->|"measured result replaces the prediction"| C["Cycles 5–9<br/>1.5 m every time<br/>1.0 s wait, all OK"]
```

### Checks a reviewer will ask about

| Check | Answer |
|---|---|
| Real data? | The forecast is checked on a real lab crane; the full-size crane and closed loop are simulation. Every number says which. |
| Fair opponent? | Physics gets a fitted pendulum length on the lab crane; with the right sling it is more accurate, and the results show that. |
| Fewer inputs? | The forecast needs all 12 (5 nearly double the error); the anti-sway choice is as good with 3 (`ablation.py`). |
| Safer? | Not shown: nothing collided, so the differences are time. The 99% range is used as a "clear of the racks" rule. |
| What failed? | Timing the set-down alone: the position was right, but the load still moved at 15 cm/s. |

![real crane: textbook period is wrong](figures/real_crane_period.png)
![real crane: adaptation](figures/real_crane_adaptation.png)
![MuJoCo: forecast by sling](figures/forecast_by_sling.png)
![MuJoCo: closed loop](figures/closed_loop.png)
![live pick and place](figures/live_cycles.png)

---

## 9. What it could achieve, if it holds up

*Goals of the proposed implementation, not results. Each still needs testing on a full-size crane.*

- **Less dependence on typed-in settings:** the forecast reads the swing from motion, so a wrong sling entry would matter less.
- **An early warning before set-down:** a 1-s forecast with a range could warn or hold before an unsafe touchdown.
- **New loads without retraining:** an unseen load is handled by adding its rows.
- **No new hardware:** it uses signals an industrial crane already records.
- **A safety layer, not a replacement:** classical control keeps the crane; the forecast only advises.

## 10. What is real and what is simulated

| Part | Status |
|---|---|
| Forecast on the lab crane | **Real recorded data** (public Nazarbayev University dataset), evaluated offline |
| Full-size crane, closed loop, benchmark, live pick and place | **Simulated** in MuJoCo |
| Safety guard against faults | **Simulated** (144 moves): with a speed check the TabPFN guard held all faulty-sensor moves, physics let 3 through; with a healthy sensor physics was safer; no strategy handled a gust during lowering |
| Not done | full-size crane test, live sensor hardware, safety certification |

## 11. Try it

```sh
./run_live.sh                      # Linux / macOS: live pick and place, TabPFN chooses the anti-sway
powershell -File run_live.ps1    # Windows
.venv/bin/python check_setup.py
```

---

Full project report: [`docs/report.html`](docs/report.html) ([live](https://piranish.github.io/tabpfn-crane-antisway/docs/report.html)). Figures: `figures/` (made by `make_figures.py`).
