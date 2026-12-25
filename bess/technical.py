"""Portable research evidence from the same records used by the application."""

from csv import writer
from dataclasses import asdict
from hashlib import sha256
from html import escape
from io import StringIO
import json
from math import isclose

from .dispatch import TOL, settle, time_tariff
from .experiment import ASSUMPTIONS, DIAGNOSTIC, WITHHELD, comparison_deltas
from .finance import money, synthetic_prices
from .reporting import _quantity_table, _table, case_summary, experiment_parameters, interval_rows, render_csv
from .tariffs import HT_SCOPE, ORDER
from .version import VERSION

EQUATIONS = (
    "Energy (kWh) = average power (kW) × interval duration (h).",
    "Available capacity = nominal capacity × SOH. SOC = stored energy ÷ available capacity.",
    "Stored energy change = AC charge × charge efficiency − AC discharge ÷ discharge efficiency.",
    "Window settlement = Σ(import energy × import rate) − export credit + window demand charge.",
)
RISK_EQUATION = "Empirical feasibility = feasible draws ÷ attempted draws. CVaR is the average upper cost tail."
STUDIO_LIMIT = "Hypothetical INR study-window settlement. No taxes, capital recovery or wear charges in the Studio."
STUDY_REPLAY = {
    1: "In Uncertainty and Stress Testing, upload this JSON and replay the uncertainty experiment.",
    2: "In Adaptive Decision Laboratory, upload this JSON and replay the adaptive experiment.",
    3: "In Robust Optimization Laboratory, upload this JSON and replay the robust experiment.",
}


def technical_json(record):
    return json.dumps(record, ensure_ascii=False, allow_nan=False, indent=2)


def site_record(config, experiment, *, prices=None):
    """Use the same quantities and AC settlement as the site's engineering labs."""
    prices = prices or synthetic_prices("INR")
    tariff = time_tariff(experiment.scenario.profiles, prices.off_peak, prices.peak, 11, 13, prices.export,
                         prices.demand, prices.replacement, currency="INR")
    cases = {}
    for name, result, performance in (("No battery", experiment.baseline, experiment.baseline_performance),
                                      ("Prescribed battery", experiment.scheduled, experiment.scheduled_performance)):
        cases[name] = dict(feasible=result.feasible, settlement=settle(result, tariff) if result.feasible else None,
                           engineering=[asdict(item) for item in case_summary(result, performance)],
                           intervals=interval_rows(experiment, result))
    baseline, scheduled = (case["settlement"] for case in cases.values())
    matched = isclose(experiment.scheduled.totals.stored_energy_change_kwh, 0, abs_tol=TOL)
    return dict(version=VERSION, experiment_id=config.identifier, currency="INR", data_source=experiment.source,
                tariff_scope=STUDIO_LIMIT, tariff=dict(asdict(tariff), off_peak=prices.off_peak, peak=prices.peak,
                    peak_start_utc=11, peak_end_utc=13),
                configuration=config.payload(),
                parameters=[asdict(item) for item in experiment_parameters(experiment)], cases=cases,
                comparison=comparison_deltas(experiment), matched_storage=matched,
                scheduled_minus_baseline_inr=scheduled["total"] - baseline["total"] if matched and scheduled and baseline else None,
                assumptions=ASSUMPTIONS, limitations=experiment.limitations[:2],
                reproduce="Download the separate Studio configuration JSON and replay it under Configure.")


