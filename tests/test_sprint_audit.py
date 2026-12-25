"""Independent sprint acceptance assertions across physics, settlement and holdout reporting."""
from importlib.util import find_spec

from pathlib import Path
import tomllib
import unittest

from bess.robust import S4
from bess.robust_experiment import evaluate_robust, export_robust, load_robust
from bess.runtime import settings
from examples.india_benchmark import INDIA_ADAPTIVE,india_config
from examples.scientific_audit import analytical_india,tum_calendar


class SprintAuditTests(unittest.TestCase):
    def test_hand_inr_meter_and_timezone(self):
        result = analytical_india()
        self.assertEqual(result["observed"]["bill"],197.06)
        self.assertAlmostEqual(result["observed"]["residual"],0)
        self.assertAlmostEqual(result["msedcl_partial_charge"],90.39)

    def test_loopback_and_hosted_settings_are_local_by_default(self):
        path = Path(__file__).resolve().parents[1]/".streamlit"/"config.toml"
        config = tomllib.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(config["server"]["address"],"127.0.0.1")
        self.assertEqual(config["server"]["maxUploadSize"],8)
        self.assertTrue(config["server"]["enableXsrfProtection"])
        self.assertTrue(config["server"]["enableCORS"])
        self.assertFalse(config["browser"]["gatherUsageStats"])
        self.assertFalse(settings({"BESS_MODE":"hosted"}).online_data)
        self.assertEqual(settings({"BESS_MODE":"hosted","BESS_BUILD_COMMIT":"6a1d7b4"}).build_commit,"6a1d7b4")

    def test_unpinned_external_workbook_is_excluded(self):
        with self.assertRaisesRegex(ValueError,"checksum"):
            tum_calendar(b"externally supplied, unidentified workbook")

    @unittest.skipUnless(find_spec("scipy"),"SciPy unavailable")
    def test_reproducible_inr_holdout_and_paired_counts(self):
        r,_ = evaluate_robust(india_config(4),adaptive=INDIA_ADAPTIVE)
        clone,_ = evaluate_robust(*load_robust(export_robust(r)))
        self.assertEqual(export_robust(r),export_robust(clone))
        self.assertEqual(r["currency"],"INR")
        actual = [row["results"] for row in r["scenarios"][:4]]
        common = [d for d in actual if "operating_cost" in d[S4] and "operating_cost" in d["S3-A Adaptive"]]
        comp = r["paired_vs_adaptive"][S4]
        self.assertEqual(comp["common"],len(common))
        manual = sum(d[S4]["operating_cost"]-d["S3-A Adaptive"]["operating_cost"] for d in common)/len(common)
        self.assertAlmostEqual(comp["cost_delta"]["mean"],manual)
        for row in actual:
            if row[S4]["feasible"]:
                self.assertAlmostEqual(row[S4]["terminal_deviation_kwh"],0)
                self.assertAlmostEqual(row[S4]["residual_kwh"],0)
