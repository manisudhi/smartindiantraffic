# Demo Scenario Limits — Regenerated Evaluation Report

Regenerated after applying the **Demo Scenario Limits and Change Plan** (removing all 9 optional scenarios, enforcing non-backfill active caps and mutual exclusion of static vs. dynamic demand, setting `IPPO Corridor` (`corridor`) as the default demo controller with emergency priority + deterministic Max-Pressure safety fallback).

> **Historical note:** Earlier frozen reports (`results/report.md`, `results/final/report.md`) evaluated prior higher-inflow/optional suites and do not describe this configuration. All metrics below come directly from identical capped `ScenarioDirector` runs (`900 s` horizon for urban scenarios; `600 s` for multi-ambulance scenarios; `--time-to-teleport -1`; bluelight OFF; `retain_rejected=False`).

## Demand Policy & Scenario Catalog

- `active_cap` is a strict upper bound on simultaneous active vehicles.
- Rejected vehicles when at cap or blocked at entry edges are **never** backfilled or recreated later, and no catch-up bursts are generated when active count drops below `active_cap`.
- Static route files are frozen whenever `ScenarioDirector.dynamic_mode` is active so static and dynamic inflows never run simultaneously.

| Scenario | Classification | Active Cap | Burst Timing | Effective Inflow | Default Seed |
|---|---|---:|---|---:|---:|
| `cars_light` | **Main Demo** | 100 | `2 vehicles / 10 s` | 720 veh/hr | 100 |
| `mixed` | **Main Demo** | 180 | `4 vehicles / 10 s` | 1,440 veh/hr | 100 |
| `peak` | **Main Demo** | 300 | `4 vehicles / 10 s` | 1,440 veh/hr | 200 |
| `rush_asymmetric` | **Main Demo** | 350 | `6 vehicles / 15 s` | 1,440 veh/hr | 100 |
| `ambulance_frequent` | **Main Demo** | 300 | `3 vehicles / 15 s` | 720 veh/hr | 100 |
| `amb_multi_junction` | **Main Demo** | 350 | `4 vehicles / 15 s` | 960 veh/hr | 0 |
| `amb_bus_blocked` | **Stress Only** | 400 | `4 vehicles / 15 s` | 960 veh/hr | 0 |

## Controller Comparison Summary

`IPPO Corridor + Priority` triggers the emergency scheduler on active ambulance approaches and activates a deterministic `Max-Pressure` fallback strictly when `downstream_occ >= 0.85`, `max_queue_wait >= 60 s`, or `junction_stress >= 75%` (selecting a safer valid phase without modifying demand).

### Main Demo Scenarios (Normal Operating Envelope)

