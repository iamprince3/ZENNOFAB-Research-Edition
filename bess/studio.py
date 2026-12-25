"""Validate and replay a bounded experiment without depending on a UI session."""

import csv
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from hashlib import sha256
from io import StringIO
import json

from .battery import BatterySpec, _require_finite
from .experiment import ExperimentInputs, default_inputs, run_experiment
from .grid import GridLimits
from .profiles import EnergyProfiles
from .scenarios import OperatingScenario

SITE_FIELDS = ("start_utc", "load_kw", "solar_kw", "battery_power_kw")
MAX_INTERVALS = 96
FILE_LIMIT = 64_000


def site_csv(text, minutes):
    """Read average kW and a signed AC request for every UTC interval."""
    if not isinstance(text, str) or not 0 < len(text.encode("utf-8")) <= FILE_LIMIT:
        raise ValueError("Use a UTF-8 site CSV up to 64 KB.")
    if type(minutes) is not int or minutes not in (15, 60):
        raise ValueError("Choose a 15- or 60-minute cadence.")
    data = []
    try:
        reader = csv.reader(StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
        if tuple(next(reader, ())) != SITE_FIELDS:
            raise ValueError("CSV columns must be " + ", ".join(SITE_FIELDS))
        for index, row in enumerate(reader, 2):
            if len(data) >= MAX_INTERVALS or len(row) != 4 or any(len(x) > 40 for x in row):
                raise ValueError(f"Invalid record {index} or more than {MAX_INTERVALS} intervals.")
            stamp, *fields = row
            values = tuple(float(value) for value in fields)
            for value in values:
                _require_finite(f"Power on row {index}", value)
                if abs(value) > 1_000_000:
                    raise ValueError("Site file power magnitude exceeds 1,000,000 kW.")
            data.append((datetime.fromisoformat(stamp), *values))
    except (csv.Error, OverflowError) as exc:
        raise ValueError("CSV contains invalid site data.") from exc
    if not data:
        raise ValueError("The site CSV has no intervals.")
    dates, load, solar, requests = zip(*data)
    return EnergyProfiles(dates, timedelta(minutes=minutes), load, solar), requests


def read_upload(data):
    if not 0 < len(data) <= FILE_LIMIT:
        raise ValueError("Use a UTF-8 file up to 64 KB.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeError as exc:
        raise ValueError("File must be UTF-8.") from exc


@dataclass(frozen=True)
class StudioConfig:
    inputs: ExperimentInputs
    site: str | None = None

    def replay(self):
        if self.site is None:
            return run_experiment(self.inputs)
        if self.inputs.scenario != "Imported site profile":
            raise ValueError("The saved experiment must identify its uploaded site profile.")
        profiles, request = site_csv(self.site, self.inputs.interval_minutes)
        if self.inputs.battery is None and any(request):
            raise ValueError("Enable a battery to replay a nonzero uploaded battery schedule.")
        template = OperatingScenario(self.inputs.scenario, profiles, self.inputs.grid_limits,
                                     self.inputs.battery, battery_power_kw=request)
        source = "User-provided CSV; measurement or simulation status is unverified"
        return run_experiment(self.inputs, template=template, input_source=source)

    def payload(self):
        return dict(schema="bess.studio/1", inputs=asdict(self.inputs), site_csv=self.site)

    def save(self):
        return json.dumps(self.payload(), allow_nan=False, ensure_ascii=False, separators=(",", ":"))

    @property
    def identifier(self):
        return sha256(self.save().encode("utf-8")).hexdigest()


def studio_case(inputs, uploaded=None):
    """Build an editable draft from the sidebar and optional site CSV."""
    inputs = inputs or default_inputs()
    if uploaded is None:
        return StudioConfig(inputs)
    return StudioConfig(replace(inputs, scenario="Imported site profile"), uploaded)


def decode_studio(data):
    """Rebuild saved input types without executing a simulation."""
    try:
        record = json.loads(read_upload(data))
        if not isinstance(record, dict) or set(record) != {"schema", "inputs", "site_csv"}:
            raise ValueError("Expected a Studio configuration JSON.")
        if record["schema"] != "bess.studio/1":
            raise ValueError("Unsupported Studio configuration schema.")
        raw = record["inputs"]
        config = StudioConfig(ExperimentInputs(
            **dict(raw, battery=BatterySpec(**raw["battery"]) if raw["battery"] is not None else None,
                   grid_limits=GridLimits(**raw["grid_limits"])),
        ), record["site_csv"])
        if config.site is not None:
            site_csv(config.site, config.inputs.interval_minutes)
        return config
    except (KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("Invalid Studio configuration inputs.") from exc


def load_studio(data):
    """Rebuild input types and validate their replay. Results in uploads are never trusted."""
    config = decode_studio(data)
    return config, config.replay()
