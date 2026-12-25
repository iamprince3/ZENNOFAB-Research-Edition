# ZENNO V9.0.0 Annual Engineering Stress Test Validation

**Workbook:** `C:\Users\Prince\Downloads\ZENNO_Engineering_Stress_Test.xlsx` (`1,636,156` bytes)  
**SHA-256:** `C1C5CB442E7F4CD3A28E4DA08015C55FEA46BC9B38E97D262E5AE816F6D2BD1A`  
**Verification Date:** 2026-12-08  
**Runtime Environment:** Windows 11 x64, CPU-only Python (`python -m unittest` / FastAPI `TestClient`)

## 1. Workbook Sheet Classification & Ingestion

| Sheet | Detected Classification | Imported Rows | Interval | Timezone | Import Wall Time | Peak Traced Mem |
|---|---|---:|---:|---|---:|---:|
| `Start_Here` | `instruction_sheet` (`reference_only`) | — | — | — | — | — |
| `Annual_Site_A` | `engineering_data` (`site_energy`) | 35,040 | 15 min | `Asia/Kolkata` -> UTC | 34,187.34 ms | 51.44 MiB |
| `Trial_7_Days` | `engineering_data` (`site_energy`) | 672 | 15 min | `Asia/Kolkata` -> UTC | 5,342.86 ms | 7.60 MiB |
| `Site_B_30_Days` | `engineering_data` (`site_energy`) | 2,880 | 15 min | `Asia/Kolkata` -> UTC | 6,597.76 ms | 9.81 MiB |
| `Battery_Replay` | `battery_telemetry` (`battery_telemetry_vit`) | 672 | variable | UTC | 5,134.89 ms | 7.53 MiB |
| `Expected_Checks` | `summary_sheet` (`reference_only`) | — | — | — | — | — |
| `Data_Dictionary` | `data_dictionary` (`reference_only`) | — | — | — | — | — |

`Annual_Site_A` auxiliary channels preserved end-to-end: `wind_kw` (`251,679.5765 kWh`), `import_tariff_inr_per_kwh`, `ambient_temp_c`.

## 2. Independent `openpyxl` Audit vs. ZENNO V9 Engine (`Annual_Site_A` — 35,040 Records)

| Quantity | Expected (`Expected_Checks` / `openpyxl`) | ZENNO V9 Output | Coverage / Status |
|---|---:|---:|---|
| Annual rows processed | 35,040 | 35,040 (`0` excluded, `0` failed) | Exact match |
| Sampling interval | 15 minutes | 15.0 minutes | Exact match |
| Total load energy | 1,821,981.562 kWh | 1,821,981.56225 kWh | `0` unserved load |
| Total solar energy | 514,228.670 kWh | 514,228.66975 kWh | 100% utilized |
| Total wind energy | 251,679.577 kWh | 251,679.5765 kWh | Preserved in canonical payload |
| Peak site demand | 377.302 kW | 377.302 kW | Exact match |
| Grid-only import cost (net of site solar) | INR 10,479,690.00 | INR 10,479,690.00 (`bill_inr = 10,492,260.30` w/ demand INR 13,205.57) | Exact match |
| AC energy balance residual | 0 kWh | 1.5365e-10 kWh (`0` violations) | `VERIFIED_PASS` |

## 3. Full-Year Simulation, Scalable Dispatch & Predictive Benchmarks

- **Annual AC Simulation (`horizon: 35040`)**: `60,721.61 ms`, `336.83 MiB` peak traced memory, `VERIFIED_PASS`.
- **Annual Dispatch (`rolling_horizon`, 96-step decomposed MILP across 35,040 intervals)**: `101,186.07 ms`, `88.57 MiB` peak traced memory, `VERIFIED_PASS` (explicitly labeled as rolling-horizon SOC-continuous decomposition, not full-year global MILP optimality):
  - Baseline (No Battery): `bill_inr = 10,492,260.30`
  - `S1 Rule-based`: `bill_inr = 10,706,543.41`, `net_inr = -214,283.11`, end SOH `99.972416%`
  - `S2 Electricity cost-optimal`: `bill_inr = 10,156,371.69`, `net_inr = +335,888.61`, end SOH `99.951503%`
  - `S3 Degradation-aware`: `bill_inr = 10,156,371.69`, `net_inr = +335,888.61`, end SOH `99.951627%`
- **Causal Walk-Forward Forecasting (24 h horizon on 35,040-row `Annual_Site_A`)**:
  - `load_kw`: `20,553.74 ms`, selected `Random Forest Regressor`, trust state `Supported`
  - `solar_kw`: `14,797.22 ms`, selected `Gradient Boosting Regressor`, trust state `Supported`
  - `wind_kw`: `20,695.86 ms`, selected `Ridge Autoregressive`, trust state `Supported`
- **7-Day Trial Recorded Replay & Sequential AC Power Flow (`Trial_7_Days`, 672 intervals)**:
  - Recorded replay: `feasible = True`, `load_serving_mae_kw = 0.0`, `load_serving_rmse_kw = 0.0`
  - Sequential AC power flow: `1,679.97 ms`, all `672` steps processed with zero 500/convergence crashes.
- **8-Format Annual Export Suite (`analysis_id = anl_42986cc1bc7f41fe8719220b91a1ba82`)**:
  - `json` (`200`, 90,731,259 B), `html` (`200`, 4,768,203 B), `csv` (`200`, 14,009,153 B), `xlsx` (`200`, 1,596,041 B), `docx` (`200`, 204,636 B), `pdf` (`200`, 259,420 B), `pptx` (`200`, 207,092 B), `markdown` (`200`, 127,950 B, contains dataset provenance).
