# CorridorX — Hackathon Submission Package (AICUXORA 2027 · PS-03)

**Problem Statement:** **PS-03 — Dynamic Micro-Traffic & Signal Optimization via Multi-Agent RL**  
**Team Members:** Sathya Sai S · Sudharshini Manikandan · Jai Kishore K  
**Track / Organizer:** AI / ML · IncuX AI × Elan & nVision, IIT Hyderabad (`aicuxora.incuxai.com`)  
**Repository:** `https://github.com/manisudhi/smartindiantraffic`  
**Live Interactive 3D Demo (Cloudflare Tunnel):** `https://complicated-arcade-tattoo-batteries.trycloudflare.com/`  
**24/7 Static 3D Showcase (GitHub Pages):** `https://manisudhi.github.io/smartindiantraffic/`  
**Live Interactive 3D & Presentation Deck:** [`docs/AICUXORA_PS03_Presentation.pdf`](docs/AICUXORA_PS03_Presentation.pdf) · [`docs/AICUXORA_PS03_Presentation.pptx`](docs/AICUXORA_PS03_Presentation.pptx)

---

## 1. Portal Submission Checklist (Except Demo Video)

| Hackathon Requirement | Status | Location in Repository |
|---|---|---|
| Public GitHub Repository & `README.md` | Ready | `README.md` |
| Environment Config Example | Ready | `.env.example`, `requirements.txt`, `Dockerfile` |
| SUMO 2×3 Mixed Lane-Free Grid (`SL2015`) | Ready | `sumo_net/grid_2x3.net.xml`, `sumo_net/tls_phases.json`, `env/traffic_env.py` |
| Reproducible Training & Evaluation Scripts | Ready | `scripts/train.py`, `scripts/train_phase2.py`, `scripts/train_phase3.py`, `scripts/evaluate_all.py`, `scripts/evaluate_v2.py` |
| Learned Signal-Timing Policies | Ready | `checkpoints/phase3/ippo_best.pt` (`IPPO Corridor`), `checkpoints/phase2/clearance.json` |
| Baseline Comparison Report (`Fixed-Time`, `Actuated`, `Max-Pressure`) | Ready | `results/demo_limits_report.md`, `results/demo_limits_eval.json`, `results/report.md` |
| Technical Documentation (State, Action, Reward, Coordination) | Ready | Below (`§2–§4`) + `docs/corridor.md` + `docs/3d_architecture_and_logics.md` |
| Working Live 3D Prototype + Static Web Demo | Ready | `run_demo.py`, `backend/`, `frontend/`, `.github/workflows/pages.yml` |
| Pitch Deck (`PPTX` + `PDF`) | Ready | `docs/AICUXORA_PS03_Presentation.pptx`, `docs/AICUXORA_PS03_Presentation.pdf` |
| Demo Video (~3 min pitch) | User Action | `results/final/corridor.webm` + live HUD capture |

---

## 2. Technical Architecture (PS-03 Spec Summary)

### A. Non-Lane-Based SUMO Micro-Simulation (`env/traffic_env.py`, `env/config.py`)
- **Network:** Curved, staggered 2×3 left-hand urban grid (`J1..J6` signalized junctions) built with `sumo_net/grid_2x3.net.xml`, using SUMO `SL2015` sublane model (`--lateral-resolution 0.5`, `--step-length 1.0`, `--time-to-teleport -1`, bluelight OFF).
- **Mixed Indian Traffic Classes:**
  - `two_wheeler` (PCU `0.5`, `1.2` pax, length `2.0 m`)
  - `auto_rickshaw` (PCU `1.2`, `2.5` pax, length `2.7 m`)
  - `car` (PCU `1.0`, `2.0` pax, length `4.2 m`)
  - `bus` (PCU `3.0`, `40.0` pax, length `10.5 m`)
  - `ambulance` (PCU `1.0`, `1.0` pax, length `5.0 m`, priority weight `200×`)

### B. State / Observation Space (`env/observation.py`, `env/sublane.py`, `env/corridor.py`)
- **Base per-junction observation (`OBS_DIM = 147`):**
  - `4 approaches × 19` features: 3 longitudinal distance zones (`0–25 m`, `25–75 m`, `75–150 m` passenger load, PCU occupancy, speed ratio), 4 near-stop-line (`<= 40 m`) turn-blinker demand features, 3 front-row (`<= 12 m`) Left/Straight/Right occupancy features, max queue wait (`120 s` scale), local ambulance flag & ETA (`60 s` scale).
  - Downstream outgoing edge occupancies (`4`), current phase one-hot (`8`), phase timing/masking (`3`), approach geometry (`8`), and 4 neighbor junction summary slots (`4 × 12`).
- **Sublane + Clearance augmentation (`DIM = 283`):**
  - Lateral band + front-row (`0–25 m`) `4 lateral × 3 turn (L/S/R)` spatial blinker cells (`4 × 34 = 136` features), plus Ridge-fitted queue clearance time predictions (`checkpoints/phase2/clearance.json`) for Through/Left and Right cohorts under a 20 s green window.
- **Corridor MARL observation (`P3 = 315` per junction; `STATE_DIM = 1904`):**
  - Appends `8 phases × 4` upstream ambulance corridor handoff & reservation features (`request load`, `urgency`, `clearance time`, `preemption request active`).
  - **Realistic Sensing Constraint:** Future routes are **never** leaked; intent is sensed strictly via vehicle turn blinkers within `INDICATOR_ZONE_M = 40.0 m` and upstream junction handoffs.

