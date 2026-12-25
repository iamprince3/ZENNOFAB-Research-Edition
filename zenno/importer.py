"""Untrusted CSV/XLSX/JSON/measurement import, validation, mapping, and templates."""

import csv
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
from io import BytesIO, StringIO
import json
from math import isfinite
import re
from statistics import median
from typing import Any, Optional
from zoneinfo import ZoneInfo

import openpyxl

from bess.battery import BatterySpec, _require_finite
from bess.experiment import default_inputs
from bess.grid import GridLimits
from bess.health_data import FIELDS as CELL_FIELDS, UCONN_BYTES, parse_checkups, uconn_checkups
from bess.profiles import EnergyProfiles
from bess.scenarios import industrial_scenarios
from bess.studio import SITE_FIELDS
from bess.synthetic import synthetic_day
from . import formats

MAX_UPLOAD_BYTES = 25_000_000
MAX_ARCHIVE_BYTES = 50_000_000
MAX_SITE_INTERVALS = 150_000
MAX_MEASUREMENT_ROWS = 150_000
MAX_PREVIEW_ROWS = 20

FORBIDDEN_EXCEL_EXTENSIONS = (".xlsm", ".xlsb", ".xltm", ".xlam")
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

CANONICAL_OPTIONAL_SITE_CHANNELS = (
    "wind_kw",
    "grid_import_kw",
    "grid_export_kw",
    "energy_kwh",
    "import_price_inr_kwh",
    "export_price_inr_kwh",
    "ambient_temp_c",
    "irradiance_w_m2",
    "wind_speed_ms",
    "voltage_v",
    "current_a",
    "soc_pct",
    "soh_pct",
    "reactive_power_kvar",
    "production_units",
)

MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "missing", "--", "?"}

DEFAULT_CONVERSION_FACTORS = {
    "kW": 1.0,
    "W": 0.001,
    "MW": 1000.0,
}

TZ_ALIASES = {
    "IST": "Asia/Kolkata",
    "UTC+05:30": "Asia/Kolkata",
    "+05:30": "Asia/Kolkata",
    "GMT+05:30": "Asia/Kolkata",
    "UTC": "UTC",
    "GMT": "UTC",
}

MEASUREMENT_FIELDS = (
    "timestamp",
    "voltage_v",
    "current_a",
    "power_kw",
    "energy_kwh",
    "temperature_c",
    "soc_pct",
    "source_id",
    "quality_flag",
)

TARIFF_FIELDS = (
    "period_label",
    "start_hour_utc",
    "end_hour_utc",
    "import_rate_inr_kwh",
    "export_credit_inr_kwh",
    "wheeling_inr_kwh",
    "demand_charge_inr_kw",
    "notes",
)


def _sanitize_cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    text = str(value).strip()
    if len(text) > 200:
        text = text[:200]
    return text


