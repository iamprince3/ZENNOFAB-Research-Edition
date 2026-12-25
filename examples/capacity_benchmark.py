"""Verify and evaluate the measured UConn derivative without a network connection."""
import argparse
import json
from pathlib import Path
from time import perf_counter

from bess.health import evaluate_health
from bess.health_data import uconn_checkups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    start = perf_counter()
    with args.archive.open("rb") as handle:
        from bess.health_data import UCONN_BYTES
        rows, provenance = uconn_checkups(handle.read(UCONN_BYTES+1))
    report = evaluate_health(rows)
    print(f"{len(rows)} verified checkups · {perf_counter()-start:.3f} s")
    print(report["selected"], report["test"], report["interval"])
    if args.output:
        args.output.write_text(json.dumps(dict(provenance=provenance,**report),indent=2,allow_nan=False),
                               encoding="utf-8")


if __name__ == "__main__":
    main()
