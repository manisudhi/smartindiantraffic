# CorridorX — Multi-Agent RL Traffic Signal Control (PS-03)

Multi-agent reinforcement learning (MARL) control of 6 signalized intersections on a 2×3 left-hand SUMO urban grid with Indian mixed, lane-free (`SL2015`) traffic (`two_wheeler`, `auto_rickshaw`, `car`, `bus`, `ambulance`), compared against `Fixed-Time`, `Actuated`, and `Max-Pressure` baselines and streamed live into a Three.js 3D city viewer.

## Corridor experiments and jury demo

[Hackathon Submission Package & Portal Guide](SUBMISSION.md) · [Presentation Deck (PDF)](docs/AICUXORA_PS03_Presentation.pdf) ([PPTX](docs/AICUXORA_PS03_Presentation.pptx)) · [Regenerated Demo Limits Report](results/demo_limits_report.md) · [Historical Corridor Report](results/final/report.md) · [Three-minute video](results/final/corridor.webm) · [Offline walkthrough](results/final/walkthrough.html) · [Reproduction guide and jury notes](docs/corridor.md)

The live demo defaults to **IPPO Corridor** (`corridor`) with emergency priority and a deterministic **Max-Pressure** safety fallback (triggered only when `downstream_occ >= 0.85`, `max_queue_wait >= 60 s`, or `junction_stress >= 75%`), alongside the three classical baselines (**Fixed-Time**, **Actuated**, and **Max-Pressure**). Use **Live 3D Duel** for independent, synchronized SUMO comparisons.

### Live Demo Demand Limits (Non-Backfill Policy)

- **`active_cap`** strictly limits simultaneous active vehicles in the live simulation.
- **No backfill / catch-up:** Vehicles rejected at the cap are never recreated later, and no catch-up bursts are generated when active count drops below the cap.
- Static route files and dynamic bursts never run simultaneously (`freeze_static_spawns()` isolates dynamic mode).

| Scenario | Group | Active Cap | Burst Timing | Effective Inflow |
|---|---|---:|---|---:|
| `cars_light` | Main Demo | 100 | `2 veh / 10 s` | 720 veh/hr |
| `mixed` | Main Demo | 180 | `4 veh / 10 s` | 1,440 veh/hr |
| `peak` | Main Demo | 300 | `4 veh / 10 s` | 1,440 veh/hr |
| `rush_asymmetric` | Main Demo | 350 | `6 veh / 15 s` | 1,440 veh/hr |
| `ambulance_frequent` | Main Demo | 300 | `3 veh / 15 s` | 720 veh/hr |
| `amb_multi_junction` | Main Demo | 350 | `4 veh / 15 s` | 960 veh/hr |
| `amb_bus_blocked` | Stress Tests (`Stress only`) | 400 | `4 veh / 15 s` | 960 veh/hr |

## Setup (Python 3.10–3.12 & Node 20+)

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS / WSL:
source .venv/bin/activate

pip install -r requirements.txt
cd frontend && npm install && cd ..
```

Verify SUMO (`sumo`, `libsumo` / `traci`), Python packages, Node 20+, checkpoints, replay data, and frontend dependencies:

```bash
python run_demo.py --check
```

## One-Command Live 3D Demo

```bash
python run_demo.py
```

- Launches the FastAPI + WebSocket backend (`uvicorn backend.server:app`, default `http://127.0.0.1:8000`) and Vite Three.js frontend (default `http://127.0.0.1:5173`), opens the browser automatically, and stops both cleanly on `Ctrl+C`.
- Defaults to `peak` (`4 vehicles / 10s`, effective inflow `1,440 veh/hr`, simultaneous `active_cap = 300`, `120 s` warm-up on start/reset) on the curved, staggered 2×3 city network with CC0 GLB vehicles, PBR roads/buildings, HDRI sky lighting, and **`IPPO Corridor`** (`corridor`) active.
- Optional flags: `--port <backend_port>`, `--frontend-port <frontend_port>`, `--no-browser`, `--check`.
- In the 3D UI, switch live between `Fixed-Time`, `Actuated`, `Max-Pressure`, and `IPPO Corridor`, switch between the 6 **Main Demo Scenarios** (`cars_light`, `mixed`, `peak`, `rush_asymmetric`, `ambulance_frequent`, `amb_multi_junction`) or the **Stress only** test (`amb_bus_blocked`), trigger `Spawn Ambulance` + `Follow Amb`, or open **Judge Replay** / **Live 3D Duel**.

## Project Structure

