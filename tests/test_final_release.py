import csv
from importlib.util import find_spec
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from bess.capabilities import MODES, V5, pages
from bess.dispatch import dispatch
from bess.dispatch_report import experiment_record
from bess.experiment import default_inputs
from bess.reliability import evaluate_adaptive, export_adaptive, load_adaptive
from bess.robust_experiment import evaluate_robust, export_robust, load_robust
from bess.risk_experiment import export_json, load_config
from bess.runtime import load_user_json, settings
from bess.studio import studio_case
from bess.tariffs import HT_SCOPE
from bess.technical import decision_csv, decision_html, decision_metrics, site_csv_report, site_html, site_record, technical_json
from examples.india_benchmark import INDIA_ADAPTIVE, india_config
from test_workstation import SITE


class FinalEvidence(unittest.TestCase):
    def test_site_report_matches_independent_ac_settlement_and_reproduces(self):
        config = studio_case(default_inputs("Normal", 15), SITE)
        result = config.replay()
        record = site_record(config, result)
        self.assertEqual(json.loads(technical_json(record))["experiment_id"], config.identifier)
        self.assertEqual(technical_json(record), technical_json(site_record(config, config.replay())))
        # 2 kWh at ₹7, minus 2 kWh export at ₹2, plus 8 kW demand at ₹35.
        baseline = record["cases"]["No battery"]["settlement"]
        self.assertAlmostEqual(baseline["total"], 290)
        # The third interval also exports 1.5 kWh; the first exports 0.5 kWh.
        self.assertAlmostEqual(baseline["export_credit"], 4.0)
        downloaded = list(csv.DictReader(StringIO(site_csv_report(record, result))))
        self.assertTrue(any(row["quantity"] == "off_peak" and row["unit"] == "INR/kWh" for row in downloaded))
        html = site_html(record, result)
        self.assertIn("₹290.00", html)
        self.assertIn("<polyline", html)
        self.assertIn("@page", html)
        self.assertIn("unverified", html)
        self.assertNotIn("<script", html)

    def test_site_financial_difference_requires_feasibility_and_matched_storage(self):
        config = studio_case(default_inputs("Normal",15), SITE.replace("2.88", "2"))
        unmatched = site_record(config, config.replay())
        self.assertFalse(unmatched["matched_storage"])
        self.assertIsNone(unmatched["scheduled_minus_baseline_inr"])
        config = studio_case(default_inputs("Infeasible discharge"))
        result = config.replay()
        record = site_record(config, result)
        self.assertIsNone(record["cases"]["Prescribed battery"]["settlement"])
        self.assertIsNone(record["scheduled_minus_baseline_inr"])
        self.assertIn("Diagnostic simulation", site_html(record, result))

    def test_all_financial_workspaces_export_inr_scope_counts_and_data(self):
        config = india_config(4, regulated=True)
        case, forecast = config.prepare()
        dispatch_result = dispatch(case, forecast.tariff, config.initial_soc)
        fixed = experiment_record(case, forecast.tariff, config.initial_soc, dispatch_result, billing_scope=HT_SCOPE)
        risk = json.loads(export_json(config.run()))
        adaptive = json.loads(export_adaptive(evaluate_adaptive(config, INDIA_ADAPTIVE)[0]))
        robust = json.loads(export_robust(evaluate_robust(config, adaptive=INDIA_ADAPTIVE)[0]))
        for report, attempts in ((fixed, 1), (risk, 4), (adaptive, 4), (robust, 4)):
            with self.subTest(schema=report.get("schema")):
                self.assertEqual(report["currency"], "INR")
                self.assertTrue(all(row["attempted"] == attempts for row in decision_metrics(report)))
                html = decision_html("Independent report check", report)
                self.assertIn("MERC Case 75", html)
                self.assertIn("₹", html)
                self.assertIn("Available capacity", html)
                self.assertIn("Reproduce this study", html)
                self.assertIn("INR", decision_csv(report))
        self.assertIn("Common priced draws", decision_html("Robust", robust))
        self.assertEqual(load_robust(technical_json(robust))[0], config)

    def test_json_loader_rejects_nested_upload_and_hosted_release_claim_needs_commit(self):
        for loader in (load_config, load_adaptive, load_robust):
            with self.assertRaises(ValueError):
                loader(b"[" * 1200 + b"]" * 1200)
        with patch("bess.runtime.json.loads", side_effect=RecursionError):
            with self.assertRaisesRegex(ValueError, "nested"):
                load_user_json(b"{}")
        with self.assertRaisesRegex(ValueError, "verified Git commit"):
            settings({"BESS_MODE":"hosted", "BESS_RELEASE_TAG":"v5.0.0"})


@unittest.skipUnless(find_spec("streamlit") and find_spec("plotly"), "UI dependencies unavailable")
class FinalWorkstation(unittest.TestCase):
    def test_all_workspaces_modes_and_hosted_defaults_render(self):
        from streamlit.testing.v1 import AppTest

        app_file = Path(__file__).resolve().parents[1] / "app.py"
        with patch.dict("os.environ", {"BESS_MODE":"hosted","BESS_ONLINE_DATA":"0"}):
            app = AppTest.from_file(str(app_file), default_timeout=30).run()
            app.button_group(key="edition").set_value("Pro Max").run()
            for page in pages(V5):
                with self.subTest(page=page):
                    app.button(key=f"navigate-{page}").click().run()
                    self.assertFalse(app.exception)
                    self.assertTrue(app.title)
                    if page == "Settings":
                        self.assertIn("hosted", str(app.json[0].value))
            for mode in MODES:
                app.button(key="navigate-Analysis").click().run()
                next(item for item in app.selectbox if item.label == "Experience mode").set_value(mode).run()
                self.assertTrue(any(item.value.startswith(mode.split()[0] + " ·") for item in app.caption))
