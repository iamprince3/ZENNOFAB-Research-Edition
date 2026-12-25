# ZENNOFAB V10 Academic Beta Testing Guide

1. **Scope:** Software-only virtual research & computational BESS evaluation (`BASIC -> ADVANCED -> ULTRA -> PRO -> PRO MAX`). Zero connection to live hardware, inverters, BMS controllers, or SCADA networks.
2. **Invite-Only Online Deployment:**
   - Provision TLS certificates (`deploy/certs/fullchain.pem`, `privkey.pem`), populate `deploy/.env` with `ZENNO_ALLOW_LOCAL_AUTH=false`, PostgreSQL DSN, and SMTP credentials, then run `docker compose -f deploy/docker-compose.yml up -d`.
   - Online authentication requires SMTP verification codes / magic links; unauthenticated public guest sessions are rejected cleanly (`401`).
3. **Recommended Evaluation Protocol for Testers:**
   - **Step 1:** Create an isolated project (`New Project`) and configure nominal `kWh`, AC `kW`, efficiencies, SOH denominator, and SOC window.
   - **Step 2:** Upload `site_energy` or `battery_telemetry_vit` `.csv` / `.xlsx` telemetry in **Data Center**; inspect the 4-state quality taxonomy chips and Rows Viewer.
   - **Step 3:** Run **AC Energy Ledger Simulation** (`Simulation`) and **Economic Dispatch** (`Optimization`). Check `balance_residual_kwh < 1e-9` and matched terminal SOC.
   - **Step 4:** Open **Decision Assurance & Multi-Model Disagreement** and the **4-Arm Data Quality Research Experiment (`A/B/C/D`)** in `Optimization` / `Research & Benchmarks` (`PRO MAX`).
   - **Step 5:** Inspect **Model Studio** KaTeX equations across Guided & Expert depths and export frozen audit deliverables (`PDF`, `XLSX`, `DOCX`, `PPTX`, `JSON`).
4. **Known Constraints:** See [research/SCIENTIFIC_LIMITATIONS.md](../research/SCIENTIFIC_LIMITATIONS.md). Report observations with run `snapshot_hash` attached.
