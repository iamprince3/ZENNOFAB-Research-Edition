"""Independent hand calculations, TUM calendar comparison and held-out INR experiments."""
import argparse
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
import json
from math import isclose
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree
from zipfile import ZipFile

from bess.battery import BatterySpec
from bess.degradation import AgingModelContext, HOURS_PER_YEAR, LinearAgingModel
from bess.dispatch import Tariff, settle
from bess.forecast import Uncertainty
from bess.grid import GridLimits
from bess.profiles import EnergyProfiles
from bess.robust import S4
from bess.robust_experiment import evaluate_robust
from bess.simulation import simulate
from bess.tariffs import msedcl_ht_industry
from examples.india_benchmark import INDIA_ADAPTIVE, india_config

TUM_CALENDAR_SHA = "c684bdb2adc7314d7cf943b472068694e20425af8f84fbf249d5d7554dc7e3f0"


def analytical_india():
    """Quarter-hour example calculated independently at the AC meter."""
    t = datetime(2026,12,4,10,30,tzinfo=timezone.utc)
    step = timedelta(minutes=15)
    p = EnergyProfiles(tuple(t+i*step for i in range(3)),step,(10,8,4),(12,0,10))
    ledger = simulate(p,battery=BatterySpec(10,8,8,.9,.8),initial_energy_kwh=4,
                      battery_power_kw=(-4,2.88,0),grid_limits=GridLimits(8,2))
    result = settle(ledger,Tariff((7,12,7),2,35,18000,"INR"))
    check = dict(bill=result["total"], loss=ledger.totals.battery_loss_kwh,
                 terminal_deviation=ledger.totals.stored_energy_change_kwh,
                 residual=ledger.totals.balance_residual_kwh, export=ledger.totals.grid_export_kwh,
                 curtailment=ledger.totals.curtailed_solar_kwh)
    expected = dict(bill=197.06,loss=.28,terminal_deviation=0,residual=0,export=.5,curtailment=1)
    if not ledger.feasible or any(not isclose(check[k],v,abs_tol=1e-9) for k,v in expected.items()):
        raise AssertionError(f"Independent AC settlement mismatch: {check}")
    single = EnergyProfiles((datetime(2026,12,4,11,tzinfo=timezone.utc),),timedelta(hours=1),(8,),(0,))
    partial = settle(simulate(single),msedcl_ht_industry(single,power_factor=.8,replacement_inr=0))["total"]
    if not isclose(partial,90.39,abs_tol=1e-9):
        raise AssertionError("Independent MSEDCL interval calculation mismatch.")
    return dict(currency="INR",observed=check,expected=expected,msedcl_partial_charge=partial,
                msedcl_expected=90.39)


def tum_calendar(payload):
    """Compare an unfitted calendar hypothesis with one independently measured condition."""
    if len(payload)!=18_248 or sha256(payload).hexdigest()!=TUM_CALENDAR_SHA:
        raise ValueError("Use the checksum-verified TUM DischargeCapacity.xlsx.")
    with ZipFile(BytesIO(payload)) as workbook:
        sheet = ElementTree.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
        strings = ["".join(s.itertext()) for s in
                   ElementTree.fromstring(workbook.read("xl/sharedStrings.xml"))]
    rows = sheet.findall(".//{*}row")
    columns = {c.attrib["r"].removesuffix("2"):strings[int(c.findtext("{*}v"))]
               for c in rows[1] if c.attrib.get("t")=="s"}
    value_column = next(key for key,label in columns.items() if label=="TP_25°C,50%SOC")
    points = []
    for row in rows[2:]:
        idx = row.attrib["r"]
        values = {c.attrib["r"]:c.findtext("{*}v") for c in row}
        h, q = float(values["A"+idx]),float(values[value_column+idx])
        if 0 <= h <= HOURS_PER_YEAR:
            points.append((h,q))
    initial = points[0][1]
    comparisons = []
    for h,q in points[1:]:
        calendar, _ = LinearAgingModel().capacity_fade(AgingModelContext(h,h*.5,0,25))
        comparisons.append((h,q/initial,1-calendar))
    n = len(comparisons)
    return dict(dataset="TUM calendar capacity, 25 °C, 50% storage SOC",sha256=TUM_CALENDAR_SHA,
                compared_points=n, horizon_hours=comparisons[-1][0], initial_capacity_ah=initial,
                measured_final_soh=comparisons[-1][1], predicted_final_soh=comparisons[-1][2],
                empirical_mae_pp=100*sum(abs(q-p) for _,q,p in comparisons)/n,
                persistence_mae_pp=100*sum(abs(q-1) for _,q,_ in comparisons)/n,
                scope="One published condition series. Model kept unfitted. Capacity retention proxy only.")


def studies(count):
    baseline = india_config(count)
    yield "Synthetic INR reference",baseline
    yield "MSEDCL partial import",india_config(count,regulated=True)
    yield "Forecast bias",replace(baseline,uncertainty=replace(baseline.uncertainty,solar_bias=-.2,load_bias=.1))
    yield "High hypothetical cycle wear",replace(baseline,aging=LinearAgingModel(cycle_loss_per_efc=.001))
    yield "60% available capacity",replace(baseline,battery=replace(baseline.battery,soh=.6))
    zero = Uncertainty(count=count,solar_sigma=0,load_sigma=0,aging_sigma=0,temperature_sigma=0)
    yield "Zero forecast error",replace(baseline,uncertainty=zero)


def run_suite(count):
    audit = {}
    full_reference = None
    for label, config in studies(count):
        report,_ = evaluate_robust(config,adaptive=INDIA_ADAPTIVE)
        if full_reference is None:
            full_reference = report
        audit[label] = dict(strategy_summary=report["robust_summary"],
            paired_s4_adaptive=report["paired_vs_adaptive"][S4],
            screened_candidate=report["recommendation"]["validated_candidate"],
            stresses={s["name"]:{policy:dict(feasible=r["feasible"],status=r["status"]) for policy,r in s["results"].items()}
                      for s in report["scenarios"][-3:]})
    return audit,full_reference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calendar",type=Path)
    parser.add_argument("--count",default=100,type=int)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--reference",type=Path)
    args = parser.parse_args()
    start = perf_counter()
    result = analytical_india()
    calendar = None
    if args.calendar:
        with args.calendar.open("rb") as handle:
            calendar = tum_calendar(handle.read(18_249))
    tested,reference = run_suite(args.count)
    verification = dict(analytical=result,tum=calendar,held_out_draws=args.count,studies=tested)
    if args.output:
        args.output.write_text(json.dumps(verification,allow_nan=False,indent=2),encoding="utf-8")
    if args.reference:
        args.reference.write_text(json.dumps(reference,allow_nan=False,indent=2),encoding="utf-8")
    print(f"Completed in {perf_counter()-start:.3f} s",flush=True)
    print(result,calendar,flush=True)
    for label, values in tested.items():
        print(label,{k:(v["feasible"],v["cost"]["mean"] if v["cost"] else None)
                    for k,v in values["strategy_summary"].items()},flush=True)
        print("Paired",values["paired_s4_adaptive"],flush=True)


if __name__=="__main__":
    main()
