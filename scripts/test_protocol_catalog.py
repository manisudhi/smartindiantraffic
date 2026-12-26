"""Tests for the unified controller catalog and live multi-model factory."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from env.config import APPROACH_ORDER, JUNCTIONS, STATE_DIM
from env.traffic_env import TrafficEnv
from backend.controllers import create_controller, extract_clearance_telemetry
from backend.preemption import LivePreemptionWrapper
from backend.protocol import (
    CONTROLLER_SPECS,
    available_controllers,
    controller_assets_ready,
    controller_catalog,
    is_preemption_controller,
    parse_client_command,
    resolve_controller_id,
)


class ProtocolCatalogTests(unittest.TestCase):
    def test_no_phase_word_in_catalog_labels(self) -> None:
        cat = controller_catalog()
        self.assertEqual(len(cat), 4)
        self.assertEqual(len(CONTROLLER_SPECS), 4)
        self.assertEqual([c["id"] for c in cat], ["fixed", "actuated", "maxpressure", "corridor"])
        for item in cat:
            self.assertNotIn("phase", item["label"].lower())
            self.assertNotIn("phase", item["category"].lower())
            for key in (
                "id",
                "label",
                "category",
                "group",
                "available",
                "supports_preemption",
                "supports_corridor",
                "supports_clearance",
            ):
                self.assertIn(key, item)

    def test_aliases_resolve_cleanly(self) -> None:
        self.assertEqual(resolve_controller_id("p3_ippo"), "corridor")
        self.assertEqual(resolve_controller_id("max_pressure"), "maxpressure")
        self.assertEqual(resolve_controller_id("fixed_time"), "fixed")
        self.assertEqual(resolve_controller_id("  P3_IPPO "), "corridor")
        self.assertIsNone(resolve_controller_id("mappo_preempt_live"))
        self.assertIsNone(resolve_controller_id("does_not_exist"))

        self.assertTrue(is_preemption_controller("corridor"))
        self.assertTrue(is_preemption_controller("p3_ippo"))
        self.assertFalse(is_preemption_controller("fixed"))
        self.assertFalse(is_preemption_controller("actuated"))
        self.assertFalse(is_preemption_controller("maxpressure"))

    def test_asset_checks_are_independent_and_validated_in_commands(self) -> None:
        orig_exists = Path.exists

        def fake_exists(path_obj: Path) -> bool:
            norm = path_obj.as_posix()
            if norm.endswith("checkpoints/phase3/ippo_best.pt"):
                return False
            return orig_exists(path_obj)

        with patch.object(Path, "exists", fake_exists):
            self.assertFalse(controller_assets_ready("corridor"))
            self.assertTrue(controller_assets_ready("fixed"))
            avail = available_controllers()
            self.assertEqual(avail, ["fixed", "actuated", "maxpressure"])

            cmd, err = parse_client_command(json.dumps({"cmd": "set_controller", "value": "corridor"}))
            self.assertIsNone(cmd)
            self.assertIsNotNone(err)

            cmd_rm, err_rm = parse_client_command(json.dumps({"cmd": "set_controller", "value": "mappo"}))
            self.assertIsNone(cmd_rm)
            self.assertIsNotNone(err_rm)

            cmd_ok, err_ok = parse_client_command(json.dumps({"cmd": "set_controller", "value": "max_pressure"}))
            self.assertIsNone(err_ok)
            self.assertEqual(cmd_ok, {"cmd": "set_controller", "value": "maxpressure"})

    def test_live_switching_across_all_obs_dims(self) -> None:
        env = TrafficEnv(scenario="amb_multi_junction", seed=0, split="multi_amb", horizon=60)
        try:
            obs, info = env.reset()
            self.assertEqual(extract_clearance_telemetry(env, None), {})
            for cid in ("fixed", "actuated", "maxpressure", "corridor", "fixed"):
                prev_actuated = env._actuated_mode
                ctrl = create_controller(cid, env=env)
                use_actuated = bool(getattr(ctrl, "uses_sumo_actuated", False))
                env.set_sumo_actuated(use_actuated)
                if prev_actuated and not env._actuated_mode:
                    info["current_phase"] = dict(env._current_phase)
                    info["time_in_phase"] = dict(env._time_in_phase)
                    info["action_mask"] = {j: env._compute_action_mask(j) for j in JUNCTIONS}
                ctrl.reset()
                acts = ctrl.act(obs, info)
                self.assertEqual(env.global_state().shape, (STATE_DIM,))
                if cid == "corridor":
                    self.assertIsInstance(ctrl.live_preempt, LivePreemptionWrapper)
                    self.assertEqual(set(ctrl.clearance_details.keys()), set(JUNCTIONS))
                    for jid in JUNCTIONS:
                        self.assertEqual(set(ctrl.clearance_details[jid].keys()), set(APPROACH_ORDER))
                        for app in APPROACH_ORDER:
                            entry = ctrl.clearance_details[jid][app]
                            self.assertIn("through_left_s", entry)
                            self.assertIn("right_s", entry)
                            self.assertGreaterEqual(entry["through_left_s"], 0.0)
                            self.assertLessEqual(entry["through_left_s"], 20.0)
                    self.assertEqual(set(ctrl.corridor_details.keys()), set(JUNCTIONS))
                obs, _, _, info = env.step(acts)
                self.assertEqual(info["invalid_actions"], 0)
                if hasattr(ctrl, "reset_preemption_state"):
                    ctrl.reset_preemption_state()
                for jid in JUNCTIONS:
                    env.set_preemption(jid, False)
                self.assertFalse(any(env._preemption.values()))
        finally:
            env.close()

    def test_all_catalog_controllers_instantiate_and_step(self) -> None:
        env = TrafficEnv(scenario="amb_multi_junction", seed=0, split="multi_amb", horizon=120)
        try:
            obs, info = env.reset()
            for spec in CONTROLLER_SPECS:
                prev_actuated = env._actuated_mode
                ctrl = create_controller(spec.id, env=env)
                env.set_sumo_actuated(bool(getattr(ctrl, "uses_sumo_actuated", False)))
                if prev_actuated and not env._actuated_mode:
                    info["current_phase"] = dict(env._current_phase)
                    info["time_in_phase"] = dict(env._time_in_phase)
                    info["action_mask"] = {j: env._compute_action_mask(j) for j in JUNCTIONS}
                ctrl.reset()
                for _ in range(2):
                    acts = ctrl.act(obs, info)
                    obs, _, _, info = env.step(acts)
                    self.assertEqual(info["invalid_actions"], 0)
                if hasattr(ctrl, "reset_preemption_state"):
                    ctrl.reset_preemption_state()
        finally:
            env.close()


if __name__ == "__main__":
    unittest.main()
