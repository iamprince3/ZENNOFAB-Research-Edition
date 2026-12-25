# Battery capacity & Digital Twin dataset card

## ZENNO 4.0 Dynamic V-I-T Telemetry Audit · 5 December 2026

Audit of locally cached aging datasets (`uconn-reil.csv.gz`, `DischargeCapacity.xlsx`, `Loadcollectives_Capacity_CC_CV_FEC.mat` + `tum-cycle-files.json`, `cityu.csv`) established that **all locally cached experimental files contain per-cycle / checkup capacity summaries only** (`batch,cell,cycle,label,charge_ah,discharge_ah,...` or FEC/dVdQ/EIS/10s DC-R summaries) and **lack instantaneous sub-second time-domain `(time_s, current_a, voltage_v, temperature_c)` pulse/drive waveforms**.

- **Digital Twin Validation Tier**: Built-in ECM (`Rint`/`1RC`/`2RC`), lumped thermal, causal `CC`/`EKF`/`UKF`, and parameter identification workflows are **simulation-verified** against analytical step relaxation, energy conservation checks, and seeded synthetic V-I-T ground truth (`SYNTHETIC_DIGITAL_TWIN_BENCHMARK`).
- **Real User Telemetry Intake (`battery_telemetry_vit`)**: Engineers can upload chronological measured CSV/XLSX telemetry (`time_s`, `current_a`, `voltage_v`, optional `temperature_c`, optional `soc_truth`) via Data Center / `/api/projects/{id}/datasets/import` to evaluate physical hardware data without altering cached aging cohorts.

## Milestone 14 transfer check