def _page(title, intro, content):
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>""" + escape(title) + """</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#F7F7F2;color:#172923;font:15px/1.55 system-ui,sans-serif}
header{background:#172923;color:white;padding:1.2rem max(1.25rem,calc((100vw - 65rem)/2));border-bottom:4px solid #047857}
header p{margin:.2rem 0;font-size:.85rem}h1{margin:.35rem 0;font-size:2rem;line-height:1.1}h2{font-size:1.3rem;margin-top:1.5rem}
main{max-width:67rem;margin:auto;padding:1rem 1.25rem 2rem}.scroll{overflow:auto}
table{border-collapse:collapse;text-align:left;width:100%;background:white}th,td{padding:.38rem .5rem;border-bottom:1px solid #dbe6dd}
th{background:#edf4ee}figure{background:#fff;border:1px solid #dbe6dd;border-radius:8px;margin:1rem 0;padding:.6rem}
svg{display:block;width:100%;height:auto}figcaption{margin-top:.5rem;font-size:.85rem}.intro{overflow-wrap:anywhere}
code,pre{white-space:pre-wrap;overflow-wrap:anywhere}li{margin:.18rem 0}h2{break-after:avoid}
@media print{@page{size:A4;margin:13mm}body{background:white;font-size:10pt}header{padding:4mm;color:#172923;background:white}
main{padding:3mm 0}.scroll{overflow:visible}figure,tr{break-inside:avoid}table{font-size:9pt}thead{display:table-header-group}
*{print-color-adjust:exact;-webkit-print-color-adjust:exact}details{display:none}h2{margin-top:1rem}}
</style><body><header><p>BESS DECISION RELIABILITY ENGINE · TECHNICAL EVIDENCE</p><h1>""" + escape(title) + (
        '</h1></header><main><p class="intro">' + escape(intro) + "</p>" + content + "</main></body></html>\n"
    )


def _bullets(title, values):
    return f"<h2>{escape(title)}</h2><ul>" + "".join(f"<li>{escape(value)}</li>" for value in values) + "</ul>"


def _power_figure(intervals, minutes):
    """Draw a compact offline chart of interval-average meter and battery powers."""
    series = (("Load", "#172923", [r["load_kw"] for r in intervals]),
              ("Available solar", "#047857", [r["solar_kw"] for r in intervals]),
              ("Grid import", "#466d9b", [r["grid_import_kwh"] * 60 / minutes for r in intervals]),
              ("Grid export", "#684689", [-r["grid_export_kwh"] * 60 / minutes for r in intervals]),
              ("Battery request", "#a45100", [r["battery_request_kw"] for r in intervals]))
    low = min(0, *(min(values) for _, _, values in series))
    high = max(1, *(max(values) for _, _, values in series))
    offset = lambda y: 157 - 136 * (y - low) / (high - low)
    width = 540 / len(intervals)
    paths = []
    for _, color, values in series:
        points = " ".join(f"{x:.2f},{offset(y):.2f}" for i, y in enumerate(values)
                          for x in (54 + i * width, 54 + (i + 1) * width))
        paths.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2"/>')
    axis = "".join(f'<text x="48" y="{offset(y):.2f}" text-anchor="end">{y:.3g}</text>'
                   for y in sorted({low, 0, high}))
    labels = " · ".join(f'<span style="color:{color}">{name}</span>' for name, color, _ in series)
    return ('<figure><svg viewBox="0 0 620 187" role="img" aria-label="Interval average AC power in kW">'
            f'<g font-family="sans-serif" font-size="11" fill="#172923">{axis}'
            '<text x="7" y="13">kW</text><text x="300" y="178">Ordered intervals (UTC)</text></g>'
            f'<line x1="54" y1="{offset(0)}" x2="594" y2="{offset(0)}" stroke="#abb9af"/>'
            + "".join(paths) + "</svg><figcaption>" + labels + "</figcaption></figure>")


def site_html(record, experiment):
    cases = record["cases"]
    delta = record["scheduled_minus_baseline_inr"]
    note = f"Prescribed battery minus no battery · {money(delta)}" if delta is not None else (
        "Financial difference withheld. Both ledgers must be feasible and stored energy must match across the scheduled window.")
    content = "<h2>Settlement and engineering results</h2>" + _table(
        ("Case","Feasible","Import","Export credit","Demand","Study-window total"),
        ((name, case["feasible"], *(money(case["settlement"][key]) if case["settlement"] else "Unavailable"
           for key in ("import_cost", "export_credit", "demand_cost", "total"))) for name, case in cases.items()))
    content += "<p>" + escape(note) + "</p>"
    if not experiment.comparable:
        content += "<p>" + escape(WITHHELD + " " + DIAGNOSTIC) + "</p>"
    content += _power_figure(cases["Prescribed battery"]["intervals"], experiment.inputs.interval_minutes)
    content += "<h2>Applied parameters</h2>" + _quantity_table(experiment_parameters(experiment))
    original = {item["key"]:item["value"] for item in cases["No battery"]["engineering"]}
    def format_quantity(value):
        return f"{value:.8g}" if isinstance(value, float) else value

    content += "<h2>Comparative engineering results</h2>" + _table(
        ("Quantity", "No battery", "Prescribed battery", "Unit"),
        ((item["label"], format_quantity(original.get(item["key"])), format_quantity(item["value"]), item["unit"])
         for item in cases["Prescribed battery"]["engineering"]))
    tariff = record["tariff"]
    provenance = (
        experiment.source, STUDIO_LIMIT, f"Import {money(tariff['off_peak'])} off-peak and {money(tariff['peak'])} "
        f"at 11:00–13:00 UTC per kWh. Export {money(tariff['sell'])}/kWh. Window demand {money(tariff['demand'])}/kW.",
    )
    content += _bullets("Data and tariff provenance", provenance)
    content += _bullets("Equations and limits", (*EQUATIONS, *record["assumptions"], *record["limitations"]))
    content += _bullets("Reproduce this experiment", (record["reproduce"], "The CSV and JSON contain the interval results."))
    return _page("Site experiment", f"{experiment.inputs.scenario} · Build {VERSION} · {record['experiment_id']}", content)


def site_csv_report(record, experiment):
    output = StringIO(render_csv(experiment))
    output.seek(0, 2)
    rows = writer(output, lineterminator="\n")
    for name in ("experiment_id", "currency", "tariff_scope", "reproduce"):
        rows.writerow(("metadata", "", "", "", name, record[name], ""))
    for key, unit in (("off_peak","INR/kWh"), ("peak","INR/kWh"), ("sell","INR/kWh"), ("demand","INR/kW"),
                      ("peak_start_utc","UTC hour"), ("peak_end_utc","UTC hour")):
        rows.writerow(("tariff", "", "", "", key, record["tariff"][key], unit))
    rows.writerow(("financial", "Scheduled minus baseline", "", "", "settlement_difference",
                   record["scheduled_minus_baseline_inr"], "INR"))
    for case, item in record["cases"].items():
        for key, value in (item["settlement"] or {}).items():
            if key in ("import_cost", "export_credit", "demand_cost", "total"):
                rows.writerow(("financial", case, "", "", key, value, "INR"))
    return output.getvalue()


def decision_metrics(report):
    """Normalize the display fields while keeping each strategy's reported denominators."""
    if report.get("schema") == 3:
        scores = report["robust_summary"]
    elif report.get("schema") == 2:
        scores = report["summary"]["strategies"]
    elif report.get("schema") == 1:
        scores = report["summary"]
    else:
        unit = report["currency"].lower()
        return [dict(strategy=name, feasible=int(bool(item["costs"])), attempted=1,
                     priced=int(bool(item["costs"])), mean=(item["costs"] or {}).get(f"bill_{unit}"),
                     cvar=None, var=None) for name, item in (("No battery", report["baseline"]), *report["strategies"].items())]
    rows = []
    for name, score in scores.items():
        cost = score.get("cost", score.get("conditional_cost")) or {}
        rows.append(dict(strategy=name, feasible=score["feasible"], attempted=score["attempted"],
                         priced=cost.get("n", 0), mean=cost.get("mean"), cvar=cost.get("cvar"), var=cost.get("var")))
    return rows


def _decision_inputs(report):
    return report.get("config") or {key: report[key] for key in (
        "battery", "grid", "tariff", "initial_energy_kwh", "terminal_soc", "interval_hours", "aging_parameters")}


def decision_csv(report):
    """Keep amounts numeric with explicit currency and comparison denominators."""
    output = StringIO(newline="")
    rows = writer(output, lineterminator="\n")
    rows.writerow(("section", "strategy", "quantity", "value", "unit"))
    rows.writerow(("metadata", "", "version", report["version"], ""))
    rows.writerow(("metadata", "", "source", report["source"], ""))
    rows.writerow(("metadata", "", "billing_scope", report.get("billing_scope"), ""))
    rows.writerow(("metadata", "", "configuration_json", technical_json(_decision_inputs(report)), ""))
    for entry in decision_metrics(report):
        name = entry.pop("strategy")
        for key, value in entry.items():
            rows.writerow(("strategy", name, key, value, report["currency"] if key in ("mean", "var", "cvar") else "count"))
    for name, pair in report.get("paired_vs_adaptive", {}).items():
        rows.writerow(("paired_vs_adaptive", name, "common", pair["common"], "count"))
        for key in ("mean", "var", "cvar"):
            rows.writerow(("paired_vs_adaptive", name, key, (pair["cost_delta"] or {}).get(key), report["currency"]))
    return output.getvalue()


def decision_html(title, report):
    """Print feasibility and conditional financial metrics for the current in-session result."""
    currency = report["currency"]
    scores = decision_metrics(report)
    scenario = report.get("config", {}).get("scenario") or report["scenario"]
    schema = report.get("schema")
    scope = report.get("billing_scope") or (
        HT_SCOPE if report.get("config", {}).get("tariff_kind") == "MSEDCL HT I(A)" else "Hypothetical study-window settlement")
    source = report.get("tariff_source") or (ORDER if scope == HT_SCOPE else "User-configured synthetic rates")
    identifier = sha256(technical_json(report).encode("utf-8")).hexdigest()
    metrics = _table(("Strategy","Feasible","Priced",f"Conditional mean ({currency})","VaR","CVaR"),
                     ((r["strategy"], f"{r['feasible']}/{r['attempted']}", r["priced"], money(r["mean"],currency),
                       money(r["var"],currency), money(r["cvar"],currency)) for r in scores))
    # Numeric width and escaped strategy labels keep embedded graphics self-contained and safe.
    bars = "".join('<li>' + escape(r["strategy"]) + ' '
                   f'<meter min="0" max="{r["attempted"]}" value="{r["feasible"]}"></meter> '
                   f'{r["feasible"]}/{r["attempted"]}</li>' for r in scores)
    content = "<h2>Strategy comparison</h2>" + metrics + "<h2>Feasible outcomes</h2><ul>" + bars + "</ul>"
    if schema == 3:
        content += "<h2>Reliability screen</h2>" + _table(("Selection target", "Pilot candidate", "Held-out candidate"),
            [(f"{report['selection']['min_feasibility']:.0%}", report["recommendation"]["pilot_candidate"],
              report["recommendation"]["validated_candidate"])])
        content += "<h2>Paired cost against adaptive dispatch</h2>" + _table(
            ("Strategy", "Common priced draws", "Mean difference", "Upper-tail mean difference"),
            ((name, row["common"], money((row["cost_delta"] or {}).get("mean"),currency),
              money((row["cost_delta"] or {}).get("cvar"),currency)) for name,row in report["paired_vs_adaptive"].items()))
    if schema in STUDY_REPLAY:
        content += "<h2>Named disturbances</h2>" + _table(("Case","Feasible strategies","Attempted strategies"),
            ((r["name"], sum(x["feasible"] for x in r["results"].values()), len(r["results"]))
              for r in report["scenarios"] if r["name"].startswith("Stress")))
    content += _bullets("Model, assumptions and limitations", (report["source"], scope, source,
        "Modeled battery wear follows the recorded hypothetical coefficients. Full utility bills and field reliability require site evidence.",
        "Conditional prices describe feasible cases. Compare money across strategies on common priced draws."))
    content += _bullets("Equations", (*EQUATIONS, RISK_EQUATION))
    parameters = _decision_inputs(report)
    content += "<h2>Applied inputs</h2><details><summary>Show complete parameter values</summary><pre>" + (
        escape(technical_json(parameters)) + "</pre></details>")
    instructions = STUDY_REPLAY.get(schema, "Use the saved scenario, parameters, rates and strategy list in Economic Optimization Laboratory.")
    content += _bullets("Reproduce this study", (instructions, "JSON retains applied inputs and detailed results."))
    return _page(title, f"{scenario} · {currency} · Build {report['version']} · {identifier}", content)
