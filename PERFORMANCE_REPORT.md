# ZENNOFAB Performance & Resource Measurement Report

All measurements below were collected directly on the target Windows 11 x64 CPU workstation (`CPython 3.14.7`, `SciPy 1.18.1`, `Node v24.20.0`) after final code edits. Zero GPU training or external cloud workers were used.

## 1. Server, Frontend Bundle & Memory Footprint

| Metric | Measured Value | Source |
|---|---:|---|
| FastAPI + SQLite Cold Startup (`python -m zenno`) | `4090.85 ms` (`4.09 s`) | `run_v10_audit_browser.py` (`task-3812`) |
| Initial Chrome Page Ready (`127.0.0.1`) | `1315.76 ms` (`1.32 s`) | `run_v10_audit_browser.py` (`task-3812`) |
| Uvicorn Server Working Set Memory (post-E2E) | `272.34 MiB` | Win32 `GetProcessMemoryInfo` (`task-3812`) |
| Vite Production Bundle Build (`3,255` modules) | `1.98 s` (`tsc -b && vite build`) | `task-3808` |
| Initial Entry JS Bundle (`index-*.js`) | `100.84 kB` (`26.97 kB` gzip) | `task-3808` |
| Initial CSS Bundle (`index-*.css`) | `148.65 kB` (`50.17 kB` gzip) | `task-3808` |
| Lazy Vendor Chunks | `plotly-engine` `4,636.90 kB` (`1,425.11 kB` gzip), `spatial-3d-vendor` `933.31 kB` (`246.76 kB` gzip), `ModelStudioPanel` (KaTeX) `271.10 kB` (`82.07 kB` gzip) | `task-3808` |

## 2. Backend API Computational Latencies (`task-3789`, 168-Hour Dataset)

| Endpoint / Operation | Measured Time |
|---|---:|
| Dataset CSV Import (`168` rows, validation + SHA-256 + persistence) | `38.51 ms` |
| Deterministic AC Site Simulation (`168` intervals) | `192.95 ms` |
| HiGHS MILP Economic Dispatch (`168` intervals, S1/S2/S3 + verification) | `859.69 ms` |
| Decision Assurance Evaluation (`20` scenarios x `24` intervals, Wilson CI + CVaR + Multi-Model) | `2278.65 ms` |
| V10 Parametric Stress Suite (`1,050` cases) | `194.75 ms` |

## 3. Large-Dataset Scaling Reference (35,040 Annual Rows)

Recorded in `ZENNO_V9_ANNUAL_DATASET_VALIDATION.md` (CPU loopback execution):
- Annual (`35,040` interval) simulation: `60.72 s` (`VERIFIED_PASS`, balance residual `1.536e-10 kWh`).
- Annual (`35,040` interval) `96`-step rolling-horizon dispatch: `101.19 s` (`88.57 MiB` traced peak memory, `VERIFIED_PASS`).
