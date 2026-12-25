# Local and hosted execution

## ZENNO Workstation · Local Windows (Default Offline Mode)

Use CPython 3.14.7 and Node 24+ on Windows 11 x64. Install pinned dependencies from `requirements-zenno.txt` (alongside `requirements-ml.txt` if setting up fresh) and build the local React bundle (`frontend/dist`) so the workstation runs 100% offline with zero external CDN requests:

```powershell
python -m pip install -r requirements-zenno.txt
cd frontend
npm install
npm run build
cd ..
python -m zenno
```

Or run the single-command launcher:

```powershell
.\launch_zenno.ps1 -Port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Pass `--rebuild` (`.\launch_zenno.ps1 -Rebuild`) after modifying files in `frontend/`.

### Optional ZENNO Configuration & Passwordless SMTP Mode

See [Authentication & Hosted Operator Setup](AUTHENTICATION_SETUP.md) for the complete deployment matrix. By default, ZENNO stores user-isolated projects and SHA-256 session hashes in `.zenno_data/zenno.sqlite3` and enables **Local Profile (Offline — Unverified Local Identity)** while cleanly disabling **Online Passwordless Email Verification** (`503`) until SMTP credentials are supplied:

| Variable | Default | Purpose |
|---|---|---|
| `ZENNO_DB_PATH` | `.zenno_data/zenno.sqlite3` | Custom SQLite database location |
| `ZENNO_SECRET_KEY` | Auto-generated in `.zenno_data/.zenno_secret` | HMAC-SHA256 signing key for cookies and OTP hashes |
| `ZENNO_SESSION_TTL_HOURS` | `24` (range `1..168`) | Session token expiration window |
| *(SQLite UI-configured)* | Disabled (`http://127.0.0.1:11434`) | Opt-in localhost-only LLM adapter (`ollama` / `openai_local`; remote URLs blocked) |
| `ZENNO_SMTP_HOST` | *(unset)* | SMTP server enabling passwordless email OTP/links |
| `ZENNO_SMTP_FROM` | *(unset)* | Verified sender email address |
| `ZENNO_SMTP_PORT` | `587` | SMTP port (`ZENNO_SMTP_TLS=0` disables STARTTLS only when testing plain relay) |
| `ZENNO_SMTP_USER` / `ZENNO_SMTP_PASSWORD` | *(unset)* | SMTP authentication credentials (never logged or exported) |
| `ZENNO_APP_ORIGIN` | `http://127.0.0.1:8000` | Origin used inside generated verification links |

> **Security Note:** Never claim end-to-end encryption without verified client-side key management; hosted deployments require HTTPS/TLS termination at a reverse proxy in front of Uvicorn loopback (`127.0.0.1`).

---

## Legacy Streamlit Interface (Preserved)

Use CPython 3.14.7 on the verified Windows environment. Provision `requirements-ml.txt` for all workspaces, or `requirements-ui.txt` for the engineering workspaces only. During provisioning, stage platform-matched wheels for direct and transitive dependencies. An existing wheelhouse supports offline installation with `python -m pip install --no-index --find-links WHEELHOUSE -r requirements-ml.txt`. No wheelhouse is included.

From the repository root, a connected one-time setup on an authorized machine is:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
```

For offline setup, use the wheelhouse flags above. Use `.\.venv\Scripts\python.exe` in place of `python` if the environment is unactivated.

```powershell
$env:BESS_MODE = "local"
$env:BESS_ONLINE_DATA = "0"
python -m streamlit run app.py
```

Open [the loopback app](http://127.0.0.1:8501). Streamlit binds to loopback and usage telemetry is disabled. Data evaluation works offline using user uploads or a locally downloaded copy of the checksum-pinned UConn derivative. The application reads no arbitrary local filenames and uses no shared upload storage.

## Hosted preparation

After authorization, use a dedicated least-privilege service account or a managed container. Install the same pinned runtime in a clean environment. Keep Streamlit bound to localhost behind a reverse proxy on the same trusted host or container network. Put TLS and authentication at the approved proxy, keep WebSocket forwarding, apply request and concurrent-session limits, and allow access only to authorized users. The repository does not provision or publicly expose a service.

```powershell
$env:BESS_MODE = "hosted"
$env:BESS_ONLINE_DATA = "0"
$env:BESS_BUILD_COMMIT = (git rev-parse HEAD)
python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Use an approved Linux shell's corresponding environment syntax if hosting there and rerun the full suite on that platform. XSRF protection and CORS are enabled in the supplied config. The Streamlit limit is 8 MB, normalized capacity uploads are capped at 2 MB and 12,000 rows, and interactive uncertainty studies are capped at 1,800 draw-intervals. Offline is the default for either mode. Optional `BESS_ONLINE_DATA=1` enables a per-session checkbox and button for the one allowlisted HTTPS artifact. Redirects are refused, the request has a timeout, bytes are bounded, and the input must match the pinned SHA-256. Network errors leave local upload available. Uploaded data, report state and export choices are held in browser-session state.

