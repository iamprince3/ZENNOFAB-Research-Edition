# ZENNOFAB Security Verification & Controls Ledger

Aligned conceptually with **OWASP ASVS / File Upload Security guidance** and **NIST AI RMF** framing for untrusted data ingestion. **ZENNOFAB makes no false claim of formal OWASP certification or third-party penetration testing.**

## 1. Verified Security Controls Implemented

| Control Area | Implementation | Status |
|---|---|---|
| **Session Tokens & Passwordless Auth** | HMAC-SHA256 signed `httponly` cookies (`SameSite=lax`), SHA-256 hashed OTP tokens with TTL bounds (`1..168 h`), `8/hr` email OTP rate limit, clean `503` disablement of Online Email when SMTP absent, and `403` offline local-auth rejection when `ZENNO_PUBLIC_MODE=1` or `BESS_MODE=hosted` (`zenno/auth.py`). | Implemented & Tested |
| **Tenant & Project Ownership Scoping** | Every project, dataset, analysis, snapshot, peer review, report, world, and enterprise resource enforces server-side `user_id` ownership lookup on SQLite/ORM queries. | Implemented & Tested |
| **Role-Based Access Control (RBAC)** | Server-side write gates across `administrator`, `engineer`, `researcher`, `analyst`, and read-only `viewer` (`403 Forbidden` on unauthorized mutations; admin-only role patch). | Implemented & Tested |
| **Untrusted Upload Sanitization** | CSV/XLSX formula-prefix neutralization, XLSX macro-enabled/oversized archive bounds, explicit dataset type checks, and missing-data rejection without silent zero-fill (`zenno/importer.py`). | Implemented & Tested |
| **Path Traversal & Static File Isolation** | Loopback FastAPI SPA/static delivery and ZIP download path normalization reject directory escape (`404` / `400`). | Implemented & Tested |
| **Secret-Free Feedback & Diagnostics** | `POST /api/feedback` strictly stores sanitized route, edition, and optional user-agent only upon explicit user consent checkbox; tokens and cookies are never stored. | Implemented & Tested |
| **Local LLM Network Restriction** | Optional AI connector is disabled by default and blocks non-loopback targets (`127.0.0.1`, `localhost`, `::1` allowed only). | Implemented & Tested |
| **XSS & KaTeX Formula Isolation** | React escapes user strings by default; KaTeX runs with `trust: false` and `strict: "warn"` (`frontend/src/components/MathFormula.tsx`). | Implemented & Tested |

## 2. Open Security Verification Items (Pending Production Hosting)

- **External Penetration Test & Dependency Audit Sign-off**: Not yet performed by an independent security assessor.
- **TLS Termination & PostgreSQL Secret Injection**: `deploy/nginx.conf` and `deploy/docker-compose.yml` are ready templates; production certificates, DNS, and secrets management must be supplied by the deployment operator.