| Scenario | Controller | Max Active / Cap | Pax Wait (s/pax) | Amb Delay (s/amb) | Avg Queue (veh) | Throughput (veh) | Completion (%) | Teleports | Invalid | Conflicts |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `cars_light` | Fixed-Time | 35 / 100 | 93.13 | 0.00 | 12.33 | 381 | 92.48% | 0 | 0 | 0 |
| `cars_light` | Actuated | 37 / 100 | 78.98 | 0.00 | 10.33 | 386 | 93.69% | 0 | 0 | 0 |
| `cars_light` | IPPO Corridor (Policy) | 26 / 100 | 32.78 | 0.00 | 4.23 | 391 | 94.90% | 0 | 0 | 0 |
| `cars_light` | **IPPO Corridor + Priority** | **26 / 100** | **31.91** | **0.00** | **3.95** | **392** | **95.15%** | 0 | 0 | 0 |
| `mixed` | Fixed-Time | 76 / 180 | 90.29 | 61.26 | 25.11 | 730 | 91.48% | 0 | 0 | 0 |
| `mixed` | Actuated | 68 / 180 | 77.94 | 57.53 | 19.72 | 744 | 93.23% | 0 | 0 | 0 |
| `mixed` | **IPPO Corridor (Policy)** | **62 / 180** | **44.14** | 7.18 | **14.18** | **748** | **93.73%** | 0 | 0 | 0 |
| `mixed` | IPPO Corridor + Priority | 64 / 180 | 46.70 | **5.10** | 15.03 | 747 | 93.61% | 0 | 0 | 0 |
| `peak` | Fixed-Time | 74 / 300 | 93.41 | 73.20 | 24.77 | 1,336 | 95.63% | 0 | 0 | 0 |
| `peak` | Actuated | 70 / 300 | 85.89 | 73.97 | 20.87 | 1,347 | 96.42% | 0 | 0 | 0 |
| `peak` | IPPO Corridor (Policy) | 59 / 300 | 42.17 | 6.14 | **12.07** | 1,347 | 96.42% | 0 | 0 | 0 |
| `peak` | **IPPO Corridor + Priority** | **61 / 300** | **41.79** | **4.45** | 13.41 | **1,349** | **96.56%** | 0 | 0 | 0 |
| `rush_asymmetric` | Fixed-Time | 74 / 350 | 101.96 | 71.55 | 23.27 | 896 | 93.72% | 0 | 0 | 0 |
| `rush_asymmetric` | Actuated | 71 / 350 | 96.62 | 104.12 | 21.08 | 902 | 94.35% | 0 | 0 | 0 |
| `rush_asymmetric` | **IPPO Corridor (Policy)** | **57 / 350** | **37.72** | **5.79** | **10.12** | **914** | **95.61%** | 0 | 0 | 0 |
| `rush_asymmetric` | IPPO Corridor + Priority | 59 / 350 | 46.09 | 6.84 | 14.50 | 905 | 94.67% | 0 | 0 | 0 |
| `ambulance_frequent` | Fixed-Time | 38 / 300 | 102.14 | 62.37 | 12.06 | 624 | 95.27% | 0 | 0 | 0 |
| `ambulance_frequent` | Actuated | 34 / 300 | 81.81 | 56.38 | 10.29 | 626 | 95.57% | 0 | 0 | 0 |
| `ambulance_frequent` | IPPO Corridor (Policy) | 29 / 300 | **45.96** | 14.44 | 5.22 | **636** | **97.10%** | 0 | 0 | 0 |
| `ambulance_frequent` | **IPPO Corridor + Priority** | 30 / 300 | 49.36 | **9.26** | **4.58** | **636** | **97.10%** | 0 | 0 | 0 |
| `amb_multi_junction` | Fixed-Time | 51 / 350 | 81.78 | 68.70 | 15.20 | 321 | 89.42% | 0 | 0 | 0 |
| `amb_multi_junction` | Actuated | 46 / 350 | 65.41 | 64.83 | 12.73 | 321 | 89.42% | 0 | 0 | 0 |
| `amb_multi_junction` | IPPO Corridor (Policy) | 41 / 350 | 49.32 | 11.26 | **8.38** | **324** | **90.25%** | 0 | 0 | 0 |
| `amb_multi_junction` | **IPPO Corridor + Priority** | **43 / 350** | **48.80** | **10.14** | 9.38 | 318 | 88.58% | 0 | 0 | 0 |

### Stress-Only Scenario (`amb_bus_blocked` — Intentional Curb Bus Obstruction)

| Scenario | Controller | Max Active / Cap | Pax Wait (s/pax) | Amb Delay (s/amb) | Avg Queue (veh) | Throughput (veh) | Completion (%) | Teleports | Invalid | Conflicts |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `amb_bus_blocked` | Fixed-Time | 53 / 400 | 104.75 | 65.29 | 17.23 | 277 | 86.29% | 0 | 0 | 0 |
| `amb_bus_blocked` | Actuated | 48 / 400 | 101.98 | 51.89 | 14.71 | 281 | 87.54% | 0 | 0 | 0 |
| `amb_bus_blocked` | IPPO Corridor (Policy) | 43 / 400 | **70.31** | 19.60 | **10.29** | **290** | **90.34%** | 0 | 0 | 0 |
| `amb_bus_blocked` | **IPPO Corridor + Priority** | 45 / 400 | 70.84 | **6.30** | 10.40 | **290** | **90.34%** | 0 | 0 | 0 |

## Acceptance Checklist Verification

1. UI subtitles and banner metadata display exact active cap and burst/effective inflow rates (`720–1,440 veh/hr`).
2. Active vehicle counts stayed strictly within `active_cap` across all 28 evaluation runs (`max_active <= active_cap`).
3. Rejected/blocked vehicles are discarded (`retain_rejected=False`) and never recreated later.
4. No catch-up burst is produced when active counts drop below `active_cap`.
5. Static and dynamic demands are mutually exclusive in both single-view (`backend/sim_process.py`) and Duel (`backend/compare.py`).
6. `IPPO Corridor` produced `0` invalid actions across all 28 runs.
7. `0` conflicting-green events across all runs.
8. `0` teleports across all runs.
9. All metrics above were regenerated after the demand-limit changes (`results/demo_limits_eval.json`).
10. Normal main-demo scenarios (`cars_light`, `mixed`, `peak`, `rush_asymmetric`, `ambulance_frequent`, `amb_multi_junction`) are cleanly separated from the `Stress only` scenario (`amb_bus_blocked`).
