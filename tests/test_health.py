"""Synthetic fixtures exercise code paths only. Measured results use the pinned cohort."""
from dataclasses import replace
from importlib.util import find_spec
import unittest

from bess.health import conformal_radius, evaluate_health, next_checkups, split_cells
from bess.health_data import Checkup, export_checkups, parse_checkups, uconn_checkups


def fixture():
    return tuple(Checkup(f"cell-{cell}","bench",i,84*i,1.2-i*(.01+cell*.0001),60*i)
                 for cell in range(12) for i in range(6))


class HealthTests(unittest.TestCase):
    def test_upload_checks_schema_size_duplicate_and_formula_identifiers(self):
        rows = fixture()
        self.assertEqual(parse_checkups(export_checkups(rows)),tuple(sorted(rows,key=lambda row:(row.cell,row.ordinal))))
        for invalid in (b"", b"bad,header\n1,2", b"x"*2_000_001,
                        export_checkups((*rows,rows[0])),
                        export_checkups([replace(rows[0],cell="=FORMULA")]),
                        export_checkups([replace(rows[0],capacity_ah=float("nan"))])):
            with self.assertRaises(ValueError):
                parse_checkups(invalid)
        with self.assertRaisesRegex(ValueError,"SHA-256"):
            uconn_checkups(b"arbitrary gzip bytes")

    def test_cell_disjoint_and_future_capacity_cannot_change_past_features(self):
        rows = fixture()
        before = next_checkups(rows)
        edited = list(rows)
        edited[2] = replace(edited[2],capacity_ah=.7,elapsed_h=180,discharged_ah=150)
        after = next_checkups(edited)
        self.assertEqual(before[0].features,after[0].features)
        self.assertNotEqual(before[0].observed_soh,after[0].observed_soh)
        roles = split_cells(before)
        cells = [set(x.cell for x in v) for v in roles.values()]
        self.assertEqual(sum(map(len,cells)),len(set.union(*cells)))
        self.assertTrue(all(r.target==r.origin+1 for values in roles.values() for r in values))
        self.assertEqual(roles,split_cells(before))

    def test_cell_level_interval_uses_max_error_and_withholds_small_sample(self):
        template = next_checkups(fixture())[0]
        rows = [replace(template,cell="A",observed_soh=.9),replace(template,cell="A",observed_soh=.7),
                replace(template,cell="B",observed_soh=.9),replace(template,cell="C",observed_soh=.85)]
        self.assertAlmostEqual(conformal_radius(rows,[.9,.9,.95,.95],.5), .1)
        self.assertIsNone(conformal_radius(rows,[.9,.9,.95,.95]))

    @unittest.skipUnless(find_spec("sklearn"),"Optional ML stack unavailable")
    def test_machine_learning_result_is_reproducible(self):
        rows = parse_checkups(export_checkups(fixture()))
        report = evaluate_health(rows)
        self.assertEqual(report,evaluate_health(rows))
        self.assertEqual(set(report["test"]),
          {"Persistence","Empirical aging","Ridge","Random Forest","Gradient Boosting"})
        self.assertEqual(report["test"]["Persistence"]["cells"],1)
        self.assertIsNone(report["interval"]["row_coverage"])
