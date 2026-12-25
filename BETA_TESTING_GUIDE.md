# ZENNOFAB Beta Testing Guide

Welcome to the ZENNOFAB (`v10.0.0`) evaluation build. Thank you for testing the Decision Assurance and Energy Engineering platform cleanly and reporting edge cases.

## 1. Starting the Local Workstation
```powershell
python -m zenno
```
Open `http://127.0.0.1:8000` in Chrome/Edge. On the sign-in screen, use **Local Profile (Offline Mode)** or configure SMTP variables if testing passwordless email delivery.

## 2. Recommended 8-Step Evaluation Flow
1. **Create or Select a Project** (`Projects` or Command Center header): Set nameplate `nominal_energy_kwh`, `max_charge_kw`, `max_discharge_kw`, efficiencies, and `SOH`.
2. **Import Site Telemetry** (`Data Center`): Upload a CSV/XLSX/JSON `site_energy` file or load one of the explicit demonstration datasets. Notice `0` silent fabrication on empty projects.
3. **Validate Data Quality** (`Data Center` + `Model Applicability Badge`): Confirm completeness, missing/duplicate flags, and SI `kW`/`kWh` UTC cadence.
4. **Inspect Formulas** (`Research` -> `Model Studio (KaTeX)` or `Evidence, Academy & Review`): Review mathematical equations, primary DOI citations, and Academy lessons.
5. **Run AC Ledger Simulation** (`Simulation`): Verify feasibility and `sum(|Residual_t| * dt) = 0`.
6. **Optimize MILP Dispatch** (`Optimization`): Compare `S1` rule-based vs `S2`/`S3` HiGHS MILP (`<=168` steps monolithic, `>168` rolling horizon).
7. **Evaluate Decision Assurance** (`Optimization` -> `Decision Assurance` & `Research` -> `4-Arm Experiment`): Inspect empirical feasibility Wilson 95% CI, CVaR tail cost, and Multi-Model disagreement.
8. **Inspect Snapshot Timeline, Debug & Export** (`Reports` -> `Timeline & Math Debugger` & `Deliverables Studio`): Debug equation variables, test `Restore Config`, post a `Peer Review` note, and download `PDF` / `XLSX` / `DOCX` / `PPTX`.

## 3. Reporting Bugs or Mathematical Questions
Click **Feedback** in the top navigation bar (Section 12 modal). Include the Run ID (`ana_...`) if investigating an optimization or simulation discrepancy. Diagnostic attachment is opt-in only and excludes secrets/cookies.

## 4. Known Unfinished / Out-of-Scope Features
- Live SCADA/BMS hardware connection (permanently out of scope).
- Hosted multi-user SMTP / cloud PostgreSQL instance (operator infrastructure required; templates under `deploy/`).
- Automated optical PDF chart inspection in headless tests without telemetry.
