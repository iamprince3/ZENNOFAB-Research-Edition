from importlib.util import find_spec
import json
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

from bess.experiment import WITHHELD


@unittest.skipUnless(find_spec("streamlit") and find_spec("plotly"), "UI dependencies are not installed")
class AppIntegrationTests(unittest.TestCase):
    def start(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30)
        app.run().button_group(key="edition").set_value("Basic").run()
        app.button(key="navigate-Data Center").click().run()
        self.widget(app.button, "Apply profile demo").click().run()
        app.button_group(key="edition").set_value("Pro Max").run()
        return self.check(app.button(key="navigate-Overview").click().run())

    def check(self, app):
        self.assertFalse(app.exception, [error.message for error in app.exception])
        return app

    @staticmethod
    def widget(elements, label):
        return next(element for element in elements if element.label == label)

    def navigate(self, app, page):
        app.button(key=f"navigate-{page}").click()
        return self.check(app.run())

    def scenario(self, app, name, minutes):
        self.widget(app.selectbox, "Synthetic scenario").set_value(name)
        self.widget(app.selectbox, "Simulation interval (min)").set_value(minutes)
        return self.check(app.run())

    def test_all_seven_pages_render_and_export_buttons_are_available(self):
        app = self.start()
        self.assertTrue(any(mark.value.startswith("Grid peak demand 60 kW") for mark in app.caption))
        for page in (
            "Battery Laboratory", "Time-Series Energy Simulation", "Industrial Scenario Laboratory",
            "Comparative Analysis", "Scientific Validation", "Report Export",
        ):
            with self.subTest(page=page):
                app = self.navigate(app, page)
                self.assertEqual(app.title[0].value, page)
        buttons = app.get("download_button")
        self.assertEqual([button.proto.label for button in buttons], ["Download CSV", "Download HTML report"])

    def test_battery_lab_shows_engine_soc_and_rejects_an_invalid_duration(self):
        app = self.navigate(self.start(), "Battery Laboratory")
        app = self.check(self.widget(app.button, "Evaluate battery step").click().run())
        self.assertEqual(self.widget(app.metric, "Ending SOC").value, "61.25%")
        self.widget(app.number_input, "Step duration (min)").set_value(0.0)
        app = self.check(self.widget(app.button, "Evaluate battery step").click().run())
        self.assertIn("duration_h must be positive", app.error[0].value)

    def test_scenario_and_cadence_drive_charts_from_engine_results(self):
        app = self.scenario(self.start(), "Zero export", 15)
        self.assertEqual(app.session_state.experiment.scheduled.totals.curtailed_solar_kwh, 50)
        app = self.navigate(app, "Time-Series Energy Simulation")
        charts = app.get("plotly_chart")
        self.assertEqual(len(charts), 2)
        soc = json.loads(charts[1].proto.spec)["data"][0]["y"]
        run = app.session_state.experiment.scheduled
        self.assertEqual(soc, [100 * fraction for _, fraction in run.soc_history])
        self.assertEqual(len(soc), 17)

    def test_invalid_settings_do_not_leave_stale_results_or_downloads(self):
        app = self.navigate(self.start(), "Report Export")
        self.widget(app.number_input, "Initial SOC (%)").set_value(99.0)
        app = self.check(self.widget(app.button, "Apply settings and run").click().run())
        self.assertIn("Initial SOC must be within", app.error[0].value)
        self.assertFalse(app.get("download_button"))
        self.assertIsNone(app.session_state.experiment)
        self.widget(app.number_input, "Initial SOC (%)").set_value(50.0)
        self.widget(app.checkbox, "Limit grid export").set_value(True)
        app = self.check(self.widget(app.button, "Apply settings and run").click().run())
        self.assertEqual(app.session_state.experiment.scheduled.totals.grid_export_kwh, 0)
        self.assertEqual(len(app.get("download_button")), 2)

    def test_infeasible_comparison_has_no_benefit_cards_even_offline(self):
        with (
            patch.object(socket.socket, "connect", side_effect=AssertionError("network access attempted")),
            patch.object(socket.socket, "connect_ex", side_effect=AssertionError("network access attempted")),
        ):
            app = self.scenario(self.start(), "Infeasible discharge", 15)
            app = self.navigate(app, "Comparative Analysis")
            self.assertIn(WITHHELD, [warning.value for warning in app.warning])
            self.assertFalse(app.metric)
            self.assertEqual(len(app.session_state.experiment.scheduled.violations), 4)
            self.assertEqual(app.session_state.experiment.scheduled.totals.unallocated_surplus_kwh, 10)


if __name__ == "__main__":
    unittest.main()
