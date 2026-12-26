import unittest

from env.traffic_env import TrafficEnv


class DynamicSpawnAndCollisionTests(unittest.TestCase):
    def test_deterministic_spawn_batch_identical_across_two_envs(self):
        env_a = TrafficEnv(scenario="amb_multi_junction", seed=0, split="multi_amb", horizon=120)
        env_b = TrafficEnv(scenario="amb_multi_junction", seed=0, split="multi_amb", horizon=120)
        try:
            env_a.reset()
            env_b.reset()
            route_keys = sorted(env_a._route_table.keys())
            batch = [
                {
                    "id": f"dyn_test_{i}",
                    "type": ("two_wheeler", "auto_rickshaw", "car", "bus", "ambulance")[i % 5],
                    "route": list(env_a._route_table[route_keys[i % len(route_keys)]]),
                    "depart_lane": "best",
                    "depart_speed": "desired",
                }
                for i in range(10)
            ]
            env_a.apply_spawn_batch(batch)
            env_b.apply_spawn_batch(batch)
            env_a.step({j: 0 for j in ("J1", "J2", "J3", "J4", "J5", "J6")})
            env_b.step({j: 0 for j in ("J1", "J2", "J3", "J4", "J5", "J6")})
            ids_a = {v["id"]: v["type"] for v in env_a.snapshot()["vehicles"] if v["id"].startswith("dyn_test_")}
            ids_b = {v["id"]: v["type"] for v in env_b.snapshot()["vehicles"] if v["id"].startswith("dyn_test_")}
            self.assertEqual(ids_a, ids_b)
            self.assertGreaterEqual(len(ids_a), 5)
        finally:
            env_a.close()
            env_b.close()

    def test_weather_profile_scales_and_restores_vtype_dynamics(self):
        env = TrafficEnv(scenario="mixed", seed=0, horizon=60)
        try:
            env.reset()
            base_car_spd = env._traci.vehicletype.getMaxSpeed("car")
            base_car_acc = env._traci.vehicletype.getAccel("car")
            env.set_weather_profile(speed_factor=0.65, accel_factor=0.70)
            self.assertAlmostEqual(env._traci.vehicletype.getMaxSpeed("car"), base_car_spd * 0.65, places=3)
            self.assertAlmostEqual(env._traci.vehicletype.getAccel("car"), base_car_acc * 0.70, places=3)
            env.set_weather_profile(speed_factor=1.0, accel_factor=1.0)
            self.assertAlmostEqual(env._traci.vehicletype.getMaxSpeed("car"), base_car_spd, places=3)
            self.assertAlmostEqual(env._traci.vehicletype.getAccel("car"), base_car_acc, places=3)
        finally:
            env.close()

    def test_peak_burst_has_zero_collisions_and_zero_teleports(self):
        env = TrafficEnv(scenario="peak", seed=200, split="peak", horizon=300)
        try:
            env.reset()
            keys = sorted(env._route_table.keys())
            for step in range(20):
                batch = [
                    {
                        "id": f"sb_{step}_{i}",
                        "type": ("two_wheeler", "auto_rickshaw", "car", "bus")[i % 4],
                        "route": list(env._route_table[keys[(step * 10 + i) % len(keys)]]),
                        "depart_lane": "best",
                        "depart_speed": "desired",
                    }
                    for i in range(10)
                ]
                env.apply_spawn_batch(batch, retain_rejected=False)
                env.step({j: step % 4 for j in ("J1", "J2", "J3", "J4", "J5", "J6")})
            self.assertEqual(env.collision_total, 0)
            self.assertEqual(env.get_metrics()["teleports"], 0)
        finally:
            env.close()

    def test_scenario_director_all_profiles_and_stress_scoring(self):
        from types import SimpleNamespace
        from backend.scenario_director import (
            ALL_LIVE_SCENARIOS,
            MAIN_DEMO_SCENARIOS,
            SCENARIO_PROFILES,
            STRESS_ONLY_SCENARIOS,
            ScenarioDirector,
            compute_junction_stress,
        )
        from backend.eval_loader import load_evaluation_payload

        self.assertEqual(
            set(MAIN_DEMO_SCENARIOS),
            {"cars_light", "mixed", "peak", "rush_asymmetric", "ambulance_frequent", "amb_multi_junction"},
        )
        self.assertEqual(set(STRESS_ONLY_SCENARIOS), {"amb_bus_blocked"})
        self.assertEqual(set(ALL_LIVE_SCENARIOS), set(MAIN_DEMO_SCENARIOS) | set(STRESS_ONLY_SCENARIOS))

        director = ScenarioDirector("peak", seed=7)
        route_table = {
            "W1_E1": ["W_1", "J1_J2", "E_1"],
            "N1_S1": ["N_1", "J1_J4", "S_1"],
            "E2_W2": ["E_2", "J6_J5", "W_2"],
            "S3_N3": ["S_3", "J6_J3", "N_3"],
        }
        expected_specs = {
            "cars_light": (100, 2, 10.0, 720, False),
            "mixed": (180, 4, 10.0, 1440, False),
            "peak": (300, 4, 10.0, 1440, False),
            "rush_asymmetric": (350, 6, 15.0, 1440, False),
            "ambulance_frequent": (300, 3, 15.0, 720, False),
            "amb_multi_junction": (350, 4, 15.0, 960, False),
            "amb_bus_blocked": (400, 4, 15.0, 960, True),
        }
        for sc in ALL_LIVE_SCENARIOS:
            cap, burst, interval, rate, stress_flag = expected_specs[sc]
            prof = SCENARIO_PROFILES[sc]
            self.assertEqual(prof.active_cap, cap)
            self.assertEqual(prof.burst_count, burst)
            self.assertEqual(prof.interval_sec, interval)
            self.assertEqual(prof.effective_inflow_per_hr, rate)
            self.assertEqual(prof.stress_only, stress_flag)

            banner = director.switch(sc, sim_time=50.0)
            self.assertEqual(banner["scenario"], sc)
            # At active < cap on first interval tick, spawns exact burst count
            spawns, weather, info = director.plan_step(
                sim_time=55.0,
                active_vehicles=50,
                route_table=route_table,
            )
            self.assertEqual(len(spawns), burst)
            self.assertEqual(info["active_cap"], cap)
            self.assertEqual(info["effective_inflow_per_hr"], rate)
            # Within interval even if active drops, zero catch-up/backfill burst is produced
            backfill, _, _ = director.plan_step(
                sim_time=56.0,
                active_vehicles=0,
                route_table=route_table,
            )
            self.assertEqual(backfill, [])
            # At or above active_cap, even after full interval elapses, zero spawns
            at_cap_spawns, _, _ = director.plan_step(
                sim_time=55.0 + interval + 1.0,
                active_vehicles=cap,
                route_table=route_table,
            )
            self.assertEqual(at_cap_spawns, [])

        fake_env = SimpleNamespace(
            _junction_approaches={
                "J1": {"W": {"main_edge": "W_1", "pocket_edge": "W_1", "main_len": 200.0, "main_lanes": 3, "pocket_len": 0.0, "pocket_lanes": 0}},
                "J2": {}, "J3": {}, "J4": {}, "J5": {}, "J6": {},
            },
            _junction_out_edges={"J1": {"E": "J1_J2"}, "J2": {}, "J3": {}, "J4": {}, "J5": {}, "J6": {}},
            _last_outgoing_occ={"J1_J2": 0.90},
            _last_vehicles=[SimpleNamespace(edge_id="W_1", speed=0.0, pcu=3.0) for _ in range(12)],
        )
        stress = compute_junction_stress(fake_env)
        self.assertIn("J1", stress)
        self.assertTrue(stress["J1"]["spillback"])
        self.assertGreaterEqual(stress["J1"]["stress_pct"], 62.0)

        eval_payload = load_evaluation_payload()
        self.assertEqual(eval_payload["default_suite_id"], "held_out_baseline")
        held = eval_payload["suites"][0]
        self.assertEqual(len(held["rows"]), 7)
        self.assertAlmostEqual(held["rows"][0]["pax_wait"], 93.44, places=2)
        self.assertAlmostEqual(held["rows"][6]["amb_delay"], 10.93, places=2)
