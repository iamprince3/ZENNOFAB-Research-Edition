# ZENNO Authentication & Hosted Operator Setup

ZENNO supports two operator-controlled authentication modes stored in local SQLite (`ZENNO_DB_PATH`, defaulting to `.zenno_data/zenno.sqlite3`):

1. **Local Mode (Offline Default)**
   - Works completely offline with zero external network dependencies.
   - Engineers create or select a local profile (marked as an unverified local profile identity).
   - Sessions use `HttpOnly`, `SameSite=Lax` HMAC-SHA256 signed tokens whose SHA-256 hashes are stored per-user in SQLite (`sessions`), with configurable expiration (`ZENNO_SESSION_TTL_HOURS`, `1..168`, default `24`).
   - All projects, datasets, analyses, reports, and read-only agent audit logs are strictly isolated by `user_id`.

2. **Online Passwordless Email Mode (SMTP OTP + Verification Link)**
   - Safely disabled (`503 Service Unavailable`) until a deployment operator configures outbound SMTP credentials in environment variables before launching `python -m zenno` or `uvicorn`.
   - Never fake or bypass email verification when SMTP is unconfigured.

## Required Environment Variables for Online Mode

| Variable | Required | Default | Description |
|---|---|---|---|
| `ZENNO_SMTP_HOST` | Yes (for online mode) | Unset | Outbound SMTP relay hostname |
| `ZENNO_SMTP_FROM` | Yes (for online mode) | Unset | Verified sender address (`noreply@example.com`) |
| `ZENNO_SMTP_PORT` | No | `587` | SMTP server port (`587` STARTTLS, `465` implicit SSL if wrapped, or internal relay port) |
| `ZENNO_SMTP_USER` | Usually | Unset | SMTP authentication username |
| `ZENNO_SMTP_PASSWORD` | Usually | Unset | SMTP authentication password (never logged, committed, or returned via API) |
| `ZENNO_SMTP_TLS` | No | `1` | Set `0` only for plaintext trusted loopback/internal relays during staging tests |
| `ZENNO_APP_ORIGIN` | Hosted only | `http://127.0.0.1:8000` | Public HTTPS origin embedded in verification links |
| `ZENNO_SECRET_KEY` | Recommended hosted | Auto-generated in `.zenno_data/.zenno_secret` | 32+ byte random secret used to HMAC-sign session cookies and OTP hashes |
| `ZENNO_DB_PATH` | Optional | `.zenno_data/zenno.sqlite3` | SQLite database file path |
| `ZENNO_SESSION_TTL_HOURS` | Optional | `24` | Session lifetime in hours (`1..168`) |

## Hosted Reverse-Proxy Security Checklist

- Bind Uvicorn to loopback (`127.0.0.1`) behind a reverse proxy terminating HTTPS/TLS (`ZENNO_APP_ORIGIN=https://...`).
- Do not claim end-to-end encryption without client-managed cryptographic keys.
- Enforce reverse-proxy body limits (`<= 8 MB`), idle/request timeouts, and rate limits on `/api/auth/online/request` and `/api/auth/online/verify` alongside ZENNO's built-in `MAX_OTP_ATTEMPTS = 5` lockout.
- Never commit `.zenno_data/`, `.env`, credentials, or private keys to version control.

## Role-Based Access Control (RBAC · ZENNO 8.0.0)

- Every persisted user carries a server-side `rbac_role` (`administrator`, `engineer`, `researcher`, `analyst`, or `viewer`; defaults to `administrator` for initial local primary workspaces).
- Read-only `viewer` accounts are blocked server-side (`403 Forbidden`) from modifying projects, datasets, analyses, sites, assets, or Research Studio experiments.
- Only `administrator` accounts may inspect `/api/enterprise/audit` or assign roles via `PATCH /api/enterprise/rbac/role` (non-administrators receive `403 Forbidden`). All RBAC changes append immutable entries to `enterprise_audit_events`.
