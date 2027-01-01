"""Unified live controller factory and multi-dimension policy adapter."""

from __future__ import annotations

import json
from typing import Any

import numpy as np

from backend.preemption import LivePreemptionWrapper
from backend.protocol import ControllerSpec, get_controller_spec, resolve_controller_id
from backend.scenario_director import compute_junction_stress
from baselines.actuated import ActuatedController
from baselines.base import BaseController
from baselines.emergency import AntiStarvationGuard
from baselines.fixed_time import FixedTimeController
from baselines.max_pressure import MaxPressureController
from env.config import (
    APPROACH_ORDER,
    JUNCTIONS,
    NORM_WAIT_SEC,
    OBS_DIM,
    OBS_DOWNSTREAM,
    OBS_PER_APPROACH,
)
from env.corridor import Corridor
from env.sublane import MODEL, augment, cohort, features, predictors, scan
from env.traffic_env import TrafficEnv

MP_FALLBACK_DOWNSTREAM_OCC: float = 0.85
MP_FALLBACK_MAX_WAIT_SEC: float = 60.0
MP_FALLBACK_STRESS_PCT: float = 75.0


def evaluate_safety_fallback_triggers(
    env: TrafficEnv | None,
    jid: str,
    obs_vec: Any,
    info: dict[str, Any],
    stress_map: dict[str, dict[str, Any]] | None = None,
) -> list[str]:
    """Return triggered deterministic Max-Pressure safety fallback reasons for junction ``jid``."""
    reasons: list[str] = []

    max_out_occ = 0.0
    out_occ_map = info.get("outgoing_occ") or (getattr(env, "_last_outgoing_occ", {}) if env is not None else {})
    out_edges = getattr(env, "_junction_out_edges", {}).get(jid, {}) if env is not None else {}
    if out_edges and out_occ_map:
        max_out_occ = max((float(out_occ_map.get(oid, 0.0)) for oid in out_edges.values()), default=0.0)
    else:
        dn_base = 4 * OBS_PER_APPROACH
        if len(obs_vec) >= dn_base + OBS_DOWNSTREAM:
            max_out_occ = max(float(obs_vec[dn_base + i]) for i in range(OBS_DOWNSTREAM))
    if max_out_occ >= MP_FALLBACK_DOWNSTREAM_OCC:
        reasons.append(f"downstream_occ={max_out_occ:.2f}>={MP_FALLBACK_DOWNSTREAM_OCC:.2f}")

    max_wait_sec = 0.0
    if len(obs_vec) >= 4 * OBS_PER_APPROACH:
        max_wait_sec = max(
            float(obs_vec[i * OBS_PER_APPROACH + 16]) * NORM_WAIT_SEC
            for i in range(len(APPROACH_ORDER))
        )
    if max_wait_sec >= MP_FALLBACK_MAX_WAIT_SEC:
        reasons.append(f"max_queue_wait={max_wait_sec:.1f}s>={MP_FALLBACK_MAX_WAIT_SEC:.0f}s")

    stress_pct = float((stress_map or {}).get(jid, {}).get("stress_pct", 0.0))
    if stress_pct >= MP_FALLBACK_STRESS_PCT:
        reasons.append(f"junction_stress={stress_pct:.1f}%>={MP_FALLBACK_STRESS_PCT:.0f}%")

    return reasons

_V1_BASE_NAME: dict[str, str] = {
    "ippo_live": "ippo",
    "ippo_coop_live": "ippo_coop",
    "mappo_preempt": "mappo",
}


def extract_clearance_telemetry(
    env: TrafficEnv | None,
    weights: np.ndarray | None,
) -> dict[str, dict[str, dict[str, float]]]:
    """Compute per-junction, per-approach stop-line clearance forecasts in seconds."""
    if (
        env is None
        or weights is None
        or not getattr(env, "_started", False)
        or getattr(env, "_traci", None) is None
    ):
        return {}

    groups = scan(env)
    out: dict[str, dict[str, dict[str, float]]] = {}
    for jid in JUNCTIONS:
        per_app: dict[str, dict[str, float]] = {}
        for app in APPROACH_ORDER:
            rows = groups[jid, app]
            base = features(rows)
            tl_ids = cohort(rows, False)
            r_ids = cohort(rows, True)
            tl_sec = float(np.dot(weights, predictors(base, tl_ids, False))) if tl_ids else 0.0
            r_sec = float(np.dot(weights, predictors(base, r_ids, True))) if r_ids else 0.0
            per_app[app] = {
                "through_left_s": round(max(0.0, min(20.0, tl_sec)), 2),
                "right_s": round(max(0.0, min(20.0, r_sec)), 2),
            }
        out[jid] = per_app
    return out