The [UConn–MathWorks second-life LFP campaign](https://digitalcommons.lib.uconn.edu/reil_datasets/3/) publishes metadata and CC BY 4.0 terms for 108 LithiumWerks cells. Its approximately five-day reference checkups, 4–6C first-life charging variants and protocol transition at 80% nominal retention differ from the UConn–ISU–ILCC target and domain. The publisher provides a small RPT note and multi-GB raw archives. This sprint reviewed the record without downloading the raw archives or mapping diagnostics into the existing target. A separate transfer protocol would need to verify disjoint cell identity and throughput coverage. Ridge remains the preferred original-cohort predictor.

Sprint date 4 December 2026. Original measurements and the derived source are stored outside Git. Local research transformations and evaluation code are versioned.

| Evidence | Source and rights | Local observations and disposition |
| --- | --- | --- |
| UConn/ISU/ILCC LFP aging | [UConn dataset](https://digitalcommons.lib.uconn.edu/reil_datasets/1/), [paper DOI 10.1016/j.jpowsour.2024.235813](https://doi.org/10.1016/j.jpowsour.2024.235813), [Lemonergy derivative and manifest](https://lemonergy.com/data/ageing/uconn-reil-2025/), CC BY 4.0 | 7,053,887 compressed bytes, SHA-256 `7ac36f087be7dff51e26fa7a4cc1f0b1c061ab1cf81106421a79c612203609e2`. 30,533,217 decompressed bytes, SHA-256 `5b59a178ff4d72c5fc54735891003c31069a06e81a5f75ff4dd2d931cd7e2b75`. 280,920 rows, 2,855 usable reference capacities, 64 unique cells and 11 cycling protocols. |
| TUM calendar aging | [Naumann data DOI 10.17632/kxh42bfgtj.1](https://data.mendeley.com/datasets/kxh42bfgtj/1), [calendar paper](https://doi.org/10.1016/j.est.2018.01.019), CC BY 4.0 | Downloaded publisher `DischargeCapacity.xlsx`, 18,248 bytes, SHA-256 `c684bdb2adc7314d7cf943b472068694e20425af8f84fbf249d5d7554dc7e3f0` matched. Ah and hours, 17 SOC/temperature test points. Sony/Murata US26650FTC1 LFP. The workbook sheet columns are condition labels. |
| TUM cycle aging | [Naumann data DOI 10.17632/6hgyr25h8d.1](https://data.mendeley.com/datasets/6hgyr25h8d/1), [cycle paper](https://doi.org/10.1016/j.jpowsour.2019.227666), CC BY 4.0 | Downloaded publisher `Loadcollectives_Capacity_CC_CV_FEC.mat`, 2,829 bytes, SHA-256 `0ea77bc678ed504a21df3576c9678e097d1731f01a8cad0788ca07f8c9dab001` matched. 35 rows × two reported 40 °C dynamic load collectives, relative capacity on FEC axis with min/max. No independent cell identities in this artifact. |
| Sandia cycle archive | [Battery Archive](https://www.batteryarchive.org/) and [Sandia repository](https://www.sandia.gov/energystoragesafety/rd-data-repository/) | Reviewed cell identifiers, chemistry and test descriptors. Archive directs users to request complete CSV files. File-level redistribution terms and local file checksums remain unverified. Excluded from training and packaging. |
| CityU capacity fade | [Lin data DOI 10.17632/t222n2r96j.1](https://data.mendeley.com/datasets/t222n2r96j/1), [identified mirror](https://huggingface.co/datasets/bsebench-org/lin-lfp-nmc-soh-rul-2021-raw), CC BY 4.0 | Downloaded one 586,395-byte CSV, SHA-256 `330dc3b5ef93b6d5050028be20e306f1bc8bc03e753e3c8d8e8f33fc164d7471`. 8,821 rows × 9 named LFP/NMC series. The table lacks the UConn RPT clock and inter-RPT exposure, so it is outside the fitted model's input contract. |

## Adopted target and transformations

UConn uses LithiumWerks APR18650M1B graphite/LFP cells rated 1.2 Ah, controlled charge/discharge protocols and 60–100% depth of discharge. Capacity is the low-rate diagnostic discharge, approximately 0.40 A to 2.0 V, integrated from measured current by the derivative publisher. Diagnostics occurred roughly every 3.5 days. The source test campaign targeted 80% retained capacity. Ordinary cycling rows record partial discharges. We use their measured Ah only as prior exposure. We normalize each cell by its own first recorded diagnostic and omit predictions crossing missing ordinal gaps. All 64 cells in the parsed cohort have a measured checkup at or below 80% of their first measured reference capacity. The interface reports the first such checkup and supports right-censoring when a cell's record ends before a crossing. The reported experimental results come from this cohort only.

The app also accepts a UTF-8 CSV with exactly `cell,protocol,ordinal,elapsed_h,capacity_ah,discharged_ah`. The elapsed time is when a capacity diagnostic is complete. Discharged Ah is cumulative cycling throughput. The user is responsible for provenance and test-protocol verification. User uploads and derived outputs stay in the session until exported by the user.

## ZENNO 6.0 Default Spatial Topology & Telemetry Schemas

- `spatial_world` template (`zenno.importer`): Procedural default microgrid world (`Grid Slack`, `Main Transformer`, `Main AC Bus`, `Solar Array`, `BESS Pack`, `Commercial Load`, `EV Station`, decorative road/green space) clearly tagged as synthetic starter geometry (`provenance: "SYNTHETIC ONLY"` when benchmark weather/day profiles are used).
- Custom worlds created or imported by the user persist isolated by `user_id` and `project_id` in SQLite (`spatial_worlds` table).

## ZENNO 8.0 Benchmark Topology Cases & Public Grid Data Audit

- **Analytical 2-Bus Benchmark (`analytical_2bus`, `bess/validation_lab.py`)**: 2 buses (`100 MVA` base), Slack `1.00 pu`, PQ load `0.50 + j0.20 pu`, `z = 0.01 + j0.04 pu`, converged `min_v_pu = 0.99192`.
- **WSCC 3-Generator, 9-Bus System (`wscc_case9`)**: Standard transmission case with 1 Slack + 2 PV generator buses (`1.04`, `1.025`, `1.025 pu`), 3 PQ loads (`3.15 + j1.15 pu` total), and 9 lines/transformers (`min_v_pu = 0.99563`).
- **Baran & Wu 33-Bus Radial Distribution Feeder (`ieee_33bus`, 1989)**: `12.66 kV` / `100 MVA` base radial feeder with `3.715 MW` + `2.300 MVAr` total nominal load across 32 branches (`min_v_pu = 0.91309` at leaf bus).
- **Open Power System Data (OPSD) Governance (`get_public_data_and_battery_validation_audit`)**: Cataloged for offline CSV/XLSX user intake; OPSD processing scripts carry MIT licensing with explicit warning that European demand/price/PV zones do not substitute for Indian commercial MSEDCL tariff schedules and individual zone licenses must be reviewed before commercial redistribution.
