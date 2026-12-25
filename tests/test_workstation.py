from dataclasses import replace
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
import unittest

from bess.capabilities import DEMOS, DEMO_WORKSPACES, EDITIONS, MODES, pages
from bess.experiment import default_inputs
from bess.forecast import realized_scenarios
from bess.studio import load_studio, site_csv, studio_case
from examples.joint_risk import studies

SITE = """start_utc,load_kw,solar_kw,battery_power_kw
2026-12-04T10:00:00+00:00,10,12,-4
2026-12-04T10:15:00+00:00,8,0,2.88
2026-12-04T10:30:00+00:00,4,10,0
"""


class StudioConfiguration(unittest.TestCase):
    def test_import_and_round_trip_include_input_provenance_and_preserve_energy(self):
        inputs = default_inputs("Normal", 15)
        config = studio_case(inputs, SITE)
        restored, experiment = load_studio(config.save().encode("utf-8"))
        self.assertEqual(restored.identifier, config.identifier)
        self.assertEqual(experiment, config.replay())
        self.assertIn("unverified", experiment.source)
        self.assertIn("unverified", experiment.limitations[0])
        self.assertAlmostEqual(experiment.scheduled.totals.battery_loss_kwh, .28)
        self.assertAlmostEqual(experiment.scheduled.totals.stored_energy_change_kwh, 0)
        self.assertAlmostEqual(experiment.scheduled.totals.balance_residual_kwh, 0)

    def test_bad_uploads_clear_validation_without_accepting_results(self):
        for invalid in (SITE.replace(",8,", ",nan,"), SITE.replace("10:15", "10:14"),
                        SITE.replace("+00:00", ""), SITE.replace(",12,", ",-12,")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                site_csv(invalid, 15)
        config = studio_case(default_inputs("Normal", 15), SITE)
        no_battery = replace(config, inputs=replace(config.inputs, battery=None, initial_soc=None))
        with self.assertRaisesRegex(ValueError, "nonzero"):
            load_studio(no_battery.save().encode("utf-8"))
        payload = dict(config.payload(), results={"status": "untrusted"})
        with self.assertRaises(ValueError):
            load_studio(json.dumps(payload).encode("utf-8"))

    def test_joint_study_reuses_operating_draws_and_varies_only_synthetic_price(self):
        (_, operating), (_, joint), (_, regulated) = tuple(studies(4))
        p, f = operating.prepare()[1], joint.prepare()[1]
        first = list(realized_scenarios(p, operating.uncertainty))
        second = list(realized_scenarios(f, joint.uncertainty))
        self.assertEqual([v.profiles for _,v in first], [v.profiles for _,v in second])
        self.assertEqual([v.aging for _,v in first], [v.aging for _,v in second])
        self.assertNotEqual(first[0][1].tariff.buy, second[0][1].tariff.buy)
        self.assertEqual(regulated.uncertainty.price_sigma, 0)


@unittest.skipUnless(find_spec("streamlit") and find_spec("plotly"), "UI dependencies unavailable")
class WorkstationNavigation(unittest.TestCase):
    def test_project_from_empty_manual_input_to_reports_across_editions(self):
        from streamlit.testing.v1 import AppTest

        root = Path(__file__).resolve().parents[1]
        app = AppTest.from_file(str(root / "app.py")).run()
        self.assertTrue(all(metric.value == "—" for metric in app.metric))
        app.button(key="navigate-Project").click().run()
        app.text_input(key="project-title").set_value("Factory trial")
        next(w for w in app.button if w.label == "Create project").click().run()
        app.text_area(key="manual-intervals").set_value(
            "2026-01-01T00:00:00Z,10,12,-4\n2026-01-01T01:00:00Z,8,0,3.24")
        next(w for w in app.button if w.label == "Save input data").click().run()
        next(w for w in app.checkbox if w.label == "Use battery").set_value(True)
        next(w for w in app.button if w.label == "Apply configuration").click().run()
        app.button(key="navigate-Overview").click().run()
        next(w for w in app.button if w.label == "Run Battery Simulation").click().run()
        self.assertFalse(app.exception)
        run = app.session_state.projects["Factory trial"]["completed"][1]
        self.assertTrue(run.scheduled.feasible)
        self.assertAlmostEqual(run.scheduled.totals.stored_energy_change_kwh, 0.0)
        app.button_group(key="edition").set_value("Pro Max").run()
        app.button(key="navigate-Lab Report").click().run()
        self.assertEqual(len(app.get("download_button")), 3)
        app.button_group(key="edition").set_value("Basic").run()
        self.assertEqual(app.session_state.workspace, "Overview")
        self.assertEqual(app.session_state.projects["Factory trial"]["completed"][1], run)

    def test_clean_process_loads_the_matching_capabilities_and_starts(self):
        root = Path(__file__).resolve().parents[1]
        startup = """
from pathlib import Path
import sys

from streamlit.testing.v1 import AppTest

root = Path.cwd()
sys.path.insert(0, str(root))
import app
from bess import capabilities

assert Path(app.__file__).resolve() == root / "app.py"
assert Path(capabilities.__file__).resolve() == root / "bess" / "capabilities.py"
assert set(capabilities.DEMO_WORKSPACES) == set(capabilities.PROFILES)
result = AppTest.from_file(str(root / "app.py"), default_timeout=20).run()
assert not result.exception, [item.message for item in result.exception]
assert result.title[0].value.endswith(" Workspace")
"""
        run = subprocess.run([sys.executable, "-I", "-c", startup], cwd=root,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_all_editions_route_to_real_demos_and_hide_unsupported_workspaces(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
        for profile, edition in EDITIONS.items():
            with self.subTest(edition=edition):
                app.button_group(key="edition").set_value(edition).run()
                buttons = {x.key.removeprefix("navigate-") for x in app.button
                           if x.key and x.key.startswith("navigate-")}
                self.assertEqual(buttons, set(pages(profile)))
                app.button(key="navigate-Data Center").click().run()
                next(x for x in app.button if x.label == "Apply profile demo").click().run()
                self.assertFalse(app.exception)
                self.assertEqual(app.session_state.workspace, DEMO_WORKSPACES[profile])
                self.assertEqual(app.session_state.experiment.inputs.scenario, DEMOS[profile])

        for mode in MODES:
            next(x for x in app.selectbox if x.label == "Experience mode").set_value(mode).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state.experience_mode, mode)

    def test_studio_stages_read_the_active_ledger(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
        app.button_group(key="edition").set_value("Pro Max").run()
        app.button(key="navigate-Data Center").click().run()
        next(x for x in app.button if x.label == "Apply profile demo").click().run()
        app.button(key="navigate-Experiment Studio").click().run()
        next(x for x in app.button if x.label == "Run experiment").click().run()
        config, result = app.session_state.studio_run
        self.assertEqual(config.replay(), result)
        for stage in ("Simulate", "Compare", "Validate", "Export"):
            next(x for x in app.button_group if x.label == "Study workflow").set_value(stage).run()
            self.assertFalse(app.exception)
        self.assertEqual(len(app.get("download_button")), 4)