class LiveExtendedController(BaseController):
    """Adapts sublane (195), corridor (211), and graph (319) policies onto TrafficEnv."""

    uses_sumo_actuated = False

    def __init__(
        self,
        spec: ControllerSpec,
        env: TrafficEnv | None,
        live_mode: bool = True,
    ) -> None:
        if env is None:
            raise ValueError(f"Controller '{spec.id}' requires a TrafficEnv instance.")
        for req_path in spec.required_paths:
            if not req_path.exists():
                raise FileNotFoundError(
                    f"Controller '{spec.id}' requires missing asset: {req_path}"
                )

        self.spec = spec
        self.name = spec.id
        self.env = env
        self.live_mode = bool(live_mode)
        from marl.infer import MARLController

        self.policy = MARLController(spec.required_paths[0], name=spec.id)
        self.weights = np.asarray(
            json.loads(MODEL.read_text(encoding="utf-8"))["weights"],
            dtype=np.float64,
        )
        self._preempt: LivePreemptionWrapper | None = None
        self.planner: Corridor | None = None
        self._corridor_details: dict[str, Any] = {}
        self._clearance_details: dict[str, dict[str, dict[str, float]]] = {}
        self._mp_fallback = MaxPressureController()

        if spec.corridor:
            if getattr(env, "corridor", None) is None and env.mode not in ("p3", "graph", "randomized"):
                self.planner = Corridor(env)
                self.planner.details = {}
        else:
            self._preempt = LivePreemptionWrapper(self.policy, env=env, name=spec.id)

    @property
    def live_preempt(self) -> LivePreemptionWrapper | None:
        if self.spec.corridor:
            env_corridor = getattr(self.env, "corridor", None)
            if env_corridor is not None:
                return env_corridor.live
            if self.planner is not None:
                return self.planner.live
            return None
        return self._preempt

    @property
    def corridor_details(self) -> dict[str, Any]:
        if not self.spec.corridor:
            return {}
        if self._corridor_details:
            return self._corridor_details
        if self.planner is not None:
            return self.planner.details
        env_corridor = getattr(self.env, "corridor", None)
        if env_corridor is not None:
            return env_corridor.details
        return {}

    @property
    def clearance_details(self) -> dict[str, dict[str, dict[str, float]]]:
        return self._clearance_details

    def reset_preemption_state(self) -> None:
        if self._preempt is not None:
            self._preempt.reset_preemption_state()
        if self.planner is not None:
            self.planner.live.reset_preemption_state()
            self.planner.details = {}
            self.planner.history = []
        env_corridor = getattr(self.env, "corridor", None)
        if env_corridor is not None:
            env_corridor.live.reset_preemption_state()
        for jid in JUNCTIONS:
            self.env.set_preemption(jid, False)

    def reset(self) -> None:
        self._clearance_details = {}
        self._corridor_details = {}
        self.policy.reset()
        if self._preempt is not None:
            self._preempt.reset()
        if self.spec.corridor:
            if getattr(self.env, "corridor", None) is None:
                self.planner = Corridor(self.env)
                self.planner.details = {}
            else:
                self.planner = None

    def _apply_live_safety_actions(
        self,
        env: TrafficEnv,
        obs_for_mp: dict[str, Any],
        packet: dict[str, Any],
        actions: dict[str, int],
        corridor_details: dict[str, Any],
    ) -> dict[str, int]:
        """Protect emergency preemption and apply deterministic Max-Pressure safety fallback when triggered."""
        if not self.live_mode or not self.spec.corridor:
            return actions

        masks = packet.get("action_mask", {})
        cur_phases = packet.get("current_phase", {})
        preempt_wrapper = self.live_preempt
        active_overrides = getattr(preempt_wrapper, "_active_overrides", {}) if preempt_wrapper is not None else {}
        stress_map = compute_junction_stress(env) if getattr(env, "_last_vehicles", None) is not None else {}
        live_masks = {
            jid: list(env._compute_action_mask(jid)) if hasattr(env, "_compute_action_mask") else list(masks.get(jid, []))
            for jid in JUNCTIONS
        }
        mp_packet = dict(packet, action_mask=live_masks)
        mp_actions = self._mp_fallback.act(obs_for_mp, mp_packet)

        out = dict(actions)
        for jid in JUNCTIONS:
            mask = live_masks[jid]
            cur = int(cur_phases.get(jid, 0))
            if jid in active_overrides:
                desired = int(active_overrides[jid]["phase_id"])
                if not mask or (0 <= desired < len(mask) and mask[desired]):
                    out[jid] = desired
                if jid in corridor_details:
                    corridor_details[jid]["action"] = out[jid]
                    corridor_details[jid]["forced"] = "emergency_priority"
            else:
                reasons = evaluate_safety_fallback_triggers(
                    env, jid, obs_for_mp[jid], packet, stress_map=stress_map
                )
                if reasons:
                    mp_act = int(mp_actions[jid])
                    if not mask or (0 <= mp_act < len(mask) and mask[mp_act]):
                        out[jid] = mp_act
                        if jid in corridor_details:
                            corridor_details[jid]["action"] = mp_act
                            corridor_details[jid]["forced"] = "maxpressure_fallback"
                            corridor_details[jid]["fallback_reasons"] = reasons

            if mask and not mask[int(out[jid])]:
                out[jid] = cur if (0 <= cur < len(mask) and mask[cur]) else mask.index(True)
                if jid in corridor_details:
                    corridor_details[jid]["action"] = out[jid]
        return out

    def act(self, obs: dict[str, Any], info: dict[str, Any]) -> dict[str, int]:
        env = self.env
        sample_obs = obs[JUNCTIONS[0]]
        self._clearance_details = extract_clearance_telemetry(env, self.weights)

        if len(sample_obs) == self.policy.obs_dim:
            if not self.spec.corridor:
                assert self._preempt is not None
                return self._preempt.act(obs, info)
            actions = self.policy.act(obs, info)
            env_corridor = getattr(env, "corridor", None)
            src_details = (
                env_corridor.details
                if env_corridor is not None
                else (self.planner.details if self.planner is not None else {})
            )
            self._corridor_details = {j: dict(d) for j, d in src_details.items()}
            for jid, act_idx in actions.items():
                if jid in self._corridor_details:
                    self._corridor_details[jid]["action"] = act_idx
                if env_corridor is not None and jid in env_corridor.details:
                    env_corridor.details[jid]["action"] = act_idx
            actions = self._apply_live_safety_actions(
                env, obs, info, actions, self._corridor_details
            )
            if env_corridor is not None:
                for jid, act_idx in actions.items():
                    if jid in env_corridor.details:
                        env_corridor.details[jid]["action"] = act_idx
            return actions

        if len(sample_obs) != OBS_DIM:
            raise ValueError(
                f"Controller '{self.spec.id}' expects obs_dim={self.policy.obs_dim} "
                f"(or base {OBS_DIM}), got {len(sample_obs)}."
            )

        previous = (env.mode, env.clearance, env._last_state)
        try:
            env.clearance = self.weights
            full, env._last_state = augment(env, dict(obs), env.global_state())
            if not self.spec.corridor:
                assert self._preempt is not None
                return self._preempt.act(full, info)

            env.mode = self.spec.sublane_mode
            if self.planner is None:
                self.planner = Corridor(env)
            packet = dict(info, action_mask={j: list(env._compute_action_mask(j)) for j in JUNCTIONS})
            self.planner.plan(env, full, packet)
            live_masks = {j: list(env._compute_action_mask(j)) for j in JUNCTIONS}
            for j in JUNCTIONS:
                combined = [bool(a and b) for a, b in zip(packet["action_mask"][j], live_masks[j])]
                packet["action_mask"][j] = combined if any(combined) else live_masks[j]
            actions = self.policy.act(full, packet)
            for jid, act_idx in actions.items():
                if jid in self.planner.details:
                    self.planner.details[jid]["action"] = act_idx
            self._corridor_details = {j: dict(d) for j, d in self.planner.details.items()}
            actions = self._apply_live_safety_actions(
                env, full, packet, actions, self._corridor_details
            )
            for jid, act_idx in actions.items():
                if jid in self.planner.details:
                    self.planner.details[jid]["action"] = act_idx
                if jid in self._corridor_details and "forced" in self._corridor_details[jid]:
                    self.planner.details[jid]["forced"] = self._corridor_details[jid]["forced"]
            return actions
        finally:
            env.mode, env.clearance, env._last_state = previous


def create_controller(
    name: str,
    env: TrafficEnv | None = None,
    live_mode: bool = True,
) -> BaseController:
    """Instantiate any catalog controller (baseline or IPPO Corridor)."""
    canonical = resolve_controller_id(name)
    if canonical is None:
        raise ValueError(f"Unknown controller '{name}'.")
    spec = get_controller_spec(canonical)
    assert spec is not None

    for req_path in spec.required_paths:
        if not req_path.exists():
            raise FileNotFoundError(
                f"Controller '{canonical}' requires missing asset: {req_path}"
            )

    if canonical == "fixed":
        return FixedTimeController()
    if canonical == "actuated":
        return ActuatedController()
    if canonical == "maxpressure":
        return MaxPressureController()

    if spec.clearance:
        return LiveExtendedController(spec=spec, env=env, live_mode=live_mode)

    base_name = _V1_BASE_NAME.get(canonical, canonical)
    from marl.infer import MARLController

    policy = MARLController(checkpoint_path=spec.required_paths[0], name=base_name)
    inner: Any = (
        AntiStarvationGuard(policy, env=env, name=base_name)
        if live_mode
        else policy
    )
    if spec.preemption:
        return LivePreemptionWrapper(inner, env=env, name=canonical)
    return inner