- `sumo_net/` — Curved `grid_2x3.net.xml`, `tls_phases.json`, 50 train/test `.rou.xml` demand files (`sumo_net/demand/train/`, `sumo_net/demand/test/`), and `peak` rush-hour `.rou.xml` files (`sumo_net/demand/peak/`)
- `env/` — Multi-agent SUMO environment (`OBS_DIM=107`, `STATE_DIM=656`, safety timing & action masking, unified `MetricsTracker`, reward shaping)
- `baselines/` — Tuned `Fixed-Time`, `Actuated`, `Max-Pressure`, and `PreemptionWrapper` controllers
- `marl/` — Custom PyTorch PPO/MAPPO trainer (`Actor`, `CentralCritic`, `LocalCritic`, `RunningMeanStd`, `VecTrafficEnv`, CPU inference `MARLController`)
- `backend/` — FastAPI + WebSocket simulation server (`server.py`, `sim_process.py`)
- `frontend/` — Vite + Three.js 3D Indian city renderer (`22` CC0 GLBs, `5` PBR texture sets, `1` HDRI in `frontend/public/` — see [docs/ASSETS.md](docs/ASSETS.md)), HUD, rolling KPI chart, and Judge Replay view
- `checkpoints/` — Trained `IPPO Corridor` policy checkpoint (`phase3/ippo_best.pt`) and fitted clearance model (`phase2/clearance.json`)
- `scripts/` — Phase smoke tests (`smoke_phase1.py`–`smoke_phase6.py`), `build_network.py`, `make_demand.py`, `train.py`, `plot_curves.py`, `evaluate_all.py`, `make_report.py`, `record_replay.py`
- `results/` — Held-out evaluation CSV (`eval.csv`), `eval_peak.csv`, summary JSON (`eval_summary.json`), plots (`*.png`), `report.md`, `peak_report.md`, and `replay/`
- `docs/` — [SPEC.md](docs/SPEC.md), [ASSETS.md](docs/ASSETS.md), upgrade screenshots (`docs/screenshots/baseline/`, `stage1/`..`stage7/`)
- `HANDOFF.md` — Turn-by-turn team handoff log and exact verification commands

## Reproducing Training, Evaluation & Smoke Tests

```bash
# Train / re-plot validation learning curves (train split only; test seeds 100..104 never touched)
python scripts/train.py --algo mappo --steps 26880 --workers 6 --rollout-steps 64 --horizon 600 --val-horizon 600 --eval-every 2688 --epochs 4 --minibatch-size 256 --seed 0
python scripts/plot_curves.py

# Multi-ambulance upgrade: regression suite & synchronized v2 evaluation (peak + 6 multi-amb scenarios)
python scripts/make_multi_amb_demand.py
python scripts/test_regression_suite.py
python scripts/evaluate_v2.py --suite all --workers 6

# Full unseen test evaluation (7 controllers x 5 scenarios x 5 test seeds = 175 runs, 1800 s) & report
python scripts/evaluate_all.py --workers 6
python scripts/make_report.py

# Phase smoke tests
python scripts/smoke_phase1.py
python scripts/smoke_phase2.py
python scripts/smoke_phase3.py
python scripts/smoke_phase4.py
python scripts/smoke_phase5.py
python scripts/smoke_phase6.py
```

## Historical Unseen Test Evaluation Summary (Pre-Limit Benchmark, 175 Runs, 1800 s Horizon)

> For the current capped live-demo benchmark (`720–1,440 veh/hr`, non-backfill caps), see [results/demo_limits_report.md](results/demo_limits_report.md). The table below preserves the earlier historical 175-run unseen benchmark.

Evaluated on unseen `split="test"` (`cars_light`, `mixed`, `rush_asymmetric`, `spillback_stress`, `ambulance_frequent`) × seeds `100..104`, `--time-to-teleport -1`, `bluelight` OFF, with zero dropped seeds and unified finished + active + uninserted vehicle accounting. See [results/report.md](results/report.md) for full per-scenario tables, plots, and honest limits.

| Controller | PaxWait (s/pax) | AmbDelay (s/amb) | CorridorTime (s) | AvgQueue (veh) | Throughput (veh) | Backlog (veh) | Teleports |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Fixed-Time** | 94.20 ± 10.74 | 76.30 ± 12.11 | 153.24 ± 14.09 | 34.51 ± 14.19 | 907.9 ± 306.2 | 0.04 ± 0.20 | 0.00 ± 0.00 |
| **Actuated** | 77.93 ± 4.94 | 65.20 ± 6.66 | 142.72 ± 8.46 | 25.54 ± 9.24 | 918.8 ± 313.5 | 0.04 ± 0.20 | 0.00 ± 0.00 |
| **Max-Pressure** | 91.77 ± 56.24 | 59.94 ± 33.87 | 136.69 ± 31.82 | 46.33 ± 46.27 | 860.0 ± 248.0 | 1.16 ± 3.86 | 0.04 ± 0.20 |
| **IPPO** | **55.35 ± 5.46** | 22.57 ± 6.16 | 100.74 ± 6.65 | **22.40 ± 8.80** | **922.5 ± 315.8** | 0.04 ± 0.20 | 0.04 ± 0.20 |
| **IPPO-coop** | 56.28 ± 4.60 | 25.27 ± 5.38 | 103.43 ± 7.02 | 23.48 ± 9.05 | 921.5 ± 315.9 | 0.04 ± 0.20 | 0.00 ± 0.00 |
| **MAPPO** | 62.04 ± 5.19 | 23.24 ± 5.98 | 101.49 ± 7.09 | 26.28 ± 9.45 | 918.8 ± 315.7 | 0.04 ± 0.20 | 0.04 ± 0.20 |
| **MAPPO+Preempt** | 61.88 ± 6.28 | **11.19 ± 3.00** | **89.65 ± 4.74** | 26.26 ± 10.29 | 917.4 ± 313.4 | 0.04 ± 0.20 | 0.00 ± 0.00 |

*Modeling note*: SUMO vehicle PCU values and passenger weights in `env/config.py` are modeling assumptions, not empirical field measurements.
