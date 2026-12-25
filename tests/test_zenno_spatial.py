"""ZENNO 6.0 scientific verification and API tests for Spatial Engineering & Smart Grid."""

import json
import os
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from bess.powerflow import (
    COMPONENT_REGISTRY,
    default_spatial_world,
    evaluate_hosting_capacity,
    run_resilience_lab,
    run_vpp_microgrid_lab,
    simulate_ev_fleet_intelligence,
    solve_ac_powerflow,
    solve_dc_opf,
    validate_spatial_network,
    verify_system_physics,
)
from bess.dispatch import Tariff
from bess.synthetic import synthetic_day
from zenno.api import create_app


class SpatialGridScientificUnitTests(unittest.TestCase):
    def test_ac_newton_powerflow_converges_and_dc_differs_from_ac_honestly(self):
        w = default_spatial_world()
        ac = solve_ac_powerflow(w, method="ac_newton")
        self.assertTrue(ac["converged"])
        self.assertLess(ac["summary"]["max_mismatch_pu"], 1e-8)
        self.assertGreater(ac["summary"]["total_loss_kw"], 0.0)
        self.assertEqual(ac["summary"]["voltage_violations"], 0)

        # DC linear approx ignores losses and fixes |V|=1.0 pu; AC must show real drop < 1.0 pu
        dc = solve_ac_powerflow(w, method="dc_approx")
        self.assertTrue(dc["converged"])
        self.assertEqual(dc["summary"]["total_loss_kw"], 0.0)
        self.assertEqual(dc["summary"]["min_v_pu"], 1.0)
        self.assertLess(ac["summary"]["min_v_pu"], 1.0)

        opf = solve_dc_opf(w)
        self.assertTrue(opf["converged"])
        self.assertIn("dispatch_by_node", opf)

    def test_topology_validation_rejects_decor_connection_and_detects_disconnect(self):
        w = default_spatial_world()
        # Removing branch e8 must isolate ev-1 logically even though 3D position didn't move
        for e in w["edges"]:
            if e["id"] == "e8":
                e["in_service"] = False
        topo = validate_spatial_network(w["nodes"], w["edges"])
        self.assertIn("ev-1", topo["disconnected_nodes"])

        # Connecting decorative road-1 electrically must fail validation
        w["edges"].append({"id": "bad", "from": "bus-lv", "to": "road-1", "r_pu": 0.01, "x_pu": 0.01, "rating_kva": 100})
        topo_bad = validate_spatial_network(w["nodes"], w["edges"])
        self.assertFalse(topo_bad["valid"])
        self.assertFalse(COMPONENT_REGISTRY["road"]["simulation_enabled"])

    def test_ev_vpp_hosting_resilience_and_physics_verification(self):
        w = default_spatial_world()
        ev = simulate_ev_fleet_intelligence(num_chargers=8, charger_kw=22.0, v2g_enabled=True)
        self.assertLessEqual(ev["summary"]["peak_smart_kw"], ev["summary"]["peak_uncoordinated_kw"])

        hc = evaluate_hosting_capacity(w, resource_type="solar_pv", step_kw=50.0, max_added_kw=300.0)
        self.assertGreaterEqual(hc["max_hosted_kw"], 0.0)

        res = run_resilience_lab(w)
        self.assertGreaterEqual(len(res["scenarios"]), 4)

        prof, _ = synthetic_day(60)
        tf = Tariff((7.0,) * len(prof.timestamps), 2.0, 35.0, 18000.0, "INR")
        vpp = run_vpp_microgrid_lab(w, prof, tf, islanded=False)
        self.assertTrue(vpp["coordinated_vpp_s3"]["feasible"])

        # Unevaluated sub-modules must NOT be marked Passed
        phys_partial = verify_system_physics(powerflow_res=solve_ac_powerflow(w))
        self.assertEqual(phys_partial["overall_status"], "Warning")


class SpatialApiPersistenceAndFutureLabTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self._old_db = os.environ.get("ZENNO_DB_PATH")
        os.environ["ZENNO_DB_PATH"] = os.path.join(self._tmp.name, "zenno6.sqlite3")
        self.client = TestClient(create_app())

    def tearDown(self):
        if self._old_db is None:
            os.environ.pop("ZENNO_DB_PATH", None)
        else:
            os.environ["ZENNO_DB_PATH"] = self._old_db
        self._tmp.cleanup()

    def test_worlds_persistence_cloning_edition_gating_future_lab_and_reports(self):
        reg = self.client.post("/api/auth/local/profiles", json={"display_name": "Spatial Architect"})
        self.assertEqual(reg.status_code, 200)
        p_res = self.client.post("/api/projects", json={"name": "Spatial Campus", "edition": "BASIC"})
        pid = p_res.json()["project"]["id"]
        self.client.patch(
            f"/api/projects/{pid}",
            json={
                "battery_config": {
                    "enabled": True, "nominal_energy_kwh": 100.0, "max_charge_kw": 25.0, "max_discharge_kw": 25.0,
                    "charge_efficiency": 0.90, "discharge_efficiency": 0.80, "soh": 0.80, "min_soc": 0.10, "max_soc": 0.90, "initial_soc": 0.50,
                },
                "grid_config": {"max_import_kw": 75.0, "max_export_kw": 25.0},
            },
        )

        # BASIC excludes 3D spatial world/powerflow clutter (blocked with 403)
        self.assertEqual(self.client.post(f"/api/projects/{pid}/worlds", json={"name": "Campus v1"}).status_code, 403)
        self.assertEqual(self.client.post(f"/api/projects/{pid}/spatial/powerflow", json={"world_id": "none"}).status_code, 403)

        # ULTRA PRO unlocks world creation, cloning & AC/DC powerflow, while blocking ULTRA PRO MAX VPP/hosting/future-lab (403)
        self.client.patch(f"/api/projects/{pid}", json={"edition": "ULTRA PRO"})
        cw = self.client.post(f"/api/projects/{pid}/worlds", json={"name": "Campus v1"})
        self.assertEqual(cw.status_code, 200)
        wid = cw.json()["world"]["id"]
        clw = self.client.post(f"/api/projects/{pid}/worlds/{wid}/clone")
        self.assertEqual(clw.status_code, 200)
        self.assertEqual(clw.json()["world"]["is_cloned_from"], wid)

        pf = self.client.post(f"/api/projects/{pid}/spatial/powerflow", json={"world_id": wid, "method": "ac_newton"})
        self.assertEqual(pf.status_code, 200)
        self.assertTrue(pf.json()["analysis"]["feasible"])
        self.assertEqual(self.client.post(f"/api/projects/{pid}/future-lab/run", json={"world_id": wid}).status_code, 403)

        # ULTRA PRO MAX unlocks VPP, EV, Hosting Capacity, Resilience, and Unified Future Lab
        self.client.patch(f"/api/projects/{pid}", json={"edition": "ULTRA PRO MAX"})
        self.assertEqual(self.client.post(f"/api/projects/{pid}/spatial/vpp", json={"world_id": wid}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/projects/{pid}/spatial/ev-fleet", json={"num_chargers": 6}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/projects/{pid}/spatial/hosting-capacity", json={"world_id": wid}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/projects/{pid}/spatial/resilience", json={"world_id": wid}).status_code, 200)
        # Section 36: silent synthetic fallback is rejected unless dataset_id or explicit allow_synthetic_benchmark=True
        fl_no_data = self.client.post(f"/api/projects/{pid}/future-lab/run", json={"world_id": wid})
        self.assertEqual(fl_no_data.status_code, 400)
        fl = self.client.post(f"/api/projects/{pid}/future-lab/run", json={"world_id": wid, "allow_synthetic_benchmark": True})
        self.assertEqual(fl.status_code, 200)
        self.assertEqual(fl.json()["analysis"]["result"]["physics_verification"]["overall_status"], "Passed")

        # Verify Spatial & Future Lab included in XLSX + PPTX + spatial_world template
        tpl = self.client.get("/api/templates/spatial_world?format=json")
        self.assertEqual(tpl.status_code, 200)
        self.assertIn("nodes", tpl.json())

        rep = self.client.post(f"/api/projects/{pid}/reports", json={"title": "Spatial Grid Deck", "mode": "presentation", "style": "Technical Engineering"})
        self.assertEqual(rep.status_code, 200)
        rid = rep.json()["report"]["id"]
        titles = [s["title"] for s in rep.json()["slides"]]
        self.assertIn("Spatial Grid, Power Flow & Physics Verification", titles)
        self.assertEqual(self.client.get(f"/api/projects/{pid}/reports/{rid}/download?format=xlsx").status_code, 200)
        self.assertEqual(self.client.get(f"/api/projects/{pid}/reports/{rid}/download?format=pptx").status_code, 200)
