"""Release acceptance for the experimental hybrid, INR routing and product controls."""
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
import socket
import unittest

from bess.capabilities import V1,V4,V5,pages,status
from bess.dispatch import Tariff, dispatch, STRATEGIES
from bess.dispatch_report import experiment_record
from bess.finance import money, synthetic_prices
from bess.health import next_checkups, split_cells
from bess.hybrid import evaluate_hybrid
from bess.runtime import bound_study, retrieve_uconn, settings
from examples.india_benchmark import india_config
from test_health import fixture


class ProMaxTests(unittest.TestCase):
    def test_release_profiles_are_capabilities_and_v5_status_follows_build(self):
        self.assertNotIn("AI/ML Intelligence",pages(V1))
        self.assertIn("Hybrid Model Laboratory",pages(V4))
        self.assertEqual((*pages(V4), "Experiment Studio", "Lab Report", "Scientific Validation"), pages(V5))
        self.assertEqual(status(V5), "Under development")
        self.assertEqual(status(V5, "7777777"), "Released capability profile")

    def test_indian_numbers_and_independent_pricing(self):
        self.assertEqual(money(12345678.25),"₹1,23,45,678.25")
        self.assertEqual(money(184500,compact=True),"₹1.84 lakh")
        self.assertEqual(money(-25_000_000,compact=True),"−₹2.50 crore")
        self.assertEqual(synthetic_prices("INR").export,2)
        self.assertNotEqual(synthetic_prices("INR").export/synthetic_prices("USD").export,
                            synthetic_prices("INR").peak/synthetic_prices("USD").peak)

    def test_inr_dispatch_export_prices_import_wear_and_partial_scope(self):
        cfg = india_config(2)
        case,forecast = cfg.prepare()
        result = dispatch(case,forecast.tariff,cfg.initial_soc,(STRATEGIES[0],))
        record = experiment_record(case,forecast.tariff,cfg.initial_soc,result)
        interval = record["strategies"][STRATEGIES[0]]["intervals"][0]
        self.assertEqual(record["currency"],"INR")
        self.assertIn("interval_wear_inr",interval)
        self.assertNotIn("interval_wear_usd",interval)
        self.assertGreater(record["baseline"]["costs"]["bill_inr"],0)

    def test_online_retrieval_requires_consent_and_handles_network_failure(self):
        with patch("bess.runtime.build_opener") as opener:
            with self.assertRaisesRegex(ValueError,"explicit consent"):
                retrieve_uconn(settings({}),consent=True)
            with self.assertRaisesRegex(ValueError,"explicit consent"):
                retrieve_uconn(settings({"BESS_ONLINE_DATA":"1"}),consent=False)
            opener.assert_not_called()
            opener.return_value.open.side_effect=OSError("offline")
            with self.assertRaisesRegex(ValueError,"verified local"):
                retrieve_uconn(settings({"BESS_ONLINE_DATA":"1"}),consent=True)
        with self.assertRaises(ValueError):
            settings({"BESS_MODE":"public"})
        with self.assertRaises(ValueError):
            bound_study(replace(india_config().uncertainty,horizon=96))

    @unittest.skipUnless(find_spec("sklearn"),"Optional ML stack unavailable")
    def test_hybrid_capacity_constraint_and_model_boundary(self):
        rows = fixture()
        report = evaluate_hybrid(rows)
        test = split_cells(next_checkups(rows))["test"]
        self.assertEqual(len(test),len(report["test_predictions"]))
        for pair,result in zip(test,report["test_predictions"]):
            value = result["predictions"]["Hybrid residual Ridge"]
            self.assertGreaterEqual(value,0)
            self.assertLessEqual(value,min(1,pair.features[0]))
        self.assertIn("Unavailable",report["dispatch_qualification"])
        self.assertIn("current_soh",report["explanation"]["validation_mae_increase_pp"])


@unittest.skipUnless(find_spec("streamlit") and find_spec("plotly"),"UI dependencies unavailable")
class ProMaxUI(unittest.TestCase):
    def test_version_navigation_offline_and_session_isolation(self):
        from streamlit.testing.v1 import AppTest

        app_file = str(Path(__file__).resolve().parents[1]/"app.py")
        with (patch.object(socket.socket,"connect",side_effect=AssertionError("network")),
              patch.object(socket.socket,"connect_ex",side_effect=AssertionError("network"))):
            app = AppTest.from_file(app_file,default_timeout=40).run()
            from bess.capabilities import EDITIONS
            selector = lambda a:a.button_group(key="edition")
            selector(app).set_value(EDITIONS[V1]).run()
            self.assertFalse(app.exception)
            self.assertNotIn("navigate-Robust Optimization Laboratory",{w.key for w in app.button})
            app.button(key="navigate-Data Center").click().run()
            next(x for x in app.button if x.label=="Apply profile demo").click().run()
            self.assertEqual(app.selectbox[0].value,"Synthetic 24-hour day")
            app.button(key="navigate-Version History").click().run()
            self.assertEqual(app.title[0].value,"Version History")
            selector(app).set_value(EDITIONS[V5]).run()
            self.assertIn("navigate-Hybrid Model Laboratory",{w.key for w in app.button})
            other = AppTest.from_file(app_file,default_timeout=40).run()
            self.assertEqual(selector(other).value,EDITIONS[V4])
            self.assertIsNone(other.session_state.experiment if "experiment" in other.session_state else None)
            other.selectbox[0].set_value("Normal").run()
            other.button(key="navigate-Economic Optimization Laboratory").click().run()
            self.assertEqual(next(w.value for w in other.selectbox if w.label=="Dispatch tariff"),"Custom INR")
            other.button(key="navigate-AI/ML Intelligence").click().run()
            next(w for w in other.button if w.label=="Evaluate capacity forecast").click().run()
            self.assertTrue(other.error)
            self.assertFalse(other.get("download_button"))