def _is_formula_string(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    stripped = value.lstrip()
    if not stripped:
        return False
    if stripped.startswith("="):
        return True
    if stripped[0] in ("+", "-", "@"):
        # Allow genuine signed numeric values like "-10.5".
        try:
            float(stripped)
            return False
        except ValueError:
            return True
    return False


def _resolve_tz(tz_name: Optional[str]) -> Optional[timezone | ZoneInfo]:
    if not tz_name:
        return None
    clean = tz_name.strip()
    if clean.upper() in TZ_ALIASES:
        clean = TZ_ALIASES[clean.upper()]
    m = re.match(r"^(?:UTC|GMT)?([+-])(\d{1,2}):?(\d{2})$", clean, re.IGNORECASE)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        hrs, mins = int(m.group(2)), int(m.group(3))
        return timezone(sign * timedelta(hours=hrs, minutes=mins))
    try:
        return ZoneInfo(clean)
    except Exception:
        return None


def _parse_datetime(raw: Any, *, assume_naive_utc: bool = False, source_timezone: Optional[str] = None) -> datetime:
    if isinstance(raw, datetime):
        dt = raw
    else:
        text = str(raw or "").strip()
        if not text:
            raise ValueError("Missing timestamp value.")
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            dt = None  # type: ignore[assignment]
            for fmt in (
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M",
                "%d-%m-%Y %H:%M:%S",
                "%d-%m-%Y %H:%M",
                "%d/%m/%Y %H:%M:%S",
                "%d/%m/%Y %H:%M",
                "%Y/%m/%d %H:%M:%S",
                "%Y/%m/%d %H:%M",
                "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%d",
            ):
                try:
                    dt = datetime.strptime(text, fmt)
                    break
                except ValueError:
                    dt = None  # type: ignore[assignment]
            if dt is None:
                raise ValueError(
                    f"Unrecognized timestamp '{text}'. Use ISO-8601 (e.g., 2025-01-01T00:00:00+05:30 or 2025-01-01T00:00:00Z)."
                )
    if dt.tzinfo is None:
        tz_obj = _resolve_tz(source_timezone) if (source_timezone and source_timezone.strip().upper() != "UTC") else None
        if tz_obj is not None:
            dt = dt.replace(tzinfo=tz_obj)
        elif assume_naive_utc or (source_timezone and source_timezone.strip().upper() in ("UTC", "Z")):
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            raise ValueError(
                f"Timestamp '{dt.isoformat()}' lacks a timezone offset. Specify Source Timezone (e.g. 'Asia/Kolkata' IST or 'UTC') "
                "or enable 'Treat timezone-naive timestamps as UTC'."
            )
    return dt.astimezone(timezone.utc)


def _read_csv_rows(payload: bytes) -> tuple[list[str], list[list[str]], list[str]]:
    if not 0 < len(payload) <= MAX_UPLOAD_BYTES:
        raise ValueError(f"CSV upload must be nonempty and at most {MAX_UPLOAD_BYTES // 1_000_000} MB.")
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeError as exc:
        raise ValueError("CSV file must be UTF-8 encoded.") from exc
    warnings: list[str] = []
    reader = csv.reader(StringIO(text, newline=""))
    all_rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not all_rows:
        raise ValueError("CSV file has no rows.")
    headers = [_sanitize_cell_text(h) for h in all_rows[0]]
    if any(not h for h in headers):
        raise ValueError("CSV header contains an empty column name.")
    if len(set(headers)) != len(headers):
        raise ValueError("CSV header contains duplicate column names.")
    data_rows: list[list[str]] = []
    for idx, row in enumerate(all_rows[1:], start=2):
        if len(data_rows) >= MAX_SITE_INTERVALS:
            warnings.append(f"Row count exceeded engine ceiling ({MAX_SITE_INTERVALS}); extra rows truncated.")
            break
        padded = list(row) + [""] * max(0, len(headers) - len(row))
        padded = padded[: len(headers)]
        for col_i, cell in enumerate(padded):
            if _is_formula_string(cell):
                raise ValueError(f"Row {idx}, column '{headers[col_i]}' contains an untrusted formula expression.")
        data_rows.append([_sanitize_cell_text(c) for c in padded])
    return headers, data_rows, warnings


def _classify_worksheet(title: str, headers: list[str], sample_rows: list[list[Any]]) -> dict[str, Any]:
    """Classify an Excel sheet (engineering_data vs instruction_sheet / data_dictionary / expected_checks)."""
    t_low = title.lower()
    h_low = " ".join(str(h).lower() for h in headers)
    sugg = _suggest_mapping(headers)
    reasons: list[str] = []

    if any(k in t_low for k in ("start_here", "readme", "guide", "instruction", "about", "notes", "help")):
        return {
            "sheet_name": title, "classification": "instruction_sheet", "priority": 5,
            "recommended_kind": "reference_only",
            "reason": "Workbook documentation/guide sheet (contains instructions rather than interval time-series telemetry).",
        }
    if any(k in t_low for k in ("dictionary", "glossary", "schema", "metadata")) or ("column" in h_low and "description" in h_low):
        return {
            "sheet_name": title, "classification": "data_dictionary", "priority": 10,
            "recommended_kind": "reference_only",
            "reason": "Schema/column definition table.",
        }
    if any(k in t_low for k in ("expected", "check", "summary", "benchmark_ref")) or ("metric" in h_low and "expected_value" in h_low):
        return {
            "sheet_name": title, "classification": "summary_sheet", "priority": 12,
            "recommended_kind": "reference_only",
            "reason": "Summary / expected-check reference metrics table.",
        }

    if "cell" in sugg and "capacity_ah" in sugg:
        reasons.append("Matched cell ID & capacity checkup headers")
        return {"sheet_name": title, "classification": "engineering_data", "priority": 88, "recommended_kind": "cell_capacity", "reason": "; ".join(reasons)}
    if ("time_s" in sugg or "timestamp" in sugg or "start_utc" in sugg) and "voltage_v" in sugg and "current_a" in sugg:
        reasons.append("Matched chronological V-I-T battery telemetry headers")
        return {"sheet_name": title, "classification": "battery_telemetry", "priority": 90, "recommended_kind": "battery_telemetry_vit", "reason": "; ".join(reasons)}
    if "import_rate_inr_kwh" in sugg and "start_utc" not in sugg:
        reasons.append("Matched electricity tariff block rates")
        return {"sheet_name": title, "classification": "tariff_schedule", "priority": 82, "recommended_kind": "tariff_sheet", "reason": "; ".join(reasons)}
    if "start_utc" in sugg and ("load_kw" in sugg or "solar_kw" in sugg or "wind_kw" in sugg):
        score = 95
        if "annual" in t_low or len(sample_rows) >= 20:
            score += 3
        reasons.append(f"Matched timestamp + engineering power channels ({', '.join(k for k in ('start_utc', 'load_kw', 'solar_kw', 'wind_kw', 'import_price_inr_kwh', 'ambient_temp_c') if k in sugg)})")
        return {"sheet_name": title, "classification": "engineering_data", "priority": score, "recommended_kind": "site_energy", "reason": "; ".join(reasons)}
    if "timestamp" in sugg and ("voltage_v" in sugg or "current_a" in sugg or "power_kw" in sugg or "energy_kwh" in sugg):
        reasons.append("Matched meter timestamp & measurement fields")
        return {"sheet_name": title, "classification": "measurement_data", "priority": 85, "recommended_kind": "measurement_record", "reason": "; ".join(reasons)}

    return {
        "sheet_name": title,
        "classification": "reference_table" if len(headers) <= 3 and len(sample_rows) < 20 else "unknown_table",
        "priority": 20,
        "recommended_kind": "site_energy",
        "reason": "General table without recognized primary timestamp/load columns.",
    }


def _detect_timezone_hint_from_sheets(sheet_samples: dict[str, list[list[Any]]]) -> Optional[str]:
    for rows in sheet_samples.values():
        for row in rows[:25]:
            joined = " ".join(str(c) for c in row if c is not None)
            if "UTC+05:30" in joined or "IST" in joined or "Asia/Kolkata" in joined:
                return "Asia/Kolkata"
    return None


def _read_xlsx_sheets(
    payload: bytes,
    selected_sheet: Optional[str] = None,
    *,
    allow_full_rows: bool = True,
) -> tuple[list[str], str, list[str], list[list[Any]], list[str], list[dict[str, Any]], Optional[str]]:
    if not 0 < len(payload) <= MAX_UPLOAD_BYTES:
        raise ValueError(f"Excel workbook must be nonempty and at most {MAX_UPLOAD_BYTES // 1_000_000} MB.")
    warnings: list[str] = ["Workbook opened in strict read-only data_only mode; macros and formulas are never executed."]
    try:
        wb = openpyxl.load_workbook(BytesIO(payload), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("Invalid or corrupted .xlsx Excel workbook.") from exc
    try:
        sheet_names = list(wb.sheetnames)
        if not sheet_names:
            raise ValueError("Excel workbook contains no worksheets.")

        sheet_profiles: list[dict[str, Any]] = []
        sheet_samples: dict[str, list[list[Any]]] = {}
        for sname in sheet_names:
            ws_probe = wb[sname]
            probe_rows: list[list[Any]] = []
            for r in ws_probe.iter_rows(values_only=True):
                if any(c is not None and str(c).strip() != "" for c in r):
                    probe_rows.append(list(r))
                if len(probe_rows) >= 25:
                    break
            sheet_samples[sname] = probe_rows
            if probe_rows:
                p_headers = [_sanitize_cell_text(h) for h in probe_rows[0]]
                while p_headers and not p_headers[-1]:
                    p_headers.pop()
                prof = _classify_worksheet(sname, p_headers, probe_rows[1:])
            else:
                prof = {"sheet_name": sname, "classification": "empty", "priority": 0, "recommended_kind": "reference_only", "reason": "Empty sheet"}
            sheet_profiles.append(prof)

        tz_hint = _detect_timezone_hint_from_sheets(sheet_samples)
        if selected_sheet and selected_sheet in sheet_names:
            target = selected_sheet
        else:
            # Never blindly choose Start_Here when an engineering sheet exists (Defect I01)
            ranked = sorted(sheet_profiles, key=lambda x: x["priority"], reverse=True)
            target = ranked[0]["sheet_name"]
            if target != sheet_names[0]:
                warnings.append(
                    f"Auto-selected engineering sheet '{target}' ({ranked[0]['classification']}) instead of '{sheet_names[0]}' ({next(p['classification'] for p in sheet_profiles if p['sheet_name']==sheet_names[0])})."
                )

        ws = wb[target]
        raw_rows: list[list[Any]] = []
        row_limit = MAX_SITE_INTERVALS + 1 if allow_full_rows else 500
        for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
            if row_idx > row_limit:
                warnings.append(f"Worksheet truncated at engine row limit ({MAX_SITE_INTERVALS}).")
                break
            if any(cell is not None and str(cell).strip() != "" for cell in row):
                raw_rows.append(list(row))
        if not raw_rows:
            raise ValueError(f"Worksheet '{target}' is empty.")
        hdr_idx = 0
        for cand_i in range(min(10, len(raw_rows))):
            cand_clean = [_sanitize_cell_text(h) for h in raw_rows[cand_i]]
            while cand_clean and not cand_clean[-1]:
                cand_clean.pop()
            if len(cand_clean) >= 2 and all(cand_clean):
                hdr_idx = cand_i
                break
        headers = [_sanitize_cell_text(h) for h in raw_rows[hdr_idx]]
        while headers and not headers[-1]:
            headers.pop()
        if not headers or any(not h for h in headers):
            raise ValueError(f"Worksheet '{target}' header row has blank column names.")
        if len(set(headers)) != len(headers):
            raise ValueError(f"Worksheet '{target}' header row has duplicate column names.")
        rows: list[list[Any]] = []
        for idx, row in enumerate(raw_rows[hdr_idx + 1 :], start=hdr_idx + 2):
            sliced = list(row[: len(headers)]) + [None] * max(0, len(headers) - len(row))
            cleaned: list[Any] = []
            for col_i, cell in enumerate(sliced):
                if _is_formula_string(cell):
                    raise ValueError(
                        f"Worksheet '{target}' row {idx}, column '{headers[col_i]}' contains an uncached formula or script token."
                    )
                cleaned.append(cell.isoformat() if isinstance(cell, datetime) else _sanitize_cell_text(cell))
            rows.append(cleaned)
        return sheet_names, target, headers, rows, warnings, sheet_profiles, tz_hint
    finally:
        wb.close()


def _suggest_mapping(headers: list[str]) -> dict[str, str]:
    lower_map = {h.lower().replace(" ", "_").replace("-", "_"): h for h in headers}
    synonyms = {
        "start_utc": ("start_utc", "timestamp", "time", "datetime", "utc", "date_time", "interval_start", "date", "local_time"),
        "timestamp": ("timestamp", "start_utc", "time", "datetime", "utc", "date_time"),
        "time_part": ("time_only", "time_of_day"),
        "time_s": ("time_s", "elapsed_s", "seconds", "t_s", "time_sec"),
        "soc_truth": ("soc_truth", "true_soc", "soc_ref", "reference_soc", "reference_soc_pct"),
        "load_kw": ("load_kw", "load", "industrial_load", "demand_kw", "site_load_kw", "load_power", "active_power_kw", "consumption_kw"),
        "solar_kw": ("solar_kw", "solar", "pv_kw", "pv", "solar_generation_kw", "pv_generation", "pv_power_kw", "solar_power_kw"),
        "wind_kw": ("wind_kw", "wind", "wind_generation_kw", "wind_power_kw"),
        "grid_import_kw": ("grid_import_kw", "import_kw", "utility_import_kw"),
        "grid_export_kw": ("grid_export_kw", "export_kw", "utility_export_kw"),
        "battery_power_kw": ("battery_power_kw", "battery_kw", "bess_kw", "battery_power", "schedule_kw"),
        "import_price_inr_kwh": ("import_tariff_inr_per_kwh", "import_price_inr_kwh", "import_rate_inr_kwh", "tariff_inr_kwh", "price_inr_kwh"),
        "export_price_inr_kwh": ("export_tariff_inr_per_kwh", "export_price_inr_kwh", "export_credit_inr_kwh"),
        "ambient_temp_c": ("ambient_temp_c", "ambient_temperature_c", "air_temp_c", "outside_temp_c"),
        "irradiance_w_m2": ("irradiance_w_m2", "ghi_w_m2", "ghi", "irradiance"),
        "wind_speed_ms": ("wind_speed_ms", "wind_ms", "wind_speed"),
        "reactive_power_kvar": ("reactive_power_kvar", "q_kvar"),
        "production_units": ("production_units", "units_produced", "output_units"),
        "cell": ("cell", "cell_id"),
        "protocol": ("protocol", "batch"),
        "ordinal": ("ordinal", "rpt", "checkup_index"),
        "elapsed_h": ("elapsed_h", "elapsed_hours", "hours", "time_h"),
        "capacity_ah": ("capacity_ah", "discharge_ah", "capacity"),
        "discharged_ah": ("discharged_ah", "cumulative_ah", "throughput_ah"),
        "voltage_v": ("voltage_v", "voltage", "v"),
        "current_a": ("current_a", "current", "i_a"),
        "power_kw": ("power_kw", "power", "ac_power_kw"),
        "energy_kwh": ("energy_kwh", "energy"),
        "temperature_c": ("temperature_c", "temp_c", "temperature", "cell_temp_c"),
        "soc_pct": ("soc_pct", "soc", "soc_percent", "reference_soc_pct"),
        "soh_pct": ("soh_pct", "soh"),
        "source_id": ("source_id", "meter_id", "device_id"),
        "quality_flag": ("quality_flag", "quality", "status"),
        "period_label": ("period_label", "period", "slot", "tod_slot"),
        "start_hour_utc": ("start_hour_utc", "start_hour", "from_hour"),
        "end_hour_utc": ("end_hour_utc", "end_hour", "to_hour"),
        "import_rate_inr_kwh": ("import_rate_inr_kwh", "import_rate", "energy_charge_inr", "rate_inr"),
        "export_credit_inr_kwh": ("export_credit_inr_kwh", "export_credit", "export_rate"),
        "wheeling_inr_kwh": ("wheeling_inr_kwh", "wheeling_charge"),
        "demand_charge_inr_kw": ("demand_charge_inr_kw", "demand_charge"),
        "notes": ("notes", "remark", "remarks"),
    }
    suggestions: dict[str, str] = {}
    for target, candidates in synonyms.items():
        for cand in candidates:
            if cand in lower_map:
                suggestions[target] = lower_map[cand]
                break
    return suggestions


def _detect_channel_units_and_rationale(headers: list[str], mapping: dict[str, str], default_power_unit: str = "kW") -> list[dict[str, Any]]:
    details: list[dict[str, Any]] = []
    reverse_map = {src: tgt for tgt, src in mapping.items()}
    for h in headers:
        hl = h.lower()
        tgt = reverse_map.get(h)
        orig_unit = "unknown"
        norm_unit = "preserved"
        uncertainty = None
        if tgt == "start_utc" or tgt == "timestamp":
            orig_unit = "timestamp"
            norm_unit = "UTC ISO-8601"
        elif "_w" in hl and "_kw" not in hl:
            orig_unit = "W"
            norm_unit = "kW"
        elif "_mw" in hl and "_mwh" not in hl:
            orig_unit = "MW"
            norm_unit = "kW"
        elif "_kwh" in hl or "kwh" in hl:
            orig_unit = "kWh" if "inr" not in hl else "INR/kWh"
            norm_unit = orig_unit
        elif "_kw" in hl or "kw" in hl:
            orig_unit = default_power_unit
            norm_unit = "kW"
        elif "_c" in hl or "temp" in hl:
            orig_unit = "degC"
            norm_unit = "degC"
        elif "_v" in hl or "voltage" in hl:
            orig_unit = "V"
            norm_unit = "V"
        elif "_a" in hl or "current" in hl:
            orig_unit = "A"
            norm_unit = "A"
        elif "pct" in hl or "soc" in hl or "soh" in hl:
            orig_unit = "%"
            norm_unit = "%"
        if tgt is None:
            uncertainty = "Preserved in auxiliary_channels (unmapped to primary energy balance)."
        details.append({
            "source_column": h,
            "proposed_field": tgt or f"auxiliary:{h}",
            "original_unit": orig_unit,
            "normalized_unit": norm_unit,
            "rationale": "Synonym/unit rule match" if tgt else "Unmapped column preserved safely",
            "uncertainty": uncertainty,
            "confirmed_required": bool(tgt and orig_unit == "unknown"),
        })
    return details


def _friendly_validation_error(err_msg: str) -> str:
    if "Column mapping is missing required field 'start_utc'" in err_msg:
        return (
            "ZENNO could not identify a usable timestamp column in the selected worksheet. "
            "Select an engineering data sheet (not an instruction/guide sheet) or map the timestamp column explicitly."
        )
    if "lacks a timezone offset" in err_msg:
        return err_msg + " Hint: For Indian datasets select 'Asia/Kolkata' (IST +05:30), or 'UTC' if recorded in Universal Time."
    return err_msg


def inspect_uploaded_file(filename: str, payload: bytes, sheet_name: Optional[str] = None) -> dict:
    """Universal File Input Architecture (Stages 1-3): CSV, XLSX, XLS, JSON, TSV, TXT, GZ, PDF, PNG/JPEG."""
    lower = (filename or "upload").lower()
    if lower.endswith(FORBIDDEN_EXCEL_EXTENSIONS):
        raise ValueError("Macro-enabled Excel workbooks (.xlsm/.xlsb/.xltm/.xlam) are rejected for security.")
    digest = hashlib.sha256(payload).hexdigest()
    sheet_profiles: list[dict[str, Any]] = []
    tz_hint: Optional[str] = None
    extraction_meta: dict[str, Any] = {"extraction_tier": "native_structured", "requires_confirmation": False}

    if lower.endswith(".gz"):
        if len(payload) > MAX_ARCHIVE_BYTES:
            raise ValueError(f"Compressed archive exceeds {MAX_ARCHIVE_BYTES // 1_000_000} MB safety ceiling.")
        try:
            raw_inner = gzip.decompress(payload)
            if b"batch,cell,cycle" in raw_inner[:256] or b"charge_ah,discharge_ah" in raw_inner[:256]:
                rows, provenance = uconn_checkups(payload)
                preview = [asdict(r) for r in rows[:MAX_PREVIEW_ROWS]]
                return {
                    "filename": filename, "file_type": "uconn_gzip", "extraction_tier": "native_structured",
                    "requires_confirmation": False, "file_bytes": len(payload), "sha256": digest,
                    "sheet_names": ["cycles.csv"], "selected_sheet": "cycles.csv", "sheet_profiles": [],
                    "columns": list(CELL_FIELDS), "row_count": len(rows), "preview_rows": preview,
                    "suggested_mapping": {k: k for k in CELL_FIELDS}, "recommended_kind": "cell_capacity",
                    "warnings": [], "provenance": provenance,
                }
            headers, rows, warnings = _read_csv_rows(raw_inner)
            sheets, target, file_type = ["gzip_csv"], "gzip_csv", "csv_gz"
        except Exception as exc:
            raise ValueError(f"Failed to read compressed CSV archive: {exc}") from exc

    elif lower.endswith(".json"):
        if not 0 < len(payload) <= MAX_ARCHIVE_BYTES:
            raise ValueError(f"JSON upload must be nonempty and at most {MAX_ARCHIVE_BYTES // 1_000_000} MB.")
        headers, rows, warnings, meta = formats.parse_json_tabular(payload)
        if meta.get("json_shape") == "config":
            obj = meta["raw_obj"]
            return {
                "filename": filename, "file_type": "json", "extraction_tier": "native_structured",
                "requires_confirmation": False, "file_bytes": len(payload), "sha256": digest,
                "sheet_names": ["json"], "selected_sheet": "json", "sheet_profiles": [],
                "columns": list(obj.keys()) if isinstance(obj, dict) else [],
                "row_count": len(obj) if isinstance(obj, list) else 1,
                "preview_rows": [obj] if isinstance(obj, dict) else obj[:MAX_PREVIEW_ROWS],
                "suggested_mapping": {}, "recommended_kind": "json_config", "warnings": warnings,
            }
        sheets, target, file_type = ["json_table"], "json_table", "json"

    elif lower.endswith(".xlsx"):
        sheets, target, headers, rows, warnings, sheet_profiles, tz_hint = _read_xlsx_sheets(payload, sheet_name)
        file_type = "xlsx"

    elif lower.endswith(".xls"):
        if not 0 < len(payload) <= MAX_UPLOAD_BYTES:
            raise ValueError("Excel .xls workbook must be nonempty and at most 25 MB.")
        sheets, target, raw_xls, warnings = formats.parse_xls_bytes(payload, sheet_name)
        if not raw_xls:
            raise ValueError("Selected .xls worksheet is empty.")
        headers = [_sanitize_cell_text(h) for h in raw_xls[0]]
        rows = [[_sanitize_cell_text(c) for c in r[: len(headers)] + [""] * max(0, len(headers) - len(r))] for r in raw_xls[1:]]
        sheet_profiles = [_classify_worksheet(target, headers, rows[:20])]
        file_type = "xls"

    elif lower.endswith(".csv"):
        headers, rows, warnings = _read_csv_rows(payload)
        sheets, target, file_type = ["csv"], "csv", "csv"

    elif lower.endswith(".tsv") or lower.endswith(".txt"):
        if not 0 < len(payload) <= MAX_UPLOAD_BYTES:
            raise ValueError("Text/TSV upload exceeds size bounds.")
        headers, rows, warnings, target = formats.parse_delimited_text(payload, filename)
        sheets, file_type = [target], "tsv" if lower.endswith(".tsv") else "delimited_txt"

    elif lower.endswith(".pdf"):
        if not 0 < len(payload) <= MAX_ARCHIVE_BYTES:
            raise ValueError("PDF upload exceeds size limit.")
        pdf_res = formats.extract_pdf_tables(payload)
        headers, rows, warnings = pdf_res["headers"], pdf_res["rows"], pdf_res["warnings"]
        sheets, target, file_type = [f"pdf_pages_1_to_{pdf_res['page_count']}"], f"pdf_pages_1_to_{pdf_res['page_count']}", "pdf_extracted"
        extraction_meta = {
            "extraction_tier": pdf_res["extraction_tier"],
            "requires_confirmation": True,
            "extraction_locations": pdf_res["extraction_locations"],
        }

    elif lower.endswith((".png", ".jpg", ".jpeg")):
        if not 0 < len(payload) <= MAX_ARCHIVE_BYTES:
            raise ValueError("Image upload exceeds size limit.")
        ocr_res = formats.extract_image_table_experimental(payload, filename)
        headers, rows, warnings = ocr_res["headers"], ocr_res["rows"], ocr_res["warnings"]
        sheets, target, file_type = ["ocr_image_table"], "ocr_image_table", "image_ocr_experimental"
        extraction_meta = {
            "extraction_tier": ocr_res["extraction_tier"],
            "requires_confirmation": True,
            "extraction_locations": ocr_res["extraction_locations"],
        }

    else:
        raise ValueError(
            "Unsupported file extension. Supported native formats: .csv, .xlsx, .xls, .json, .tsv, .txt, .csv.gz; "
            "extracted/experimental adapters: .pdf, .png, .jpg."
        )

    suggestions = _suggest_mapping(headers)
    if "cell" in suggestions and "capacity_ah" in suggestions:
        rec_kind = "cell_capacity"
    elif ("time_s" in suggestions or "start_utc" in suggestions) and "voltage_v" in suggestions and "current_a" in suggestions:
        rec_kind = "battery_telemetry_vit"
    elif "import_rate_inr_kwh" in suggestions and "start_utc" not in suggestions:
        rec_kind = "tariff_sheet"
    elif "voltage_v" in suggestions or "current_a" in suggestions:
        rec_kind = "measurement_record"
    else:
        rec_kind = "site_energy"

    mapping_details = _detect_channel_units_and_rationale(headers, suggestions)
    plausible_data_sheets = [p for p in sheet_profiles if p.get("priority", 0) >= 80]
    preview_dicts = [dict(zip(headers, r)) for r in rows[:MAX_PREVIEW_ROWS]]
    return {
        "filename": filename,
        "file_type": file_type,
        "extraction_tier": extraction_meta["extraction_tier"],
        "requires_confirmation": extraction_meta["requires_confirmation"] or len(plausible_data_sheets) > 1 or tz_hint is not None,
        "extraction_locations": extraction_meta.get("extraction_locations", []),
        "file_bytes": len(payload),
        "sha256": digest,
        "sheet_names": sheets,
        "selected_sheet": target,
        "sheet_profiles": sheet_profiles,
        "detected_timezone_hint": tz_hint,
        "columns": headers,
        "row_count": len(rows),
        "preview_rows": preview_dicts,
        "suggested_mapping": suggestions,
        "mapping_details": mapping_details,
        "recommended_kind": rec_kind,
        "warnings": warnings,
    }


def _extract_table(filename: str, payload: bytes, sheet_name: Optional[str] = None) -> tuple[list[str], list[list[Any]], list[str], str, Optional[str], str]:
    lower = (filename or "").lower()
    if lower.endswith(FORBIDDEN_EXCEL_EXTENSIONS):
        raise ValueError("Macro-enabled Excel workbooks are rejected.")
    if lower.endswith(".xlsx"):
        _, target, headers, rows, warnings, _profiles, tz_hint = _read_xlsx_sheets(payload, sheet_name)
        return headers, rows, warnings, target, tz_hint, "native_structured"
    if lower.endswith(".xls"):
        _, target, raw_xls, warnings = formats.parse_xls_bytes(payload, sheet_name)
        headers = [_sanitize_cell_text(h) for h in raw_xls[0]]
        rows = [[_sanitize_cell_text(c) for c in r[: len(headers)] + [""] * max(0, len(headers) - len(r))] for r in raw_xls[1:]]
        return headers, rows, warnings, target, None, "native_structured"
    if lower.endswith(".csv"):
        headers, rows, warnings = _read_csv_rows(payload)
        return headers, rows, warnings, "csv", None, "native_structured"
    if lower.endswith(".tsv") or lower.endswith(".txt"):
        headers, rows, warnings, target = formats.parse_delimited_text(payload, filename)
        return headers, rows, warnings, target, None, "native_structured"
    if lower.endswith(".csv.gz") or lower.endswith(".gz"):
        headers, rows, warnings = _read_csv_rows(gzip.decompress(payload))
        return headers, rows, warnings, "gzip_csv", None, "native_structured"
    if lower.endswith(".json"):
        headers, rows, warnings, meta = formats.parse_json_tabular(payload)
        if meta.get("json_shape") == "config":
            raise ValueError("Config JSON is not a tabular time series.")
        return headers, rows, warnings, "json_table", None, "native_structured"
    if lower.endswith(".pdf"):
        pdf_res = formats.extract_pdf_tables(payload)
        return pdf_res["headers"], pdf_res["rows"], pdf_res["warnings"], "pdf_extracted", None, "extracted_document"
    if lower.endswith((".png", ".jpg", ".jpeg")):
        ocr_res = formats.extract_image_table_experimental(payload, filename)
        return ocr_res["headers"], ocr_res["rows"], ocr_res["warnings"], "image_ocr", None, "experimental_adapter"
    raise ValueError("Tabular validation requires .csv, .xlsx, .xls, .tsv, .txt, .json, .csv.gz, .pdf, or .png/.jpg.")


def _col_index(headers: list[str], mapping: dict[str, str], target: str, required: bool) -> Optional[int]:
    source = mapping.get(target, "")
    if not source:
        if required:
            raise ValueError(_friendly_validation_error(f"Column mapping is missing required field '{target}'."))
        return None
    if source not in headers:
        raise ValueError(f"Mapped column '{source}' for '{target}' does not exist in the selected sheet.")
    return headers.index(source)


def validate_and_parse_dataset(
    *,
    filename: str,
    payload: bytes,
    dataset_kind: str,
    sheet_name: Optional[str] = None,
    column_mapping: Optional[dict[str, str]] = None,
    interval_minutes: Optional[float] = None,
    assume_naive_utc: bool = False,
    source_timezone: Optional[str] = None,
    power_unit: str = "kW",
    channel_units: Optional[dict[str, str]] = None,
    missing_data_policy: str = "strict",
    extraction_confirmed: bool = False,
) -> dict:
    """Universal Canonical Importer (Stages 4-6): maps channels, preserves missing/aux data, checks quality & models."""
    lower = (filename or "").lower()
    digest = hashlib.sha256(payload).hexdigest()

    if dataset_kind == "cell_capacity" and lower.endswith(".gz"):
        rows, provenance = uconn_checkups(payload)
        serialized = [asdict(r) for r in rows]
        return {
            "dataset_kind": "cell_capacity",
            "filename": filename,
            "source_format": "uconn_gzip",
            "provenance": f"{provenance['source']} ({provenance['license']}, SHA-256 verified)",
            "row_count": len(rows),
            "interval_minutes": None,
            "start_utc": None,
            "end_utc": None,
            "sha256": digest,
            "normalized_sha256": digest,
            "source_timezone": "UTC",
            "validation": {
                "valid": True, "row_count": len(rows), "unique_cells": len({r.cell for r in rows}),
                "protocols": sorted({r.protocol for r in rows}), "missing_values": 0,
                "duplicate_records": 0, "invalid_values": 0, "errors": [], "warnings": [], "provenance_meta": provenance,
            },
            "quality": {"completeness_pct": 100.0, "missing_values": 0, "duplicate_records": 0, "outliers": 0},
            "payload": {"checkups": serialized, "provenance_meta": provenance},
        }

    headers, raw_rows, warnings, used_sheet, tz_hint, tier = _extract_table(filename, payload, sheet_name)
    if tier in ("extracted_document", "experimental_adapter") and not extraction_confirmed:
        # Still allow preview / programmatic checks if missing_data_policy != require_confirm, but tag warning cleanly
        warnings.append(f"Adapter tier '{tier}' requires engineer confirmation of extracted values.")
    mapping = column_mapping or _suggest_mapping(headers)
    eff_tz = source_timezone or ("UTC" if assume_naive_utc else None)
    if tz_hint and source_timezone is None and not assume_naive_utc:
        warnings.append(f"Workbook mentions timezone hint '{tz_hint}'; confirm Source Timezone before saving.")

    if dataset_kind == "site_energy":
        return _validate_site_energy(
            filename=filename,
            used_sheet=used_sheet,
            digest=digest,
            headers=headers,
            raw_rows=raw_rows,
            warnings=warnings,
            mapping=mapping,
            interval_minutes=interval_minutes,
            assume_naive_utc=assume_naive_utc,
            source_timezone=eff_tz,
            power_unit=power_unit,
            channel_units=channel_units or {},
            missing_data_policy=missing_data_policy,
            extraction_tier=tier,
        )
    if dataset_kind == "cell_capacity":
        return _validate_cell_capacity(
            filename=filename, used_sheet=used_sheet, digest=digest, headers=headers,
            raw_rows=raw_rows, warnings=warnings, mapping=mapping,
        )
    if dataset_kind == "measurement_record":
        return _validate_measurement_records(
            filename=filename, used_sheet=used_sheet, digest=digest, headers=headers,
            raw_rows=raw_rows, warnings=warnings, mapping=mapping, assume_naive_utc=assume_naive_utc,
            source_timezone=eff_tz,
        )
    if dataset_kind == "tariff_sheet":
        return _validate_tariff_sheet(
            filename=filename, used_sheet=used_sheet, digest=digest, headers=headers,
            raw_rows=raw_rows, warnings=warnings, mapping=mapping,
        )
    if dataset_kind == "battery_telemetry_vit":
        return _validate_battery_telemetry_vit(
            filename=filename, used_sheet=used_sheet, digest=digest, headers=headers,
            raw_rows=raw_rows, warnings=warnings, mapping=mapping, source_timezone=eff_tz, assume_naive_utc=assume_naive_utc,
        )
    raise ValueError(f"Unsupported dataset kind '{dataset_kind}'.")


def _build_compatible_models(
    *,
    row_count: int,
    interval_minutes: float,
    channels_present: set[str],
    has_unresolved_missing: bool,
) -> dict[str, Any]:
    return {
        "site_simulation": {
            "compatible": (not has_unresolved_missing) and row_count >= 1,
            "reason": "Ready for AC energy balance & SOC verification" if not has_unresolved_missing else "Resolve missing mapped observations first",
        },
        "economic_dispatch": {
            "compatible": (not has_unresolved_missing) and row_count >= 2,
            "reason": "Compatible (scalable rolling-horizon if > 168 steps)" if row_count > 168 else "Ready for S1rule / S2 / S3 HiGHS MILP",
        },
        "forecast_load_kw": {
            "compatible": (not has_unresolved_missing) and row_count >= 12 and "load_kw" in channels_present,
            "reason": "Ready for causal walk-forward forecasting" if row_count >= 12 else f"Requires >= 12 rows (found {row_count})",
        },
        "forecast_solar_kw": {
            "compatible": (not has_unresolved_missing) and row_count >= 12 and "solar_kw" in channels_present,
            "reason": "Solar channel present" if "solar_kw" in channels_present else "No solar_kw channel in dataset",
        },
        "forecast_wind_kw": {
            "compatible": (not has_unresolved_missing) and row_count >= 12 and "wind_kw" in channels_present,
            "reason": "Wind channel preserved in canonical dataset" if "wind_kw" in channels_present else "Dataset has no wind_kw column",
        },
        "forecast_ambient_temp_c": {
            "compatible": (not has_unresolved_missing) and row_count >= 12 and "ambient_temp_c" in channels_present,
            "reason": "Ambient temperature channel available" if "ambient_temp_c" in channels_present else "Dataset has no ambient_temp_c column",
        },
        "digital_twin_vit": {
            "compatible": "voltage_v" in channels_present and "current_a" in channels_present and row_count >= 5,
            "reason": "Direct V-I-T telemetry available" if ("voltage_v" in channels_present and "current_a" in channels_present) else "Requires voltage_v and current_a telemetry",
        },
    }


def _validate_site_energy(
    *,
    filename: str,
    used_sheet: str,
    digest: str,
    headers: list[str],
    raw_rows: list[list[Any]],
    warnings: list[str],
    mapping: dict[str, str],
    interval_minutes: Optional[float],
    assume_naive_utc: bool,
    source_timezone: Optional[str],
    power_unit: str,
    channel_units: dict[str, str],
    missing_data_policy: str = "strict",
    extraction_tier: str = "native_structured",
) -> dict:
    if power_unit not in ("kW", "W", "MW"):
        raise ValueError("power_unit must be 'kW', 'W', or 'MW'.")
    if missing_data_policy not in ("strict", "preserve_flag", "zero_fill_approved", "forward_fill_approved", "linear_interp_approved"):
        raise ValueError("Invalid missing_data_policy.")

    global_scale = DEFAULT_CONVERSION_FACTORS[power_unit]
    ts_idx = _col_index(headers, mapping, "start_utc", required=True)
    load_idx = _col_index(headers, mapping, "load_kw", required=True)
    solar_idx = _col_index(headers, mapping, "solar_kw", required=False)
    batt_idx = _col_index(headers, mapping, "battery_power_kw", required=False)

    # Energy-vs-power confusion guard (Section 25)
    load_header = headers[load_idx].lower()
    if ("kwh" in load_header or "mwh" in load_header) and channel_units.get("load_kw", power_unit) not in ("kWh_as_kW_confirmed",):
        if "kw" not in load_header.replace("kwh", ""):
            raise ValueError(
                f"Column '{headers[load_idx]}' appears to measure energy (kWh/MWh), not average power (kW). "
                "Energy values cannot be treated as power without dividing by interval duration."
            )

    if len(raw_rows) == 0:
        raise ValueError("Site dataset contains zero interval rows.")
    if len(raw_rows) > MAX_SITE_INTERVALS:
        raise ValueError(f"Site dataset exceeds maximum {MAX_SITE_INTERVALS} intervals.")

    optional_idxs = {ch: _col_index(headers, mapping, ch, required=False) for ch in CANONICAL_OPTIONAL_SITE_CHANNELS}
    mapped_col_indices = {idx for idx in [ts_idx, load_idx, solar_idx, batt_idx, *optional_idxs.values()] if idx is not None}
    aux_headers = [(i, h) for i, h in enumerate(headers) if i not in mapped_col_indices]

    def _unit_scale_for(ch: str, src_idx: Optional[int]) -> float:
        if src_idx is None:
            return 1.0
        u = channel_units.get(ch)
        if u in DEFAULT_CONVERSION_FACTORS:
            return DEFAULT_CONVERSION_FACTORS[u]
        hl = headers[src_idx].lower()
        if "_mw" in hl and "_mwh" not in hl:
            return 1000.0
        if re.search(r"(?:^|_)w$", hl):
            return 0.001
        if ch in ("load_kw", "solar_kw", "wind_kw", "battery_power_kw", "grid_import_kw", "grid_export_kw"):
            return global_scale
        return 1.0

    scale_load = _unit_scale_for("load_kw", load_idx)
    scale_solar = _unit_scale_for("solar_kw", solar_idx)
    scale_batt = _unit_scale_for("battery_power_kw", batt_idx)

    missing_count = 0
    observed_zero_count = 0
    estimated_approved_count = 0
    missing_locations: list[dict[str, Any]] = []
    invalid_errors: list[str] = []
    parsed_rows: list[tuple[datetime, float, Optional[float], Optional[float], dict[str, Any], dict[str, Any]]] = []
    seen_ts: set[datetime] = set()
    dup_count = 0

    for row_num, row in enumerate(raw_rows, start=2):
        raw_ts = row[ts_idx]
        raw_load = row[load_idx]
        if str(raw_ts).strip().lower() in MISSING_TOKENS or str(raw_load).strip().lower() in MISSING_TOKENS:
            missing_count += 1
            missing_locations.append({"row": row_num, "channel": "load_kw" if str(raw_ts).strip() else "start_utc", "status": "missing"})
            invalid_errors.append(f"Row {row_num}: missing timestamp or load value.")
            continue

        try:
            dt = _parse_datetime(raw_ts, assume_naive_utc=assume_naive_utc, source_timezone=source_timezone)
            load_val = float(raw_load) * scale_load
            _require_finite(f"Row {row_num} load_kw", load_val)
            if abs(load_val) > 10_000_000:
                raise ValueError(f"Row {row_num} load_kw exceeds bounds.")
            if load_val == 0.0:
                observed_zero_count += 1
        except (ValueError, OverflowError) as exc:
            invalid_errors.append(f"Row {row_num}: {exc}")
            continue

        # Solar channel — Defect B01 fix: blank mapped solar MUST NOT silently become 0.0!
        solar_val: Optional[float] = None
        if solar_idx is not None:
            raw_s = str(row[solar_idx]).strip()
            if raw_s.lower() in MISSING_TOKENS:
                missing_count += 1
                missing_locations.append({"row": row_num, "channel": "solar_kw", "status": "missing"})
                if missing_data_policy == "strict":
                    invalid_errors.append(
                        f"Row {row_num}: mapped solar_kw is missing (choose an approved missing-data policy instead of silent zero)."
                    )
                    continue
                elif missing_data_policy == "zero_fill_approved":
                    solar_val = 0.0
                    estimated_approved_count += 1
            else:
                try:
                    solar_val = float(raw_s) * scale_solar
                    _require_finite(f"Row {row_num} solar_kw", solar_val)
                    if solar_val < 0:
                        raise ValueError(f"Row {row_num} solar_kw cannot be negative ({solar_val}).")
                    if solar_val == 0.0:
                        observed_zero_count += 1
                except (ValueError, OverflowError) as exc:
                    invalid_errors.append(f"Row {row_num}: {exc}")
                    continue

        # Battery schedule channel — distinguish missing vs literal zero
        batt_val: Optional[float] = None
        if batt_idx is not None:
            raw_b = str(row[batt_idx]).strip()
            if raw_b.lower() in MISSING_TOKENS:
                missing_count += 1
                missing_locations.append({"row": row_num, "channel": "battery_power_kw", "status": "missing"})
                if missing_data_policy == "strict":
                    invalid_errors.append(f"Row {row_num}: mapped battery_power_kw is missing.")
                    continue
                elif missing_data_policy == "zero_fill_approved":
                    batt_val = 0.0
                    estimated_approved_count += 1
            else:
                try:
                    batt_val = float(raw_b) * scale_batt
                    _require_finite(f"Row {row_num} battery_power_kw", batt_val)
                    if batt_val == 0.0:
                        observed_zero_count += 1
                except (ValueError, OverflowError) as exc:
                    invalid_errors.append(f"Row {row_num}: {exc}")
                    continue

        if dt in seen_ts:
            dup_count += 1
            invalid_errors.append(f"Row {row_num}: duplicate timestamp {dt.isoformat()}.")
            continue
        seen_ts.add(dt)

        extra_canon: dict[str, Any] = {}
        for ch, idx_c in optional_idxs.items():
            if idx_c is None:
                continue
            raw_c = str(row[idx_c]).strip()
            if raw_c.lower() in MISSING_TOKENS:
                missing_count += 1
                missing_locations.append({"row": row_num, "channel": ch, "status": "missing"})
                extra_canon[ch] = None
            else:
                try:
                    c_val = float(raw_c) * _unit_scale_for(ch, idx_c)
                    _require_finite(f"Row {row_num} {ch}", c_val)
                    extra_canon[ch] = c_val
                except (ValueError, OverflowError) as exc:
                    invalid_errors.append(f"Row {row_num} {ch}: {exc}")
                    break

        aux_row = {h: row[idx_a] for idx_a, h in aux_headers}
        parsed_rows.append((dt, load_val, solar_val, batt_val, extra_canon, aux_row))

    if invalid_errors:
        preview_err = "; ".join(invalid_errors[:5])
        raise ValueError(_friendly_validation_error(f"Site dataset validation failed ({len(invalid_errors)} issues): {preview_err}"))

    # Apply approved forward-fill / interpolation only when explicitly requested
    if missing_data_policy in ("forward_fill_approved", "linear_interp_approved") and parsed_rows:
        sol_series = [r[2] for r in parsed_rows]
        bat_series = [r[3] for r in parsed_rows]
        for series in (sol_series, bat_series):
            last_v: Optional[float] = None
            for i_s, val_s in enumerate(series):
                if val_s is None and last_v is not None:
                    series[i_s] = last_v
                    estimated_approved_count += 1
                elif val_s is not None:
                    last_v = val_s
        parsed_rows = [(r[0], r[1], sol_series[i_r], bat_series[i_r], r[4], r[5]) for i_r, r in enumerate(parsed_rows)]

    # Defect I02 & P01 fix: NEVER invent 60-min cadence for ambiguous single-row dataset; preserve sub-minute cadence
    if interval_minutes is None:
        if len(parsed_rows) >= 2:
            deltas_sec = [(parsed_rows[k + 1][0] - parsed_rows[k][0]).total_seconds() for k in range(min(20, len(parsed_rows) - 1))]
            med_sec = float(median(deltas_sec))
            if med_sec <= 0:
                raise ValueError("Could not infer positive sampling cadence from timestamps; pass interval_minutes explicitly.")
            med_min = med_sec / 60.0
            interval_minutes = int(round(med_min)) if abs(med_min - round(med_min)) < 1e-4 and med_min >= 1.0 else round(med_min, 12)
        else:
            raise ValueError(
                "Single-row site dataset lacks sufficient timestamp spacing to infer interval duration. "
                "Specify explicit interval_minutes (e.g., 15 or 60) before integrating power into kWh."
            )
    if interval_minutes <= 0 or interval_minutes > 1440:
        raise ValueError("interval_minutes must be > 0 and <= 1440.")

    timestamps = [r[0] for r in parsed_rows]
    loads = [r[1] for r in parsed_rows]
    # Unmapped solar defaults to non-applicable (represented cleanly as 0.0 PV generation with not_applicable flag),
    # whereas mapped solar missing cells remain None under preserve_flag!
    solar_raw = [r[2] for r in parsed_rows]
    batt_raw = [r[3] for r in parsed_rows]
    has_unresolved_solar = solar_idx is not None and any(x is None for x in solar_raw)
    has_unresolved_batt = batt_idx is not None and any(x is None for x in batt_raw)
    has_unresolved_missing = has_unresolved_solar or has_unresolved_batt

    if solar_idx is None:
        solars: list[float] = [0.0] * len(timestamps)
    else:
        solars = [0.0 if x is None else float(x) for x in solar_raw]

    if batt_idx is None:
        batts: list[float] = [0.0] * len(timestamps)
    else:
        batts = [0.0 if x is None else float(x) for x in batt_raw]

    profiles = EnergyProfiles(timestamps, timedelta(minutes=interval_minutes), loads, solars)
    start_iso = profiles.timestamps[0].isoformat()
    end_iso = (profiles.timestamps[-1] + profiles.interval).isoformat()

    # Build preserved extra canonical channels & auxiliary metadata (Defect D01 fix)
    extra_payload: dict[str, Any] = {}
    channels_present = {"start_utc", "load_kw"}
    if solar_idx is not None:
        channels_present.add("solar_kw")
    if batt_idx is not None:
        channels_present.add("battery_power_kw")
    for ch, idx_c in optional_idxs.items():
        if idx_c is not None:
            extra_payload[ch] = [r[4].get(ch) for r in parsed_rows]
            channels_present.add(ch)

    aux_payload: dict[str, list[Any]] = {}
    for _, h in aux_headers:
        aux_payload[h] = [r[5].get(h) for r in parsed_rows]

    # Simple IQR/MAD outlier screening (Quality Report Section 28)
    sorted_ld = sorted(loads)
    q1 = sorted_ld[len(sorted_ld) // 4]
    q3 = sorted_ld[(3 * len(sorted_ld)) // 4]
    iqr = max(1e-6, q3 - q1)
    outlier_count = sum(1 for v in loads if v < q1 - 3.0 * iqr or v > q3 + 3.0 * iqr)

    dt_h = interval_minutes / 60.0
    payload_dict: dict[str, Any] = {
        "timestamps_utc": [t.isoformat() for t in profiles.timestamps],
        "interval_minutes": interval_minutes,
        "load_kw": list(profiles.load_kw),
        "solar_kw": solar_raw if has_unresolved_solar else list(profiles.solar_kw),
        "battery_power_kw": batt_raw if has_unresolved_batt else list(batts),
        **extra_payload,
    }
    if has_unresolved_solar:
        payload_dict["solar_kw_raw"] = solar_raw
    if has_unresolved_batt:
        payload_dict["battery_power_kw_raw"] = batt_raw
    if aux_payload:
        payload_dict["auxiliary_channels"] = aux_payload

    norm_sha = hashlib.sha256(json.dumps(payload_dict, sort_keys=True).encode("utf-8")).hexdigest()
    total_cells = len(parsed_rows) * max(1, len(channels_present))
    completeness_pct = round(max(0.0, 100.0 * (1.0 - missing_count / max(1, total_cells))), 3)

    quality_report = {
        "completeness_pct": completeness_pct,
        "missing_values": missing_count,
        "missing_locations_sample": missing_locations[:25],
        "observed_zero_count": observed_zero_count,
        "estimated_approved_count": estimated_approved_count,
        "not_applicable_channels": [ch for ch in ("solar_kw", "battery_power_kw") if (solar_idx if ch == "solar_kw" else batt_idx) is None],
        "duplicate_records": dup_count,
        "outliers_flagged": outlier_count,
        "missing_data_policy": missing_data_policy,
        "has_unresolved_missing": has_unresolved_missing,
        "summary_totals": {
            "load_kwh": round(sum(loads) * dt_h, 4),
            "peak_load_kw": round(max(loads), 4),
            "solar_kwh": round(sum(solars) * dt_h, 4) if solar_idx is not None else 0.0,
            "wind_kwh": round(sum(x for x in extra_payload["wind_kw"] if x is not None) * dt_h, 4) if "wind_kw" in extra_payload else None,
        },
        "aux_columns_preserved": [h for _, h in aux_headers],
        "compatible_models": _build_compatible_models(
            row_count=len(timestamps),
            interval_minutes=interval_minutes,
            channels_present=channels_present,
            has_unresolved_missing=has_unresolved_missing,
        ),
    }

    return {
        "dataset_kind": "site_energy",
        "filename": filename,
        "source_format": used_sheet,
        "extraction_tier": extraction_tier,
        "provenance": f"User-uploaded {filename} (sheet '{used_sheet}', tz '{source_timezone or 'UTC'}', tier '{extraction_tier}')",
        "row_count": len(timestamps),
        "interval_minutes": interval_minutes,
        "start_utc": start_iso,
        "end_utc": end_iso,
        "sha256": digest,
        "normalized_sha256": norm_sha,
        "source_timezone": source_timezone or "UTC",
        "worksheet": used_sheet,
        "quality": quality_report,
        "transformation_history": [
            f"Read sheet '{used_sheet}' via {extraction_tier}",
            f"Converted timestamps from '{source_timezone or 'UTC'}' to UTC",
            f"Normalized power unit basis ('{power_unit}' -> kW) across {len(channels_present)} canonical channel(s) + {len(aux_headers)} auxiliary column(s)",
            f"Applied missing_data_policy='{missing_data_policy}'",
        ],
        "unmapped_channels": list(aux_payload.keys()),
        "validation": {
            "valid": not has_unresolved_missing,
            "sheet": used_sheet,
            "row_count": len(timestamps),
            "interval_minutes": interval_minutes,
            "timestamp_range": f"{start_iso} to {end_iso}",
            "missing_values": missing_count,
            "observed_zeros": observed_zero_count,
            "duplicate_records": dup_count,
            "invalid_values": 0,
            "unit_normalized_to": "kW",
            "missing_data_policy": missing_data_policy,
            "has_unresolved_missing": has_unresolved_missing,
            "has_prescribed_schedule": batt_idx is not None and any(abs(b) > 0 for b in batts),
            "channels_preserved": sorted(channels_present),
            "auxiliary_channels": [h for _, h in aux_headers],
            "errors": [],
            "warnings": warnings,
        },
        "payload": payload_dict,
    }


def _validate_cell_capacity(
    *,
    filename: str,
    used_sheet: str,
    digest: str,
    headers: list[str],
    raw_rows: list[list[Any]],
    warnings: list[str],
    mapping: dict[str, str],
) -> dict:
    idxs = {field: _col_index(headers, mapping, field, required=True) for field in CELL_FIELDS}
    buf = StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(CELL_FIELDS)
    for row in raw_rows:
        writer.writerow([row[idxs[f]] for f in CELL_FIELDS])
    checkups = parse_checkups(buf.getvalue().encode("utf-8"))
    serialized = [asdict(r) for r in checkups]
    return {
        "dataset_kind": "cell_capacity",
        "filename": filename,
        "source_format": used_sheet,
        "provenance": f"User-uploaded capacity dataset {filename} (sheet '{used_sheet}'); provenance unverified",
        "row_count": len(checkups),
        "interval_minutes": None,
        "start_utc": None,
        "end_utc": None,
        "sha256": digest,
        "validation": {
            "valid": True,
            "sheet": used_sheet,
            "row_count": len(checkups),
            "unique_cells": len({r.cell for r in checkups}),
            "protocols": sorted({r.protocol for r in checkups}),
            "missing_values": 0,
            "duplicate_records": 0,
            "invalid_values": 0,
            "errors": [],
            "warnings": warnings,
        },
        "payload": {"checkups": serialized},
    }


def _validate_measurement_records(
    *,
    filename: str,
    used_sheet: str,
    digest: str,
    headers: list[str],
    raw_rows: list[list[Any]],
    warnings: list[str],
    mapping: dict[str, str],
    assume_naive_utc: bool,
    source_timezone: Optional[str] = None,
) -> dict:
    """Section 17 read-only measurement record adapter."""
    ts_idx = _col_index(headers, mapping, "timestamp", required=True)
    optional_cols = {
        key: _col_index(headers, mapping, key, required=False)
        for key in MEASUREMENT_FIELDS if key != "timestamp"
    }
    if len(raw_rows) > MAX_MEASUREMENT_ROWS:
        raise ValueError(f"Measurement file exceeds {MAX_MEASUREMENT_ROWS} rows.")

    records: list[dict[str, Any]] = []
    missing = 0
    invalid = 0
    for row_num, row in enumerate(raw_rows, start=2):
        raw_ts = row[ts_idx]
        if raw_ts == "":
            missing += 1
            raise ValueError(f"Row {row_num}: missing timestamp.")
        dt = _parse_datetime(raw_ts, assume_naive_utc=assume_naive_utc, source_timezone=source_timezone)
        rec: dict[str, Any] = {"timestamp": dt.isoformat()}
        for key, idx in optional_cols.items():
            raw_val = row[idx] if idx is not None else ""
            if raw_val == "":
                rec[key] = None
                continue
            if key in ("source_id", "quality_flag"):
                rec[key] = _sanitize_cell_text(raw_val)
            else:
                try:
                    num = float(raw_val)
                except ValueError as exc:
                    invalid += 1
                    raise ValueError(f"Row {row_num} {key}: invalid numeric value '{raw_val}'.") from exc
                if not isfinite(num):
                    raise ValueError(f"Row {row_num} {key}: must be finite.")
                if key == "soc_pct" and not 0 <= num <= 100:
                    raise ValueError(f"Row {row_num} soc_pct must be between 0 and 100.")
                rec[key] = num
        records.append(rec)
    records.sort(key=lambda r: r["timestamp"])
    return {
        "dataset_kind": "measurement_record",
        "filename": filename,
        "source_format": used_sheet,
        "provenance": f"Read-only imported measurement records ({filename}, sheet '{used_sheet}')",
        "row_count": len(records),
        "interval_minutes": None,
        "start_utc": records[0]["timestamp"] if records else None,
        "end_utc": records[-1]["timestamp"] if records else None,
        "sha256": digest,
        "validation": {
            "valid": True,
            "sheet": used_sheet,
            "row_count": len(records),
            "missing_values": missing,
            "duplicate_records": 0,
            "invalid_values": invalid,
            "read_only_adapter": True,
            "errors": [],
            "warnings": warnings,
        },
        "payload": {"records": records},
    }


def _validate_tariff_sheet(
    *,
    filename: str,
    used_sheet: str,
    digest: str,
    headers: list[str],
    raw_rows: list[list[Any]],
    warnings: list[str],
    mapping: dict[str, str],
) -> dict:
    """Parse structured billing spreadsheet without inventing missing fields; requires manual confirmation."""
    idxs = {key: _col_index(headers, mapping, key, required=False) for key in TARIFF_FIELDS}
    if idxs["import_rate_inr_kwh"] is None:
        raise ValueError("Tariff spreadsheet must map an import rate (INR/kWh) column.")
    entries = []
    missing_fields = set()
    for row_num, row in enumerate(raw_rows, start=2):
        item: dict[str, Any] = {}
        for key, idx in idxs.items():
            if idx is None or row[idx] == "":
                item[key] = None
                if key in ("export_credit_inr_kwh", "demand_charge_inr_kw", "start_hour_utc", "end_hour_utc"):
                    missing_fields.add(key)
                continue
            val = row[idx]
            if key in ("period_label", "notes"):
                item[key] = _sanitize_cell_text(val)
            elif key in ("start_hour_utc", "end_hour_utc"):
                item[key] = int(float(val))
            else:
                num = float(val)
                _require_finite(f"Row {row_num} {key}", num)
                if num < 0:
                    raise ValueError(f"Row {row_num} {key} must be nonnegative.")
                item[key] = num
        entries.append(item)

    if missing_fields:
        warnings.append(
            "Missing billing fields (" + ", ".join(sorted(missing_fields)) + ") were left blank and NOT invented. Confirm manually."
        )
    return {
        "dataset_kind": "tariff_sheet",
        "filename": filename,
        "source_format": used_sheet,
        "provenance": f"Extracted from billing spreadsheet {filename} (sheet '{used_sheet}'); requires manual confirmation",
        "row_count": len(entries),
        "interval_minutes": None,
        "start_utc": None,
        "end_utc": None,
        "sha256": digest,
        "validation": {
            "valid": True,
            "sheet": used_sheet,
            "row_count": len(entries),
            "requires_manual_confirmation": True,
            "missing_optional_fields": sorted(missing_fields),
            "errors": [],
            "warnings": warnings,
        },
        "payload": {"tariff_rows": entries},
    }


def _validate_battery_telemetry_vit(
    *,
    filename: str,
    used_sheet: str,
    digest: str,
    headers: list[str],
    raw_rows: list[list[Any]],
    warnings: list[str],
    mapping: dict[str, str],
    source_timezone: Optional[str] = None,
    assume_naive_utc: bool = False,
) -> dict:
    """Validate strictly chronological (time_s or timestamp, current_a, voltage_v, temperature_c[, soc_truth]) waveforms."""
    if not raw_rows:
        raise ValueError("Telemetry file contains zero data rows.")
    t_idx = _col_index(headers, mapping, "time_s", required=False)
    ts_idx = _col_index(headers, mapping, "start_utc", required=False) or _col_index(headers, mapping, "timestamp", required=False)
    if t_idx is None and ts_idx is None:
        raise ValueError("Telemetry mapping requires either 'time_s' (elapsed seconds) or 'timestamp'.")
    i_idx = _col_index(headers, mapping, "current_a", required=True)
    v_idx = _col_index(headers, mapping, "voltage_v", required=True)
    temp_idx = _col_index(headers, mapping, "temperature_c", required=False)
    soc_idx = _col_index(headers, mapping, "soc_truth", required=False)

    times: list[float] = []
    currents: list[float] = []
    voltages: list[float] = []
    temps: list[float] = []
    soc_truth: list[float] = []
    t0_dt: Optional[datetime] = None

    for row_num, row in enumerate(raw_rows, start=2):
        if t_idx is not None and row[t_idx] not in (None, ""):
            t_val = float(row[t_idx])
        else:
            dt = _parse_datetime(row[ts_idx], assume_naive_utc=assume_naive_utc, source_timezone=source_timezone or "UTC")
            if t0_dt is None:
                t0_dt = dt
            t_val = (dt - t0_dt).total_seconds()
        i_val = float(row[i_idx])
        v_val = float(row[v_idx])
        _require_finite(f"Row {row_num} time_s", t_val)
        _require_finite(f"Row {row_num} current_a", i_val)
        _require_finite(f"Row {row_num} voltage_v", v_val)
        if times and t_val <= times[-1]:
            raise ValueError(f"Row {row_num}: time_s must strictly increase ({t_val} <= {times[-1]}).")
        temp_val = float(row[temp_idx]) if (temp_idx is not None and row[temp_idx] not in (None, "")) else 25.0
        _require_finite(f"Row {row_num} temperature_c", temp_val)
        times.append(t_val)
        currents.append(i_val)
        voltages.append(v_val)
        temps.append(temp_val)
        if soc_idx is not None and row[soc_idx] not in (None, ""):
            s_val = float(row[soc_idx])
            _require_finite(f"Row {row_num} soc_truth", s_val)
            soc_truth.append(s_val)

    if len(times) < 5:
        raise ValueError("Battery telemetry dataset requires at least 5 chronological samples.")
    if temp_idx is None:
        warnings.append("Missing temperature_c column defaulted to 25.0 degC constant reference.")
    norm_soc = None
    if len(soc_truth) == len(times):
        if max(soc_truth) > 1.0001:
            norm_soc = [round(s / 100.0, 6) for s in soc_truth]
            warnings.append("Normalized percentage soc_truth [0-100] to fraction [0, 1].")
        else:
            norm_soc = soc_truth

    return {
        "dataset_kind": "battery_telemetry_vit",
        "filename": filename,
        "source_format": used_sheet,
        "provenance": f"User-uploaded battery V-I-T telemetry {filename} (sheet '{used_sheet}'); calibration status unverified",
        "row_count": len(times),
        "interval_minutes": None,
        "start_utc": None,
        "end_utc": None,
        "sha256": digest,
        "validation": {
            "valid": True,
            "sheet": used_sheet,
            "row_count": len(times),
            "duration_s": round(times[-1] - times[0], 3),
            "has_temperature": temp_idx is not None,
            "has_true_soc": norm_soc is not None,
            "errors": [],
            "warnings": warnings,
        },
        "payload": {
            "time_s": times,
            "current_a": currents,
            "voltage_v": voltages,
            "temperature_c": temps,
            "true_soc": norm_soc,
        },
    }


def convert_measurement_dataset_to_site_energy(
    measurement_dataset: dict,
    *,
    interval_minutes: int = 60,
    assume_solar_zero: bool = True,
) -> dict:
    """Convert read-only recorded measurement records into a validated site_energy dataset."""
    if measurement_dataset["dataset_kind"] != "measurement_record":
        raise ValueError("Source dataset must be a measurement_record.")
    records = measurement_dataset["payload"].get("records") or []
    if not records:
        raise ValueError("Measurement dataset contains no records.")
    stream = StringIO(newline="")
    w = csv.writer(stream, lineterminator="\n")
    w.writerow(["start_utc", "load_kw", "solar_kw", "battery_power_kw"])
    for rec in records:
        power = rec.get("power_kw")
        if power is None:
            energy = rec.get("energy_kwh")
            if energy is not None:
                power = float(energy) * 60.0 / interval_minutes
            elif rec.get("voltage_v") is not None and rec.get("current_a") is not None:
                power = abs(float(rec["voltage_v"]) * float(rec["current_a"])) / 1000.0
            else:
                raise ValueError(f"Record at {rec['timestamp']} lacks power_kw, energy_kwh, or V/I values.")
        w.writerow([rec["timestamp"], max(0.0, float(power)), 0.0 if assume_solar_zero else 0.0, 0.0])
    parsed = validate_and_parse_dataset(
        filename=f"converted-{measurement_dataset['filename']}",
        payload=stream.getvalue().encode("utf-8"),
        dataset_kind="site_energy",
        interval_minutes=interval_minutes,
    )
    parsed["provenance"] = f"Converted from read-only measurement dataset '{measurement_dataset['name']}' ({measurement_dataset['filename']})"
    return parsed


def _to_xlsx_bytes(sheet_name: str, headers: list[str], rows: list[list[Any]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]
    ws.append(headers)
    for row in rows:
        ws.append(list(row))
    stream = BytesIO()
    wb.save(stream)
    wb.close()
    return stream.getvalue()


def _to_csv_bytes(headers: list[str], rows: list[list[Any]]) -> bytes:
    stream = StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def generate_template(kind: str, fmt: str = "csv") -> tuple[bytes, str, str]:
    """Generate downloadable sample templates (Section 16) labeled clearly as template/synthetic examples."""
    fmt = fmt.lower()
    if kind == "battery_config":
        spec = BatterySpec(100.0, 25.0, 25.0, 0.90, 0.80, 0.80, 0.10, 0.90)
        if fmt == "json":
            data = {
                "schema": "zenno.battery_config/1",
                "template_note": "Illustrative sample battery specification",
                "battery": asdict(spec),
                "initial_soc": 0.50,
                "temperature_c": 25.0,
                "replacement_inr_per_kwh": 18000.0,
                "grid_limits": {"max_import_kw": 75.0, "max_export_kw": 0.0},
            }
            return json.dumps(data, indent=2).encode("utf-8"), "zenno-battery-config-template.json", "application/json"
        headers = ["parameter", "value", "unit", "notes"]
        rows = [
            ["nominal_energy_kwh", 100.0, "kWh", "Rated full-charge energy capacity"],
            ["max_charge_kw", 25.0, "kW", "AC charge power rating"],
            ["max_discharge_kw", 25.0, "kW", "AC discharge power rating"],
            ["charge_efficiency", 0.90, "fraction", "AC to internal efficiency"],
            ["discharge_efficiency", 0.80, "fraction", "Internal to AC efficiency"],
            ["soh", 0.80, "fraction", "Energy-based state of health"],
            ["min_soc", 0.10, "fraction", "Minimum operating SOC"],
            ["max_soc", 0.90, "fraction", "Maximum operating SOC"],
            ["initial_soc", 0.50, "fraction", "Starting SOC"],
            ["replacement_inr_per_kwh", 18000.0, "INR/kWh", "Indicative wear proxy"],
        ]
        if fmt == "xlsx":
            return _to_xlsx_bytes("BatteryConfig", headers, rows), "zenno-battery-config-template.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return _to_csv_bytes(headers, rows), "zenno-battery-config-template.csv", "text/csv"

    profiles, sched = synthetic_day(60)
    if kind == "industrial_load":
        headers = ["start_utc", "load_kw"]
        rows = [[t.isoformat(), l] for t, l in zip(profiles.timestamps, profiles.load_kw)]
        fname = f"zenno-industrial-load-template.{fmt}"
    elif kind == "solar_generation":
        headers = ["start_utc", "solar_kw"]
        rows = [[t.isoformat(), s] for t, s in zip(profiles.timestamps, profiles.solar_kw)]
        fname = f"zenno-solar-generation-template.{fmt}"
    elif kind in ("site_combined", "site_energy"):
        headers = list(SITE_FIELDS)
        rows = [[t.isoformat(), l, s, p] for t, l, s, p in zip(profiles.timestamps, profiles.load_kw, profiles.solar_kw, sched)]
        fname = f"zenno-site-energy-template.{fmt}"
    elif kind == "electricity_tariff":
        headers = list(TARIFF_FIELDS)
        rows = [
            ["Off-Peak Night", 0, 11, 7.0, 2.0, 0.81, 35.0, "Illustrative off-peak ToD block"],
            ["Peak Window", 11, 13, 12.0, 2.0, 0.81, 35.0, "Illustrative peak ToD block"],
            ["Standard Evening", 13, 24, 7.0, 2.0, 0.81, 35.0, "Illustrative off-peak ToD block"],
        ]
        fname = f"zenno-electricity-tariff-template.{fmt}"
    elif kind == "cell_capacity":
        headers = list(CELL_FIELDS)
        rows = []
        # Minimal 4-cell synthetic checkup template satisfying split_cells requirement.
        for c_idx in range(1, 5):
            cap = 1.20
            for ord_i in range(6):
                rows.append([
                    f"sample_cell_{c_idx:02d}",
                    "Synthetic_LFP_Demo",
                    ord_i,
                    ord_i * 84.0,
                    round(cap - ord_i * 0.012 - c_idx * 0.001, 4),
                    round(ord_i * 36.0, 2),
                ])
        fname = f"zenno-cell-capacity-template.{fmt}"
    elif kind == "measurement_record":
        headers = list(MEASUREMENT_FIELDS)
        rows = [
            [t.isoformat(), 415.2, round(l * 1000 / (1.732 * 415.2 * 0.95), 2), l, l, 26.5, 50.0, "SITE_METER_01", "OK"]
            for t, l in list(zip(profiles.timestamps, profiles.load_kw))[:8]
        ]
        fname = f"zenno-measurement-record-template.{fmt}"
    elif kind == "planning_site_profile":
        headers = list(SITE_FIELDS)
        rows = [[t.isoformat(), l, s, p] for t, l, s, p in zip(profiles.timestamps, profiles.load_kw, profiles.solar_kw, sched)]
        fname = f"zenno-planning-site-profile-template.{fmt}"
    elif kind == "economic_assumptions":
        headers = ["parameter", "value", "unit", "notes"]
        rows = [
            ["currency", "INR", "code", "Indian Rupees active default"],
            ["battery_capex_per_kwh", 18000.0, "INR/kWh", "Turnkey storage pack CAPEX (illustrative)"],
            ["pcs_capex_per_kw", 4500.0, "INR/kW", "Inverter / PCS CAPEX"],
            ["solar_capex_per_kwp", 42000.0, "INR/kWp", "Solar PV CAPEX"],
            ["fixed_bos_capex", 50000.0, "INR", "Switchgear & installation BOS"],
            ["annual_om_per_kw_yr", 450.0, "INR/kW-yr", "Fixed annual maintenance per kW"],
            ["annual_om_fraction_of_capex", 0.015, "fraction", "1.5% annual CAPEX O&M"],
            ["analysis_horizon_years", 15, "years", "Evaluation horizon (1..50 years)"],
            ["discount_rate", 0.10, "fraction", "10% real/nominal discount rate"],
            ["tariff_escalation_rate", 0.03, "fraction", "3% annual tariff escalation"],
            ["replacement_year", 10, "year", "Optional battery augmentation/replacement year"],
            ["replacement_cost_fraction", 0.65, "fraction", "Fraction of initial battery CAPEX"],
        ]
        fname = f"zenno-economic-assumptions-template.{fmt}"
    elif kind == "battery_telemetry_vit":
        from bess.digital_twin import generate_synthetic_vit_profile
        prof = generate_synthetic_vit_profile("HPPC Pulse", duration_s=180, dt_s=5.0)
        headers = ["time_s", "current_a", "voltage_v", "temperature_c", "soc_truth"]
        rows = [
            [t, cur, v, tc, s]
            for t, cur, v, tc, s in zip(
                prof["time_s"], prof["current_a"], prof["voltage_v"], prof["temperature_c"], prof["true_soc"]
            )
        ]
        fname = f"zenno-battery-telemetry-vit-template.{fmt}"
    elif kind == "battery_model_params":
        headers = ["parameter", "value", "unit", "notes"]
        rows = [
            ["model_type", "1RC", "enum", "Rint, 1RC, or 2RC"],
            ["chemistry", "LFP", "enum", "LFP or NMC"],
            ["nominal_capacity_ah", 100.0, "Ah", "Reference capacity at SOH=1"],
            ["r0_ohm", 0.015, "Ohm", "Instantaneous ohmic series resistance"],
            ["r1_ohm", 0.012, "Ohm", "Polarization resistance (tau1=R1*C1)"],
            ["c1_farad", 1800.0, "F", "Polarization capacitance"],
            ["c_th_j_per_k", 1200.0, "J/K", "Lumped thermal heat capacity"],
            ["r_th_k_per_w", 1.8, "K/W", "Lumped thermal resistance to ambient"],
            ["ambient_temp_c", 25.0, "degC", "Ambient reference temperature"],
        ]
        fname = f"zenno-battery-model-params-template.{fmt}"
    elif kind == "experiment_config":
        default_exp = default_inputs("Normal", 60)
        scen = industrial_scenarios(60)[0]
        payload = {
            "schema": "zenno.experiment_config/1",
            "template_note": "Illustrative synthetic experiment configuration",
            "scenario": default_exp.scenario,
            "interval_minutes": default_exp.interval_minutes,
            "battery": asdict(default_exp.battery) if default_exp.battery else None,
            "initial_soc": default_exp.initial_soc,
            "grid_limits": asdict(default_exp.grid_limits),
            "site_intervals": [
                {"start_utc": t.isoformat(), "load_kw": l, "solar_kw": s, "battery_power_kw": p}
                for t, l, s, p in zip(
                    scen.profiles.timestamps,
                    scen.profiles.load_kw,
                    scen.profiles.solar_kw,
                    scen.battery_power_kw or (0.0,) * len(scen.profiles.timestamps),
                )
            ],
        }
        return json.dumps(payload, indent=2).encode("utf-8"), "zenno-experiment-config-template.json", "application/json"
    elif kind == "spatial_world":
        from bess.powerflow import default_spatial_world
        payload = {
            "schema": "zenno.spatial_world/1",
            "template_note": "Default 9-node ZENNO 6.0 microgrid spatial configuration.",
            **default_spatial_world(),
        }
        return json.dumps(payload, indent=2).encode("utf-8"), "zenno-spatial-world-template.json", "application/json"
    else:
        raise ValueError(f"Unknown template kind '{kind}'.")

    if fmt == "json":
        payload = {
            "schema": f"zenno.template.{kind}/1",
            "template_note": "Illustrative template row structure (verify site inputs before engineering decisions).",
            "columns": headers,
            "rows": [dict(zip(headers, row)) for row in rows],
        }
        return json.dumps(payload, indent=2).encode("utf-8"), fname, "application/json"
    if fmt == "xlsx":
        return (
            _to_xlsx_bytes(kind[:28], headers, rows),
            fname,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    if fmt == "csv":
        return _to_csv_bytes(headers, rows), fname, "text/csv"
    raise ValueError("Template format must be 'csv', 'xlsx', or 'json'.")