### C. Action Space & Timing Safety (`env/config.py`, `sumo_net/tls_phases.json`)
- **8 Signal Phases (`P0..P7`, verified 0-conflict against SUMO `<request foes>`):**
  - `0`: `EW_through_left`, `1`: `NS_through_left`
  - `2`: `EW_protected_right`, `3`: `NS_protected_right`
  - `4`: `N_all`, `5`: `E_all`, `6`: `S_all`, `7`: `W_all`
- **Mandatory Safety Transitions:** `STEP_DURATION = 5 s`, `YELLOW_DURATION = 3 s`, `ALL_RED_DURATION = 2 s`, `MIN_GREEN = 10 s` (`MIN_PREEMPT_GREEN = 5 s`), `MAX_GREEN = 60 s`.

### D. Multi-Agent Reward & Coordination (`env/reward.py`, `backend/preemption.py`, `backend/controllers.py`)
- **Mixed Neighbor-Cooperative Reward (`REWARD_MIX_BETA = 0.8`):** `r_i + 0.8 × mean(neighbor rewards)` balancing passenger-weighted delay, `200×` ambulance delay penalty + `10×` ETA progress reward, junction-box blocking (`25.0`), downstream spillback (`30.0` at `occ >= 0.85`), pending backlog (`5.0`), convex starvation (`> 90 s`), and switching cost (`5.0`), normalized by `400.0`.
- **Emergency Priority FSM + Deterministic Max-Pressure Fallback:**
  - `EmergencyScheduler` groups compatible ambulance phases and triggers per-(ambulance, junction) cooldowns on blockage (`stall_timeout = 12 s`) so jammed junctions never deadlock.
  - Under `IPPO Corridor` live control, non-preempted junctions fall back to deterministic valid `Max-Pressure` only when `downstream_occ >= 0.85`, `max_queue_wait >= 60 s`, or `junction_stress >= 75%`.

---

## 3. Regenerated Benchmark Summary (Capped Live-Demo Policy, 28 Runs)

Non-backfill caps (`active_cap`: `100–400`, inflow `720–1,440 veh/hr`, mutual exclusion between static and dynamic spawning, `--time-to-teleport -1`, bluelight OFF):

| Scenario | Group | Fixed PaxWait / AmbDelay | Actuated PaxWait / AmbDelay | IPPO Corridor + Priority PaxWait / AmbDelay |
|---|---|---:|---:|---:|
| `cars_light` (cap 100) | Main Demo | 93.13 s / - | 78.98 s / - | **31.91 s** / - |
| `mixed` (cap 180) | Main Demo | 90.29 s / 61.26 s | 77.94 s / 57.53 s | **46.70 s** / **5.10 s** |
| `peak` (cap 300) | Main Demo | 93.41 s / 73.20 s | 85.89 s / 73.97 s | **41.79 s** / **4.45 s** |
| `rush_asymmetric` (cap 350) | Main Demo | 101.96 s / 71.55 s | 96.62 s / 104.12 s | **46.09 s** / **6.84 s** |
| `ambulance_frequent` (cap 300) | Main Demo | 102.14 s / 62.37 s | 81.81 s / 56.38 s | **49.36 s** / **9.26 s** |
| `amb_multi_junction` (cap 350) | Main Demo | 81.78 s / 68.70 s | 65.41 s / 64.83 s | **48.80 s** / **10.14 s** |
| `amb_bus_blocked` (cap 400) | Stress Only | 104.75 s / 65.29 s | 101.98 s / 51.89 s | **70.84 s** / **6.30 s** |

- **Zero invalid actions (`0`), zero teleports (`0`), zero conflicting greens (`0`), and strict cap compliance (`max_active <= active_cap`) across all 28 evaluation runs.**

---

## 4. Portal Copy-Paste Summary (Project Title & Abstract)

- **Title:** `CorridorX: Corridor-Aware MARL & Live 3D Digital Twin for Indian Mixed-Traffic Signal Control (PS-03)`
- **Short Abstract (for submission forms):**
  > Urban Indian intersections experience non-lane-based mixed traffic (`two_wheeler`, `auto_rickshaw`, `car`, `bus`, and `ambulance`), severe turning stop-line deadlocks, and multi-junction non-stationarity where Fixed-Time and Actuated signals fail. We built an end-to-end **SUMO (`SL2015`, 0.5 m sublane) + PyTorch MARL (`IPPO Corridor`) + Three.js Live 3D Digital Twin** across a curved 2×3 urban grid (`J1–J6`) with 0-conflict 8-phase control, realistic 40 m turn-signal sensing (no future-route oracle), Ridge stop-line queue clearance forecasting, a deadlock-free `EmergencyScheduler` FSM, and a deterministic `Max-Pressure` safety fallback (`occ >= 0.85`, `wait >= 60 s`, `stress >= 75%`). Across capped live-demo benchmarks (`720–1,440 veh/hr`), `IPPO Corridor` cuts `Peak Hour` passenger wait by **55%** (`93.4 s → 41.8 s`) and ambulance delay by **94%** (`73.2 s → 4.45 s`) with zero invalid actions, zero teleports, and zero signal conflicts—streamed live alongside a synchronized **Live 3D Duel** comparison and **Judge Replay**.

---

## 5. Verification Commands

```bash
python run_demo.py --check
python -m unittest -v scripts.test_dynamic_scenarios scripts.test_protocol_catalog scripts.test_server_corridor scripts.test_final
python run_demo.py
```
