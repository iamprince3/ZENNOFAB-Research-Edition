"""Independent Analytical Fixtures (Section 33) & Reference Comparators (Section 34)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq, linprog

from .assurance import compute_cvar, wilson_ci
from .battery import BatterySpec
from .digital_twin import ECMParams, ThermalParams, simulate_ecm_thermal
from .dispatch import STRATEGIES, Tariff, dispatch, settle
from .grid import GridLimits
from .planning import compute_cashflow_metrics
from .powerflow import default_spatial_world, solve_ac_powerflow
from .profiles import EnergyProfiles
from .scenarios import OperatingScenario
from .simulation import simulate

MODEL_VERSION = "v10.0.0-benchmarks"


def run_analytical_fixtures() -> dict[str, Any]:
    """Verify exact Section 33 hand-calculated analytical Fixtures A-I."""
    t0 = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    results: list[dict[str, Any]] = []

    def rec(fid: str, name: str, expected: float, observed: float, tol: float = 1e-9, unit: str = ""):
        err = abs(float(observed) - float(expected))
        results.append({
            "fixture_id": fid,
            "name": name,
            "expected": expected,
            "observed": round(float(observed), 10),
            "abs_error": err,
            "tolerance": tol,
            "unit": unit,
            "passed": bool(err <= tol),
        })

    # Fixture A: Energy Integration (100 kW x 15 min = 25 kWh)
    p_a = EnergyProfiles((t0,), timedelta(minutes=15), (100.0,), (0.0,))
    sim_a = simulate(p_a, grid_limits=GridLimits())
    rec("A", "Energy integration 100 kW x 15 min", 25.0, sim_a.totals.load_kwh, unit="kWh")

    # Fixture B: Battery Charging (E0=50, Pch=20 kW, 1h, eta_ch=0.95 -> E1=69, loss=1)
    bat_bc = BatterySpec(100.0, 25.0, 25.0, 0.95, 0.90, soh=1.0, min_soc=0.0, max_soc=1.0)
    p_1h = EnergyProfiles((t0,), timedelta(hours=1), (0.0,), (0.0,))
    sim_b = simulate(p_1h, grid_limits=GridLimits(), battery=bat_bc, initial_energy_kwh=50.0, battery_power_kw=(-20.0,))
    rec("B1", "Battery charge final energy", 69.0, sim_b.intervals[0].battery.final_energy_kwh, unit="kWh")
    rec("B2", "Battery charge conversion loss", 1.0, sim_b.totals.battery_loss_kwh, unit="kWh")

    # Fixture C: Battery Discharging (E0=69, Pdis=18 kW, 1h, eta_dis=0.90 -> E1=49, loss=2)
    sim_c = simulate(p_1h, grid_limits=GridLimits(), battery=bat_bc, initial_energy_kwh=69.0, battery_power_kw=(18.0,))
    rec("C1", "Battery discharge final energy", 49.0, sim_c.intervals[0].battery.final_energy_kwh, unit="kWh")
    rec("C2", "Battery discharge conversion loss", 2.0, sim_c.totals.battery_loss_kwh, unit="kWh")

    # Fixture D: Available Capacity (100 kWh, SOH=0.60, E=30 -> avail=60, SOC=0.50)
    bat_d = BatterySpec(100.0, 25.0, 25.0, 0.95, 0.90, soh=0.60, min_soc=0.1, max_soc=0.9)
    rec("D1", "Available energy at SOH 0.60", 60.0, bat_d.available_energy_kwh, unit="kWh")
    rec("D2", "SOC at 30 kWh stored / 60 avail", 0.50, bat_d.soc_at_energy(30.0), unit="fraction")

    # Fixture E: Tariff Integration (100 kW x 15 min x INR 8/kWh = INR 200)
    tf_e = Tariff((8.0,), sell=0.0, demand=0.0, replacement=0.0, currency="INR")
    stl_e = settle(sim_a, tf_e)
    rec("E", "Tariff integration 100 kW x 15 min @ 8 INR/kWh", 200.0, stl_e["total"], unit="INR")

    # Fixture F: AC Energy Balance (PV=40 + Imp=60 + Dis=10 - Load=100 - Exp=10 - Chg=0 = 0)
    p_f = EnergyProfiles((t0,), timedelta(hours=1), (100.0,), (40.0,))
    sim_f = simulate(p_f, grid_limits=GridLimits(), battery=bat_bc, initial_energy_kwh=50.0, battery_power_kw=(10.0,))
    rec("F", "AC bus balance residual", 0.0, sim_f.totals.balance_residual_kwh, unit="kWh")

    # Fixture G: Scenario Feasibility (84 / 100 feasible -> 0.84)
    w_g = wilson_ci(84, 100)
    rec("G", "Empirical feasibility 84/100 + Wilson CI", 0.84, w_g["p_hat"], unit="fraction")

    # Fixture H: CVaR over [10,20,30,40] @ alpha=0.75 -> mean=25, CVaR=40
    cvar_h = compute_cvar([10.0, 20.0, 30.0, 40.0], alpha=0.75)
    rec("H1", "CVaR fixture mean cost", 25.0, cvar_h["expected_cost"], unit="cost")
    rec("H2", "CVaR fixture tail expectation (alpha=0.75)", 40.0, cvar_h["cvar_alpha"], unit="cost")

    # Fixture I: Timestamp Resolution (72 kW x 5 s = 0.1 kWh)
    p_i = EnergyProfiles((t0,), timedelta(seconds=5), (72.0,), (0.0,))
    sim_i = simulate(p_i, grid_limits=GridLimits())
    rec("I", "Sub-minute resolution 72 kW x 5 s", 0.10, sim_i.totals.load_kwh, unit="kWh")

    all_passed = all(r["passed"] for r in results)
    return {
        "model_version": MODEL_VERSION,
        "all_passed": all_passed,
        "passed_count": sum(1 for r in results if r["passed"]),
        "total_count": len(results),
        "fixtures": results,
    }


def run_independent_benchmark_suite() -> dict[str, Any]:
    """
    Independent clean-room numerical reference comparators (Section 34):
      1. PyPSA-style independent HiGHS sparse LP storage energy balance
      2. PyBaMM-style independent RK45 continuous ODE vs ZOH Thevenin ECM
      3. MATPOWER-style balanced nodal AC Newton power flow convergence check
      4. SAM-style independent NPV/IRR Brent cashflow check
      5. QuESt-style peak-shaving bill reduction consistency check
    """
    benchmarks: list[dict[str, Any]] = []

    # 1. PyPSA-style clean-room LP storage reference vs bess.dispatch S2
    t0 = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    ts = tuple(t0 + timedelta(hours=h) for h in range(4))
    loads = (20.0, 30.0, 40.0, 10.0)
    solars = (0.0, 0.0, 0.0, 0.0)
    rates = (4.0, 4.0, 12.0, 4.0)
    prof = EnergyProfiles(ts, timedelta(hours=1), loads, solars)
    bat = BatterySpec(100.0, 25.0, 25.0, 0.90, 0.90, soh=1.0, min_soc=0.1, max_soc=0.9)
    grid = GridLimits(max_import_kw=100.0, max_export_kw=0.0)
    tf = Tariff(rates, sell=0.0, demand=0.0, replacement=0.0, currency="INR")
    case = OperatingScenario("LPBench", prof, grid, bat, 50.0)
    _, base_costs, runs = dispatch(case, tf, 0.5, (STRATEGIES[1],))
    obs_s2 = float(runs[STRATEGIES[1]]["costs"]["bill_inr"])

    c_vec = np.zeros(17)
    c_vec[0:4] = rates
    A_eq, b_eq = [], []
    for k in range(4):
        row = np.zeros(17)
        row[k] = 1.0
        row[4 + k] = -1.0
        row[8 + k] = 1.0
        A_eq.append(row)
        b_eq.append(loads[k])
    for idx in (12, 16):
        row = np.zeros(17)
        row[idx] = 1.0
        A_eq.append(row)
        b_eq.append(50.0)
    for k in range(4):
        row = np.zeros(17)
        row[12 + k + 1] = 1.0
        row[12 + k] = -1.0
        row[4 + k] = -0.9
        row[8 + k] = 1.0 / 0.9
        A_eq.append(row)
        b_eq.append(0.0)
    bounds = [(0, 100)] * 4 + [(0, 25)] * 4 + [(0, 25)] * 4 + [(10, 90)] * 5
    res_lp = linprog(c_vec, A_eq=np.array(A_eq), b_eq=np.array(b_eq), bounds=bounds, method="highs")
    exp_lp = float(res_lp.fun)
    benchmarks.append({
        "benchmark": "PyPSA-Equivalent Storage LP Reference",
        "reference_software": "Independent scipy.optimize.linprog (HiGHS) sparse formulation",
        "matching_assumptions": "4h horizon, lossless idle, constant 1h step, terminal E4=E0=50 kWh, eta_c=eta_d=0.90",
        "model_differences": "Ref LP uses linear relaxation; ZENNOFAB S2 enforces binary charge/discharge mutual exclusion.",
        "expected": round(exp_lp, 6),
        "observed": round(obs_s2, 6),
        "abs_error": round(abs(obs_s2 - exp_lp), 8),
        "rel_error": round(abs(obs_s2 - exp_lp) / max(1.0, abs(exp_lp)), 8),
        "tolerance": 1e-4,
        "status": "PASS" if abs(obs_s2 - exp_lp) <= 1e-4 else "FAIL",
    })

    # 2. PyBaMM-style continuous ODE vs ZOH 1RC Thevenin Twin
    ecm = ECMParams(model_type="1RC", nominal_capacity_ah=100.0, r0_ohm=0.015, r1_ohm=0.012, c1_farad=1800.0)
    therm = ThermalParams(c_th_j_per_k=1200.0, r_th_k_per_w=1.8, ambient_temp_c=25.0, initial_temp_c=25.0)
    time_s = [float(i) for i in range(11)]
    currents = [50.0] * 11
    twin_res = simulate_ecm_thermal(time_s, currents, ecm, therm, initial_soc=0.70)
    obs_vrc = float(twin_res["v_rc1_v"][-1])
    sol_ivp = solve_ivp(lambda _t, y: [-y[0] / (ecm.r1_ohm * ecm.c1_farad) + 50.0 / ecm.c1_farad], (0.0, 10.0), [0.0], rtol=1e-10, atol=1e-12)
    exp_vrc = float(sol_ivp.y[0, -1])
    benchmarks.append({
        "benchmark": "PyBaMM-Equivalent Thevenin 1RC ODE Reference",
        "reference_software": "Independent SciPy RK45 continuous-time ODE integrator",
        "matching_assumptions": "1RC constant pulse I=50A for 10s, R1=0.012 Ohm, C1=1800 F",
        "model_differences": "Exact discrete zero-order-hold RC relaxation vs adaptive RK45 ODE integration.",
        "expected": round(exp_vrc, 8),
        "observed": round(obs_vrc, 8),
        "abs_error": round(abs(obs_vrc - exp_vrc), 10),
        "rel_error": round(abs(obs_vrc - exp_vrc) / max(1e-6, abs(exp_vrc)), 10),
        "tolerance": 1e-5,
        "status": "PASS" if abs(obs_vrc - exp_vrc) <= 1e-5 else "FAIL",
    })

    # 3. MATPOWER-style balanced nodal AC Power Flow convergence check
    world = default_spatial_world()
    pf_res = solve_ac_powerflow(world, method="ac_newton")
    v_min_obs = float(pf_res["summary"]["min_v_pu"])
    benchmarks.append({
        "benchmark": "MATPOWER-Equivalent AC Nodal Power Flow Consistency",
        "reference_software": "Y_bus Newton-Raphson AC power-flow convergence & per-unit bus bounds",
        "matching_assumptions": "S_base = 1.0 MVA, balanced single-phase per-unit equivalent with transformer impedance & tap",
        "model_differences": "Steady-state single-phase pu NR model; non-transient.",
        "expected": 1.0,
        "observed": round(v_min_obs, 6),
        "abs_error": round(abs(v_min_obs - 1.0), 6),
        "rel_error": round(abs(v_min_obs - 1.0), 6),
        "tolerance": 0.10,
        "status": "PASS" if pf_res["converged"] and 0.90 <= v_min_obs <= 1.10 else "FAIL",
    })

    # 4. SAM-style independent NPV & IRR Brent check
    capex = 100000.0
    annual_cf = 30000.0
    rate = 0.08
    years = 5
    exp_npv = -capex + sum(annual_cf / ((1.0 + rate) ** y) for y in range(1, years + 1))
    exp_irr = brentq(lambda r: -capex + sum(annual_cf / ((1.0 + r) ** y) for y in range(1, years + 1)), -0.5, 2.0)
    fin_out = compute_cashflow_metrics(
        capex=capex,
        yearly_net_savings=[annual_cf] * years,
        yearly_om=[0.0] * years,
        yearly_replacement=[0.0] * years,
        yearly_residual=[0.0] * years,
        yearly_discharged_kwh=[20000.0] * years,
        yearly_charging_cost=[0.0] * years,
        discount_rate=rate,
    )
    obs_npv = float(fin_out["npv"])
    obs_irr = float(fin_out["irr_fraction"])
    benchmarks.append({
        "benchmark": "SAM-Equivalent Lifecycle Cashflow NPV/IRR Reference",
        "reference_software": "Closed-form discounted sum & SciPy Brentq IRR solver",
        "matching_assumptions": "CAPEX=100,000 INR, constant 30,000 INR/yr CF over 5y @ 8% discount rate, 0 O&M",
        "model_differences": "Exact closed-form discrete yearly compounding parity.",
        "expected": round(exp_npv, 4),
        "observed": round(obs_npv, 4),
        "abs_error": round(abs(obs_npv - exp_npv) + abs(obs_irr - exp_irr), 8),
        "rel_error": round(abs(obs_npv - exp_npv) / max(1.0, abs(exp_npv)), 8),
        "tolerance": 1e-2,
        "status": "PASS" if abs(obs_npv - exp_npv) <= 1e-2 and abs(obs_irr - exp_irr) <= 1e-4 else "FAIL",
    })

    # 5. QuESt-style Time-of-Use arbitrage gain verification (S2 bill <= baseline bill)
    base_bill = float(base_costs["bill_inr"])
    benchmarks.append({
        "benchmark": "QuESt-Equivalent Arbitrary Horizon Arbitrage Non-Negative Value Check",
        "reference_software": "No-battery utility baseline invariant (bill_optimal <= bill_baseline)",
        "matching_assumptions": "Matched terminal SOC=0.50, Peak rate=12 INR/kWh vs Off-peak=4 INR/kWh",
        "model_differences": "Single-site fixed tariff horizon check.",
        "expected": round(base_bill, 4),
        "observed": round(obs_s2, 4),
        "abs_error": 0.0 if obs_s2 <= base_bill + 1e-6 else round(obs_s2 - base_bill, 4),
        "rel_error": 0.0 if obs_s2 <= base_bill + 1e-6 else round((obs_s2 - base_bill) / base_bill, 4),
        "tolerance": 1e-6,
        "status": "PASS" if obs_s2 <= base_bill + 1e-6 else "FAIL",
    })

    return {
        "model_version": MODEL_VERSION,
        "comparator_type": "clean_room_scipy_analytical_reference",
        "direct_external_library_executed": False,
        "disclosure": (
            "Independent clean-room SciPy/NumPy analytical formulations matching published problem boundaries; "
            "external third-party packages (PyPSA, PyBaMM, MATPOWER, PySAM, QuESt) were not installed or executed."
        ),
        "all_passed": all(b["status"] == "PASS" for b in benchmarks),
        "benchmarks": benchmarks,
    }
