"""Bounded ingestion of recorded capacity measurements, separate from engineering simulation."""
from collections import defaultdict
import csv
from dataclasses import asdict, dataclass
import gzip
from hashlib import sha256
from io import StringIO

from math import isfinite
import re

UCONN_URL = "https://lemonergy.com/data/ageing/uconn-reil-2025/cycles.csv.gz"
UCONN_SHA256 = "7ac36f087be7dff51e26fa7a4cc1f0b1c061ab1cf81106421a79c612203609e2"
UCONN_TEXT_SHA256 = "5b59a178ff4d72c5fc54735891003c31069a06e81a5f75ff4dd2d931cd7e2b75"
UCONN_BYTES = 7_053_887
UPLOAD_BYTES = 2_000_000
MAX_ROWS = 12_000
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,47}\Z")
REFERENCE = re.compile(r"^RPT (\d+) .*\[reference capacity\]")


@dataclass(frozen=True)
class Checkup:
    cell: str
    protocol: str
    ordinal: int
    elapsed_h: float
    capacity_ah: float
    discharged_ah: float


FIELDS = tuple(Checkup.__dataclass_fields__)


def _validate(rows):
    cells = defaultdict(list)
    for r in rows:
        if not (TOKEN.fullmatch(r.cell) and TOKEN.fullmatch(r.protocol)):
            raise ValueError("Cell and protocol must be safe, nonempty identifiers.")
        if (not all(isfinite(v) for v in (r.elapsed_h,r.capacity_ah,r.discharged_ah))
                or not 0 <= r.elapsed_h <= 500_000 or not 0 <= r.ordinal <= 100_000
                or not 0 < r.capacity_ah <= 1000 or not 0 <= r.discharged_ah <= 100_000_000):
            raise ValueError("Invalid ordinal, elapsed hours or capacity/throughput in Ah.")
        cells[r.cell].append(r)
    if not cells:
        raise ValueError("Dataset has no capacity measurements.")
    for cell, points in cells.items():
        points.sort(key=lambda r:r.ordinal)
        if points[0].ordinal != 0:
            raise ValueError(f"Cell {cell} needs a first reference measurement with ordinal zero.")
        if any(a.ordinal>=b.ordinal or a.elapsed_h>=b.elapsed_h or a.discharged_ah>b.discharged_ah
               or a.protocol!=b.protocol for a,b in zip(points,points[1:])):
            raise ValueError(f"Duplicate measurements, noncausal chronology or changing protocol for {cell}.")
    return tuple(r for key in sorted(cells) for r in cells[key])


def parse_checkups(payload):
    """Accept a bounded plain UTF-8 table, never executable spreadsheet or model files."""
    if not 0 < len(payload) <= UPLOAD_BYTES:
        raise ValueError("Upload an uncompressed UTF-8 CSV of at most 2 MB.")
    rows = []
    try:
        reader = csv.DictReader(StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("CSV columns must be " + ", ".join(FIELDS))
        for line, item in enumerate(reader,2):
            if len(rows) >= MAX_ROWS or None in item or any(v is None or len(v)>64 for v in item.values()):
                raise ValueError(f"Invalid or oversized record at line {line}.")
            rows.append(Checkup(item["cell"],item["protocol"],int(item["ordinal"]),float(item["elapsed_h"]),
                                float(item["capacity_ah"]),float(item["discharged_ah"])))
    except (csv.Error, UnicodeError, TypeError) as exc:
        raise ValueError("Invalid UTF-8 CSV structure.") from exc
    return _validate(rows)


def export_checkups(rows):
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream,fieldnames=FIELDS,lineterminator="\n")
    writer.writeheader()
    writer.writerows(asdict(r) for r in rows)
    return stream.getvalue().encode("utf-8")


def uconn_checkups(payload):
    """Verify a pinned derivative and keep only measured reference capacity rows."""
    if len(payload) != UCONN_BYTES or sha256(payload).hexdigest() != UCONN_SHA256:
        raise ValueError("Unexpected UConn file size or SHA-256.")
    decoded = gzip.decompress(payload)
    if sha256(decoded).hexdigest() != UCONN_TEXT_SHA256:
        raise ValueError("Unexpected decompressed UConn SHA-256.")
    reader = csv.DictReader(StringIO(decoded.decode("utf-8")))
    throughput = defaultdict(float)
    references = []
    total, measurements, missing, initial = 0,0,0,{}
    for raw in reader:
        total += 1
        cell, label = raw["cell"],raw["label"]
        match = REFERENCE.match(label)
        if not match:
            if not label.startswith("RPT") and raw["discharge_ah"]:
                throughput[cell] += float(raw["discharge_ah"])
            continue
        measurements += 1
        if not all(raw[key] for key in ("start_test_time_s","duration_s","discharge_ah")):
            missing += 1
            continue
        ordinal = int(match.group(1))
        completion = (float(raw["start_test_time_s"])+float(raw["duration_s"]))/3600
        if ordinal==0:
            initial[cell] = completion
        references.append(Checkup(cell,raw["batch"],ordinal,completion,float(raw["discharge_ah"]),throughput[cell]))
    accepted = [Checkup(r.cell,r.protocol,r.ordinal,r.elapsed_h-initial[r.cell],r.capacity_ah,r.discharged_ah)
                for r in references if r.cell in initial]
    return _validate(accepted), dict(raw_rows=total, reference_rows=measurements, missing_references=missing,
        excluded_no_initial=len(references)-len(accepted), compressed_bytes=len(payload), decoded_bytes=len(decoded),
        sha256=UCONN_SHA256, license="CC BY 4.0", source=UCONN_URL)
