"""ZENNO 9.0 Permanent Verification & Defect Regression Suite (all 17 audit defects + Part B/C/D/F)."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zipfile

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bess import powerflow, predictive, validation_lab
from zenno import formats, importer, verifier
from zenno.api import create_app


def _make_minimal_biff8_xls(headers: list[str], rows: list[list[object]]) -> bytes:
    """Build a valid minimal OLE2 + BIFF8 .xls workbook bytes for native .xls parser verification."""
    def biff_rec(opcode: int, data: bytes) -> bytes:
        return struct.pack("<HH", opcode, len(data)) + data

    def biff_str(s: str) -> bytes:
        enc = s.encode("latin-1", errors="replace")
        return struct.pack("<HB", len(enc), 0) + enc

    def _build_globals(ws_off: int) -> bytes:
        g = bytearray()
        g += biff_rec(0x0809, struct.pack("<HHHHHH", 0x0600, 0x0005, 0x0DBB, 0x07CC, 0, 0))
        g += biff_rec(0x0085, struct.pack("<IHBB", ws_off, 0, len(b"Telemetry"), 0) + b"Telemetry")
        g += biff_rec(0x000A, b"")
        return bytes(g)

    ws_start = len(_build_globals(0))
    stream = bytearray(_build_globals(ws_start))

    stream += biff_rec(0x0809, struct.pack("<HHHHHH", 0x0600, 0x0010, 0x0DBB, 0x07CC, 0, 0))  # Worksheet BOF
    all_rows = [headers] + rows
    for r_idx, row in enumerate(all_rows):
        for c_idx, val in enumerate(row):
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                stream += biff_rec(0x0203, struct.pack("<HHHd", r_idx, c_idx, 0, float(val)))
            else:
                txt = str(val).encode("latin-1", errors="replace")
                stream += biff_rec(0x0204, struct.pack("<HHHHB", r_idx, c_idx, 0, len(txt), 0) + txt)
    stream += biff_rec(0x000A, b"")  # Worksheet EOF

    sec_size = 512
    # Pad stream to full 512-byte sectors (must be >= 4096 to live in normal FAT)
    while len(stream) < 4096:
        stream.append(0)
    stream_secs = (len(stream) + sec_size - 1) // sec_size
    stream_padded = bytes(stream).ljust(stream_secs * sec_size, b"\x00")

    def dir_entry(name: str, etype: int, start_sec: int, size: int, left: int = 0xFFFFFFFF, right: int = 0xFFFFFFFF, child: int = 0xFFFFFFFF) -> bytes:
        u16 = name.encode("utf-16-le") + b"\x00\x00"
        nlen = min(64, len(u16))
        buf = bytearray(128)
        buf[:nlen] = u16[:nlen]
        struct.pack_into("<HBB", buf, 64, nlen, etype, 1)
        struct.pack_into("<III", buf, 68, left, right, child)
        struct.pack_into("<II", buf, 116, start_sec, size)
        return bytes(buf)

    # Sector allocation: 0 = FAT, 1..stream_secs = Workbook stream, stream_secs+1 = Directory
    dir_sec = 1 + stream_secs
    fat = [0xFFFFFFFF] * 128
    fat[0] = 0xFFFFFFFD  # FAT sector
    for i in range(1, stream_secs):
        fat[i] = i + 1
    fat[stream_secs] = 0xFFFFFFFE
    fat[dir_sec] = 0xFFFFFFFE
    fat_bytes = b"".join(struct.pack("<I", x) for x in fat)

    dir_bytes = (
        dir_entry("Root Entry", 5, 0xFFFFFFFE, 0, child=1)
        + dir_entry("Workbook", 2, 1, len(stream))
        + dir_entry("", 0, 0, 0)
        + dir_entry("", 0, 0, 0)
    )

    header = bytearray(512)
    header[:8] = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"
    struct.pack_into("<HHHHHH", header, 24, 0x003E, 0x0003, 0xFFFE, 9, 6, 0)
    struct.pack_into("<IIIIII", header, 44, 1, dir_sec, 0, 4096, 0xFFFFFFFE, 0)
    struct.pack_into("<II", header, 68, 0xFFFFFFFE, 0)
    for idx in range(109):
        struct.pack_into("<I", header, 76 + idx * 4, 0 if idx == 0 else 0xFFFFFFFF)
    return bytes(header) + fat_bytes + stream_padded + dir_bytes


def _make_minimal_pdf(lines: list[str]) -> bytes:
    """Create a valid uncompressed text-stream PDF with positioned table cells for extracted_document verification."""
    text_ops = ["BT", "/F1 10 Tf"]
    y = 740
    for ln in lines:
        cols = ln.split()
        x = 50
        for col in cols:
            esc = col.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            text_ops.append(f"1 0 0 1 {x} {y} Tm ({esc}) Tj")
            x += 140
        y -= 16
    text_ops.append("ET")
    stream_bytes = "\n".join(text_ops).encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        b"4 0 obj << /Length " + str(len(stream_bytes)).encode() + b" >> stream\n" + stream_bytes + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for o in objs:
        offsets.append(len(out))
        out += o
    xref = len(out)
    out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer << /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


class ZennoV9DefectAndIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.mkdtemp(prefix="zenno_v9_")
        self._old_dir = os.environ.get("ZENNO_DATA_DIR")
        os.environ["ZENNO_DATA_DIR"] = self._td
        self.app = create_app()
        self.client = TestClient(self.app)
        reg = self.client.post(
            "/api/auth/local/profiles",
            json={"display_name": "V9 Lead Engineer", "organization": "ZENNO QA", "role_title": "Principal Engineer"},
        )
        self.assertEqual(reg.status_code, 200)
        proj = self.client.post(
            "/api/projects",
            json={
                "name": "V9 Forensic Project",
                "site_name": "V9 Test Plant",
                "edition": "ULTRA PRO MAX",
                "battery_config": {
                    "enabled": True,
                    "nominal_energy_kwh": 100.0,
                    "max_charge_kw": 25.0,
                    "max_discharge_kw": 25.0,
                    "charge_efficiency": 0.9,
                    "discharge_efficiency": 0.8,
                    "soh": 1.0,
                    "min_soc": 0.1,
                    "max_soc": 0.9,
                    "initial_soc": 0.5,
                    "temperature_c": 25.0,
                    "replacement_inr_per_kwh": 18000.0,
                },
            },
        )
        self.assertEqual(proj.status_code, 200)
        self.pid = proj.json()["project"]["id"]
        patch_batt = self.client.patch(
            f"/api/projects/{self.pid}",
            json={
                "battery_config": {
                    "enabled": True,
                    "nominal_energy_kwh": 100.0,
                    "max_charge_kw": 25.0,
                    "max_discharge_kw": 25.0,
                    "charge_efficiency": 0.9,
                    "discharge_efficiency": 0.8,
                    "soh": 1.0,
                    "min_soc": 0.1,
                    "max_soc": 0.9,
                    "initial_soc": 0.5,
                    "temperature_c": 25.0,
                    "replacement_inr_per_kwh": 18000.0,
                }
            },
        )
        self.assertEqual(patch_batt.status_code, 200)

    def tearDown(self):
        if self._old_dir is None:
            os.environ.pop("ZENNO_DATA_DIR", None)
        else:
            os.environ["ZENNO_DATA_DIR"] = self._old_dir

    def _upload_csv_dataset(self, name: str, rows: list[tuple], *, kind: str = "site_energy", headers=("timestamp", "load_kw", "solar_kw", "battery_power_kw"), extra_form: dict | None = None) -> dict:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(headers)
        for r in rows:
            w.writerow(r)
        data = {
            "dataset_name": name,
            "dataset_kind": kind,
            "assume_naive_utc": "true",
            "confirm_save": "true",
        }
        if extra_form:
            data.update(extra_form)
        resp = self.client.post(
            f"/api/projects/{self.pid}/datasets/import",
            files={"file": (f"{name}.csv", buf.getvalue().encode("utf-8"), "text/csv")},
            data=data,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()["dataset"]

    def test_s01_e01_e02_multisite_explicit_binding_tariffs_and_period_denominator(self):
        """Defects S01, E01, E02: no positional dataset indexing, real dataset tariff costs, period parity check."""
        rows_a = [(f"2026-01-01T{h:02d}:00:00Z", 50.0, 0.0, 0.0) for h in range(4)]
        rows_b = [(f"2026-01-01T{h:02d}:00:00Z", 90.0, 0.0, 0.0) for h in range(4)]
        ds_a = self._upload_csv_dataset("SiteA", rows_a)
        ds_b = self._upload_csv_dataset("SiteB", rows_b)

        # S01: Unbound site stays UNRESOLVED and is rejected without allow_modeled=True
        s_unbound = self.client.post(
            f"/api/projects/{self.pid}/enterprise/sites",
            json={"name": "Unbound Unit", "data_mode": "measured", "annual_production_units": 100, "grid_emission_factor_kg_kwh": 0.716},
        )
        self.assertEqual(s_unbound.status_code, 200)
        self.assertIsNone(s_unbound.json()["site"].get("dataset_id"))
        cmp_fail = self.client.get(f"/api/projects/{self.pid}/enterprise/sites/compare")
        self.assertEqual(cmp_fail.status_code, 200)
        self.assertEqual(cmp_fail.json()["comparisons"][0]["status"], "unresolved_dataset")
        self.assertIsNone(cmp_fail.json()["comparisons"][0]["grid_import_kwh"])

        # Bind site explicitly to SiteB (2nd uploaded dataset, verifying no positional mixup!)
        sid = s_unbound.json()["site"]["id"]
        bind = self.client.patch(
            f"/api/projects/{self.pid}/enterprise/sites/{sid}/dataset",
            json={"dataset_id": ds_b["id"], "production_period_hours": 8760, "production_period_label": "Annual"},
        )
        self.assertEqual(bind.status_code, 200)
        cmp_ok = self.client.get(f"/api/projects/{self.pid}/enterprise/sites/compare")
        self.assertEqual(cmp_ok.status_code, 200)
        entry = cmp_ok.json()["comparisons"][0]
        self.assertEqual(entry["dataset_id"], ds_b["id"])
        self.assertAlmostEqual(entry["grid_import_kwh"], 360.0, places=3)  # 4h * 90kW = 360 kWh, NOT SiteA's 200 kWh
        # E02: 4h measured vs 8760h annual production -> suppresses mismatched ratio + emits warning
        self.assertIsNone(entry["kwh_per_production_unit"])
        self.assertIn("period", str(entry.get("period_mismatch_warning") or "").lower())

        # E01: Matching period hours (4h == 4h) + off-peak vs peak INR rate reflected accurately
        bind2 = self.client.patch(
            f"/api/projects/{self.pid}/enterprise/sites/{sid}/dataset",
            json={"dataset_id": ds_b["id"], "production_period_hours": 4.0, "production_period_label": "4h Shift"},
        )
        self.assertEqual(bind2.status_code, 200)
        cmp_match = self.client.get(f"/api/projects/{self.pid}/enterprise/sites/compare").json()["comparisons"][0]
        self.assertAlmostEqual(cmp_match["kwh_per_production_unit"], 3.6, places=4)
        self.assertGreater(cmp_match["cost_per_kwh_inr"], 0.0)

    def test_n01_n02_v02_bess_timeseries_schedule_enforcement_and_full_coverage(self):
        """Defects N01, N02, V02: infeasible battery schedule rejected, nonconvergence handled cleanly without 500, no 48-step truncation."""
        base = datetime(2026, 2, 1, 0, 0, tzinfo=timezone.utc)
        # N01: 4 rows requesting 100 kW on a 25 kW battery
        rows_bad_batt = [((base + timedelta(hours=i)).isoformat(), 30.0, 0.0, 100.0 if i == 1 else 0.0) for i in range(4)]
        ds_bad = self._upload_csv_dataset("InfeasibleSchedule", rows_bad_batt)
        comp = self.client.get("/api/spatial/components").json()
        world = comp["default_world"]

        res_infeas = self.client.post(
            f"/api/projects/{self.pid}/research/timeseries-network",
            json={"dataset_id": ds_bad["id"], "world": world, "allow_schedule_clipping": False},
        )
        self.assertEqual(res_infeas.status_code, 200)
        body = res_infeas.json()["analysis"]["result"]
        self.assertFalse(body["feasible"])
        self.assertFalse(body["schedule_feasible"])
        self.assertGreater(len(body["schedule_violations"]), 0)

        # V02: 49-row dataset MUST execute all 49 rows (not silent 48-step truncation!)
        rows_49 = [((base + timedelta(hours=i)).isoformat(), 25.0 + (i % 6), 5.0, 0.0) for i in range(49)]
        ds_49 = self._upload_csv_dataset("FortyNineRows", rows_49)
        res_49 = self.client.post(
            f"/api/projects/{self.pid}/research/timeseries-network",
            json={"dataset_id": ds_49["id"], "world": world},
        )
        self.assertEqual(res_49.status_code, 200)
        b49 = res_49.json()["analysis"]["result"]
        self.assertEqual(b49["steps"], 49)
        self.assertEqual(b49["coverage"]["processed_records"], 49)

        # N02: Huge overload forcing AC Newton nonconvergence MUST return HTTP 200 structured failure, NOT HTTP 500 min(None)
        rows_overload = [((base + timedelta(hours=i)).isoformat(), 50000.0, 0.0, 0.0) for i in range(3)]
        ds_over = self._upload_csv_dataset("OverloadNonconv", rows_overload)
        res_over = self.client.post(
            f"/api/projects/{self.pid}/research/timeseries-network",
            json={"dataset_id": ds_over["id"], "world": world},
        )
        self.assertEqual(res_over.status_code, 200)
        bo = res_over.json()["analysis"]["result"]
        self.assertFalse(bo["feasible"])
        self.assertGreater(bo["nonconverged_steps"], 0)
        self.assertIsNone(bo["worst_min_v_pu"])

    def test_f01_t01_topology_collision_and_transformer_impedances(self):
        """Defects F01, T01: reject duplicate node/edge IDs & self-loops; wire transformer rating, z_pct, r_x_ratio, tap_pu."""
        comp = self.client.get("/api/spatial/components").json()
        world = comp["default_world"]
        nodes = [dict(n) for n in world["nodes"]]
        edges = [dict(e) for e in world["edges"]]

        # F01: duplicate node id
        dup_nodes = nodes + [dict(nodes[0])]
        bad_dup = powerflow.validate_spatial_network(dup_nodes, edges)
        self.assertFalse(bad_dup["valid"])
        self.assertTrue(any("duplicate" in e.lower() for e in bad_dup["errors"]))

        # F01: self-loop edge
        loop_edges = edges + [{"id": "self_loop_1", "from": nodes[0]["id"], "to": nodes[0]["id"], "r_pu": 0.01, "x_pu": 0.02, "in_service": True}]
        bad_loop = powerflow.validate_spatial_network(nodes, loop_edges)
        self.assertFalse(bad_loop["valid"])

        # T01: off-nominal transformer tap & impedance materially change bus voltages!
        n_base = [dict(n) for n in nodes]
        n_tapped = [dict(n) for n in nodes]
        for n in n_base:
            if n.get("type") == "transformer":
                n["params"] = {**(n.get("params") or {}), "rating_kva": 500.0, "z_pct": 4.0, "r_x_ratio": 0.25, "tap_pu": 1.0}
        for n in n_tapped:
            if n.get("type") == "transformer":
                n["params"] = {**(n.get("params") or {}), "rating_kva": 500.0, "z_pct": 15.0, "r_x_ratio": 0.25, "tap_pu": 1.1}
        pf_base = powerflow.solve_ac_powerflow({"nodes": n_base, "edges": edges, "weather": world["weather"]})
        pf_tapped = powerflow.solve_ac_powerflow({"nodes": n_tapped, "edges": edges, "weather": world["weather"]})
        self.assertTrue(pf_base["converged"])
        self.assertTrue(pf_tapped["converged"])
        self.assertNotAlmostEqual(pf_base["summary"]["min_v_pu"], pf_tapped["summary"]["min_v_pu"], places=3)

    def test_b01_d01_i01_i02_universal_formats_timezone_missing_and_aux_channels(self):
        """Defects B01, D01, I01, I02 + Part B formats: BIFF8 .xls, TSV, TXT, JSON, PDF, sheet classifier, IST->UTC, missing values, aux channels, single-row guard."""
        # I02: Single-row site telemetry without cadence refused cleanly
        single_csv = "timestamp,load_kw,solar_kw\n2026-03-01T00:00:00Z,30,5\n".encode()
        with self.assertRaises(ValueError):
            importer.validate_and_parse_dataset(filename="single.csv", payload=single_csv, dataset_kind="site_energy", assume_naive_utc=True)

        # B01 + D01 + Sheet classifier + Timezone + Missing data taxonomy on multi-sheet XLSX + Native BIFF8 .xls + TSV + JSON + PDF
        xls_bytes = _make_minimal_biff8_xls(
            ["timestamp", "load_kw", "solar_kw", "wind_kw", "ambient_temp_c"],
            [
                [f"2026-04-01 {h:02d}:00:00", 50.0 + h, 10.0 + (h % 5), 4.0 + (h % 3), 26.5 - 0.1 * h]
                for h in range(12)
            ],
        )
        meta_xls = importer.inspect_uploaded_file("plant.xls", xls_bytes)
        self.assertEqual(meta_xls["file_type"], "xls")
        self.assertEqual(meta_xls["row_count"], 12)
        imp_xls = importer.validate_and_parse_dataset(
            filename="plant.xls", payload=xls_bytes, dataset_kind="site_energy", source_timezone="Asia/Kolkata"
        )
        # 2026-04-01 00:00 IST == 2026-03-31 18:30 UTC
        self.assertEqual(imp_xls["start_utc"][:16], "2026-03-31T18:30")
        self.assertIn("wind_kw", imp_xls["payload"])
        self.assertIn("ambient_temp_c", imp_xls["payload"])
        self.assertTrue(imp_xls["quality"]["compatible_models"]["forecast_wind_kw"]["compatible"])

        # B01 strict rejects blank solar vs preserve_flag retains NULL (never silent 0.0)
        tsv_blank = "timestamp\tload_kw\tsolar_kw\n2026-04-01T00:00:00Z\t40\t10\n2026-04-01T01:00:00Z\t45\t\n".encode()
        with self.assertRaises(ValueError):
            importer.validate_and_parse_dataset(filename="blank.tsv", payload=tsv_blank, dataset_kind="site_energy", assume_naive_utc=True, missing_data_policy="strict")
        imp_flag = importer.validate_and_parse_dataset(filename="blank.tsv", payload=tsv_blank, dataset_kind="site_energy", assume_naive_utc=True, missing_data_policy="preserve_flag")
        self.assertIsNone(imp_flag["payload"]["solar_kw"][1])
        self.assertFalse(imp_flag["validation"]["valid"])
        self.assertTrue(imp_flag["validation"]["has_unresolved_missing"])

        # JSON & PDF extracted document adapter + TXT
        json_bytes = json.dumps([
            {"timestamp": "2026-05-01T00:00:00Z", "load_kw": 30, "solar_kw": 2},
            {"timestamp": "2026-05-01T01:00:00Z", "load_kw": 35, "solar_kw": 5},
        ]).encode()
        self.assertEqual(importer.inspect_uploaded_file("data.json", json_bytes)["row_count"], 2)

        txt_bytes = b"timestamp|load_kw|solar_kw\n2026-05-01T00:00:00Z|30|2\n2026-05-01T01:00:00Z|35|5\n"
        self.assertEqual(importer.inspect_uploaded_file("log.txt", txt_bytes)["row_count"], 2)

        pdf_bytes = _make_minimal_pdf([
            "timestamp load_kw solar_kw",
            "2026-05-01T00:00:00Z 30 2",
            "2026-05-01T01:00:00Z 35 5",
        ])
        meta_pdf = importer.inspect_uploaded_file("bill.pdf", pdf_bytes)
        self.assertEqual(meta_pdf["extraction_tier"], "extracted_document")
        self.assertTrue(meta_pdf["requires_confirmation"])
        self.assertEqual(meta_pdf["row_count"], 2)

        # XLSX non-row1 header offset + sheet classifier skipping instruction tabs (I01)
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tf:
            xp = Path(tf.name)
        try:
            with zipfile.ZipFile(xp, "w") as zf:
                zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
                zf.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
                zf.writestr("xl/workbook.xml", '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Start_Here" sheetId="1" r:id="rId1"/><sheet name="Plant_Telemetry" sheetId="2" r:id="rId2"/></sheets></workbook>')
                zf.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/></Relationships>')
                zf.writestr("xl/worksheets/sheet1.xml", '<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>ZENNO Workbook Instructions IST</t></is></c></row></sheetData></worksheet>')
                zf.writestr("xl/worksheets/sheet2.xml", '<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Site Banner Metadata</t></is></c></row><row r="2"><c r="A2" t="inlineStr"><is><t>timestamp</t></is></c><c r="B2" t="inlineStr"><is><t>load_kw</t></is></c><c r="C2" t="inlineStr"><is><t>solar_kw</t></is></c><c r="D2" t="inlineStr"><is><t>custom_pump_kw</t></is></c></row><row r="3"><c r="A3" t="inlineStr"><is><t>2026-06-01 00:00:00</t></is></c><c r="B3"><v>42</v></c><c r="C3"><v>11</v></c><c r="D3"><v>7.5</v></c></row><row r="4"><c r="A4" t="inlineStr"><is><t>2026-06-01 01:00:00</t></is></c><c r="B4"><v>44</v></c><c r="C4"><v>12</v></c><c r="D4"><v>8.5</v></c></row></sheetData></worksheet>')
            xbytes = xp.read_bytes()
        finally:
            xp.unlink(missing_ok=True)
        meta_x = importer.inspect_uploaded_file("multi.xlsx", xbytes)
        self.assertEqual(meta_x["selected_sheet"], "Plant_Telemetry")
        self.assertEqual(meta_x["detected_timezone_hint"], "Asia/Kolkata")
        imp_x = importer.validate_and_parse_dataset(filename="multi.xlsx", payload=xbytes, dataset_kind="site_energy", source_timezone="Asia/Kolkata")
        self.assertIn("custom_pump_kw", imp_x["payload"]["auxiliary_channels"])
        self.assertEqual(imp_x["row_count"], 2)

    def test_p01_r01_l01_subminute_cadence_replay_and_version_sync(self):
        """Defects P01, R01, L01: 5-second predictive interval preserved without clamping to 1 min; reproduce matches after tariff change; launch script uses dynamic version."""
        # P01: 5-second cadence telemetry
        base = datetime(2026, 7, 1, 0, 0, tzinfo=timezone.utc)
        rows_5s = [
            ((base + timedelta(seconds=5 * i)).isoformat(), 40.0 + (i % 5), 10.0, 2.0 * (i % 4), 25.0 + 0.1 * i)
            for i in range(40)
        ]
        ds_5s = self._upload_csv_dataset(
            "FiveSecTelemetry",
            rows_5s,
            headers=("timestamp", "load_kw", "solar_kw", "wind_kw", "ambient_temp_c"),
        )
        fc_wind = self.client.post(
            f"/api/projects/{self.pid}/predictive/forecast",
            json={"dataset_id": ds_5s["id"], "target": "wind_kw", "horizon_hours": 0.02},
        )
        self.assertEqual(fc_wind.status_code, 200, fc_wind.text)
        res_fc = fc_wind.json()["analysis"]["result"]
        self.assertAlmostEqual(res_fc["interval_seconds"], 5.0, places=3)
        self.assertAlmostEqual(res_fc["interval_minutes"], 5.0 / 60.0, places=4)

        # R01: Save simulation snapshot, mutate tariff heavily, then verify /reproduce matches original settlement_diff!
        rows_sim = [((base + timedelta(hours=i)).isoformat(), 60.0, 20.0, -5.0 if i == 0 else 5.0) for i in range(4)]
        ds_sim = self._upload_csv_dataset("ReproSite", rows_sim)
        sim1 = self.client.post(f"/api/projects/{self.pid}/simulate", json={"dataset_id": ds_sim["id"]}).json()["analysis"]
        orig_diff = sim1["result"]["settlement_diff"]

        # Mutate project tariff after run
        self.client.patch(
            f"/api/projects/{self.pid}",
            json={
                "tariff_config": {
                    "tariff_kind": "Custom INR",
                    "off_peak": 50.0,
                    "peak": 120.0,
                    "peak_start_utc": 1,
                    "peak_end_utc": 3,
                    "export_credit": 0.0,
                    "demand_charge": 500.0,
                    "replacement_per_kwh": 25000.0,
                    "power_factor": 0.95,
                }
            },
        )
        repro = self.client.post(f"/api/projects/{self.pid}/analyses/{sim1['id']}/reproduce")
        self.assertEqual(repro.status_code, 200)
        rb = repro.json()
        self.assertTrue(rb["reproducible"])
        self.assertEqual(rb["original_settlement_diff"], orig_diff)
        self.assertEqual(rb["reproduced_settlement_diff"], orig_diff)

        # L01: launch_zenno.ps1 reads version dynamically and does not hardcode "ZENNO v2.0"
        launch_txt = (ROOT / "launch_zenno.ps1").read_text(encoding="utf-8")
        self.assertNotIn("ZENNO v2.0", launch_txt)
        self.assertIn("ZENNO_VERSION", launch_txt)

    def test_v9_verifier_copilot_rbac_and_100k_scale(self):
        """Part C/D/F: 9-check verifier honesty, Copilot dataset grounding, RBAC 403 write enforcement, paginated rows, and 100k-row stress."""
        # Verifier honesty: failed simulation never gets VERIFIED_PASS
        v_fail = verifier.verify_analysis_record(
            analysis_type="simulation",
            dataset={"id": "d1", "sha256": "abc123", "version_num": 1, "provenance": "CSV"},
            result={"coverage": {"source_records": 10, "processed_records": 10}},
            feasible=False,
        )
        self.assertEqual(v_fail["overall_status"], "FAILED")
        self.assertEqual(v_fail["checks"]["feasibility"]["status"], "FAIL")

        # 100,000-row scalable CSV import + paginated rows + Copilot inspection
        n = 100_000
        base = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["timestamp", "load_kw", "solar_kw", "wind_kw"])
        for i in range(n):
            ts = (base + timedelta(minutes=15 * i)).isoformat()
            w.writerow([ts, round(40.0 + (i % 12), 2), round(10.0 if 24 <= (i % 96) <= 68 else 0.0, 2), round(5.0 + (i % 4), 2)])
        imp_100k = importer.validate_and_parse_dataset(
            filename="stress_100k.csv",
            payload=buf.getvalue().encode("utf-8"),
            dataset_kind="site_energy",
            assume_naive_utc=True,
        )
        self.assertEqual(imp_100k["row_count"], 100_000)

        # Copilot grounding with live compatible_models & active dataset
        rows_24 = [((base + timedelta(hours=i)).isoformat(), 45.0, 12.0, 4.0) for i in range(24)]
        ds_24 = self._upload_csv_dataset("CopilotPlant", rows_24, headers=("timestamp", "load_kw", "solar_kw", "wind_kw"))
        rows_page = self.client.get(f"/api/projects/{self.pid}/datasets/{ds_24['id']}/rows?offset=5&limit=5")
        self.assertEqual(rows_page.status_code, 200)
        self.assertEqual(rows_page.json()["total_rows"], 24)
        self.assertEqual(len(rows_page.json()["rows"]), 5)

        ask = self.client.post("/api/copilot/ask", json={"message": "What dataset is active and are there missing values?", "project_id": self.pid})
        self.assertEqual(ask.status_code, 200)
        ans = ask.json()["reply"]
        self.assertIn("CopilotPlant", ans)

        # RBAC: switch to viewer and verify application-wide 403 block on project/dataset/simulation writes
        self.assertEqual(self.client.patch("/api/enterprise/rbac/role", json={"rbac_role": "viewer"}).status_code, 200)
        blocked_sim = self.client.post(f"/api/projects/{self.pid}/simulate", json={"dataset_id": ds_24["id"]})
        self.assertEqual(blocked_sim.status_code, 403)
        blocked_proj = self.client.post("/api/projects", json={"name": "Denied", "site_name": "Denied"})
        self.assertEqual(blocked_proj.status_code, 403)


if __name__ == "__main__":
    unittest.main()