Hosted readiness refers to configuration and local acceptance checks. Authentication, authorization, TLS termination, rate limits, privacy notices, remote hosting and security review require the deployment operator and separate verification.

## Authenticated operator checklist

1. Check out the approved release tag and record `git rev-parse HEAD`. In a source package without Git metadata, set both `BESS_BUILD_COMMIT` and `BESS_RELEASE_TAG=v5.0.0` using the verified build identity.
2. Require authentication at the approved TLS reverse proxy before forwarding any HTTP or WebSocket path. Use the institution's identity provider and restrict access by authorized group. Protect the backend port with loopback binding or private network isolation.
3. Forward the original host, secure scheme and WebSocket upgrade to Streamlit. Configure the approved application origin and retain Streamlit CORS and XSRF protection. Use encrypted connections from clients to the proxy.
4. Set an 8 MB or smaller proxy body limit and apply request, concurrent session and idle timeouts. Size process memory for several sessions and limit worker count after measuring the target host. Exclude request bodies and uploaded study contents from access logs. Keep `BESS_ONLINE_DATA=0` unless the data retrieval is approved.
5. In authenticated staging, verify anonymous HTTP and WebSocket rejection, authorized login, a bounded upload, independent sessions, the report downloads and a clean shutdown. The sprint exercised the loopback Streamlit hosted configuration. The site's identity integration and proxy checks are operational acceptance steps.

## ZENNO 7.0 & 8.0 Persistence, Backups, RBAC & Offline Guarantees

- **Automatic Pre-Migration SQLite Backup**: Prior to creating 7.0/8.0 schema tables (`agent_workflows`, `agent_runs`, `project_memory`, `llm_settings`, `sites`, `assets`, `research_experiments`, `enterprise_audit_events`), `zenno.db.backup_db_before_migration` captures a timestamped `.bak` copy next to `ZENNO_DB_PATH` inside `.zenno_data/` without mutating historical release data.
- **Role-Based Access Control (RBAC)**: Authenticated users carry a persisted `rbac_role` (`administrator`, `engineer`, `researcher`, `analyst`, `viewer`). Write actions and enterprise audit inspections enforce permissions server-side in `zenno/enterprise.py` and `zenno/api.py`, returning `403 Forbidden` for read-only `viewer` attempts on protected project/enterprise writes and `administrator`-only enforcement on `PATCH /api/enterprise/rbac/role`.
- **Zero External Runtime Calls**: All typography (`@fontsource/*`), KaTeX math styles (`katex`), plotting (`plotly.js-dist-min`), 3D rendering (`three`, `@react-three/fiber`, `@react-three/drei`), graph workflows (`@xyflow/react`), and mathematical optimization (`NumPy`, `SciPy` HiGHS / TRF / Hybr) execute locally with `0` external CDN requests. Optional Local LLM adapters remain disabled by default and allow loopback (`127.0.0.1`, `localhost`, `::1`) endpoints only.

## ZENNOFAB V10 PostgreSQL ORM & Container Templates (`deploy/`)

- **Database Backend Selection**: `zenno/db_models.py` declares 27 portable SQLAlchemy tables using UUID string primary keys and defaults to local SQLite (`sqlite:///.zenno_data/zenno.sqlite3`). Setting `ZENNO_DATABASE_URL` (e.g. `postgresql+psycopg://...`) switches the schema metadata target to PostgreSQL.
- **Deployment Templates**: `deploy/Dockerfile`, `deploy/docker-compose.yml`, `deploy/nginx.conf`, and `deploy/.env.example` provide single-host reverse-proxy container templates.
- **Honest Infrastructure Disclosure**: No live remote cloud cluster, managed PostgreSQL instance, TLS certificate, or SMTP mail relay is provisioned inside this repository; production deployment remains `Blocked` until operator infrastructure is provisioned and independently penetration-tested.
