# ZENNOFAB Known Issues, Excluded Scopes & Open Blockers

This ledger reports all known constraints honestly without artificial readiness inflation.

| Item | Status | Classification | Impact & Mitigation |
|---|---|---|---|
| **Hosted SMTP Email Service** | `Blocked (No Host Secret)` | External infra | Passwordless email OTP returns `503` until `ZENNO_SMTP_HOST` and credentials are provisioned; Local Profile SQLite auth works offline. |
| **Managed PostgreSQL Cluster** | `Blocked (No Host DB)` | External infra | `zenno/db_models.py` supports `ZENNO_DATABASE_URL`, and `deploy/docker-compose.yml` provides Postgres templates, while runtime persistence defaults to SQLite. |
| **Formal Security Pen-Test** | `Partially Verified` | Assurance gap | Unit tests verify tenant isolation, RBAC write checks, traversal blocks, and formula escaping; external third-party pen-test remains unscheduled. |
| **Trademark Availability** | `Not Checked` | Legal | Original geometric SVG mark created for ZENNOFAB; formal trademark search is required before commercial registration. |
| **Annual >168-Step MILP Optimality** | `Disclosed Approximation` | Algorithmic bound | Full-year (`35,040` interval) optimizations chain `96`-step rolling-horizon MILP subproblems to maintain tractability on CPU hardware. |
| **Cell-to-Pack Degradation Transfer** | `Out of Scope` | Scientific limit | `bess/health.py` UConn cell ML models are strictly gated away from claiming pack-level field warranty life (`MODEL_LIMITATIONS.md`). |
| **React Compiler Lint / Rolldown Note** | `Informational Warning` | Build toolchain | Vite production bundle logs an upstream `use no memo` directive notice in `react-compiler-runtime` (zero functional build failure). |
| **External Simulators (PyPSA/PyBaMM/MATLAB)** | `Unavailable (Clean-Room Only)` | Minimal-deps rule | Per `AGENTS.md`, heavy external simulators are unapproved; Section 34 comparators execute independent clean-room SciPy/NumPy formulations (`direct_external_library_executed=False`). |
| **Brand Reference Image Verification** | `Vector Spec Applied` | Audit note | Official Z-ribbon SVG (`ZennofabLogo.tsx`) matches supplied vector paths and light/dark palettes via PNG visual check; binary image attachment was not present in prompt context. |
| **Live BMS / Inverter Control** | `Not Implemented` | Architecture boundary | Platform is strictly computational research & decision support (`AGENTS.md`). |
