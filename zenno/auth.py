"""Authentication, local profile mode, optional SMTP passwordless login, and session security."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import smtplib
from typing import Optional

from . import db

EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
OTP_EXPIRY_MINUTES = 10
MAX_OTP_ATTEMPTS = 5
SESSION_COOKIE_NAME = "zenno_session"


def _secret_key() -> bytes:
    env_secret = os.environ.get("ZENNO_SECRET_KEY", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    secret_file = db.get_db_path().parent / ".zenno_secret"
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    if secret_file.is_file():
        return secret_file.read_text(encoding="utf-8").strip().encode("utf-8")
    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    try:
        os.chmod(secret_file, 0o600)
    except OSError:
        pass
    return generated.encode("utf-8")


def _session_ttl_hours() -> int:
    raw = os.environ.get("ZENNO_SESSION_TTL_HOURS", "24").strip()
    try:
        hours = int(raw)
        return max(1, min(168, hours))
    except ValueError:
        return 24


def _sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _hash_challenge_secret(challenge_id: str, secret_value: str) -> str:
    return hmac.new(_secret_key(), f"{challenge_id}:{secret_value}".encode("utf-8"), hashlib.sha256).hexdigest()


def _sign_session_id(raw_token: str) -> str:
    sig = hmac.new(_secret_key(), raw_token.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{raw_token}.{sig}"


def _verify_signed_token(token: str) -> Optional[str]:
    if not token or "." not in token:
        return None
    raw_token, sig = token.rsplit(".", 1)
    expected = hmac.new(_secret_key(), raw_token.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    return token


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int
    sender: str
    username: str
    password: str
    use_tls: bool
    app_origin: str


def get_smtp_config() -> Optional[SmtpConfig]:
    """Return configured SMTP credentials, or None when online email delivery is unconfigured."""
    host = os.environ.get("ZENNO_SMTP_HOST", "").strip()
    sender = os.environ.get("ZENNO_SMTP_FROM", "").strip()
    if not host or not sender:
        return None
    port_raw = os.environ.get("ZENNO_SMTP_PORT", "587").strip()
    try:
        port = int(port_raw)
    except ValueError:
        port = 587
    return SmtpConfig(
        host=host,
        port=port,
        sender=sender,
        username=os.environ.get("ZENNO_SMTP_USER", "").strip(),
        password=os.environ.get("ZENNO_SMTP_PASSWORD", ""),
        use_tls=os.environ.get("ZENNO_SMTP_TLS", "1").strip() != "0",
        app_origin=os.environ.get("ZENNO_APP_ORIGIN", "http://127.0.0.1:8000").rstrip("/"),
    )


def is_public_hosted_mode() -> bool:
    return (
        os.environ.get("ZENNO_PUBLIC_MODE", "0").strip() == "1"
        or os.environ.get("BESS_MODE", "").strip().lower() == "hosted"
    )


def auth_capabilities() -> dict:
    smtp = get_smtp_config()
    public_hosted = is_public_hosted_mode()
    local_allowed = not public_hosted
    return {
        "local_mode_enabled": local_allowed,
        "public_hosted_mode": public_hosted,
        "local_mode_label": "Local Profile (Offline — Unverified Local Identity)" if local_allowed else "Disabled in Public Hosted Deployment",
        "online_mode_enabled": smtp is not None,
        "online_mode_label": "Online Passwordless Email Verification",
        "online_disabled_reason": (
            None
            if smtp is not None
            else (
                "Deployment blocker: SMTP delivery is not configured on this host, and offline local profile bypass is disabled in public hosted mode."
                if public_hosted
                else "Online verified email login is not configured on this workstation. Local Profile Mode remains active offline."
            )
        ),
        "operator_setup_doc": "AUTHENTICATION_SETUP.md",
        "session_ttl_hours": _session_ttl_hours(),
        "e2e_encryption_claimed": False,
        "security_note": "Sessions use HMAC-SHA256 signed HttpOnly cookies and bearer tokens stored as SHA-256 hashes in SQLite. Transport encryption requires TLS in hosted deployment.",
    }


def list_local_profiles(db_path: Optional[Path] = None) -> list[dict]:
    if is_public_hosted_mode():
        raise PermissionError("Offline local profiles are disabled in public hosted mode.")
    db.init_db(db_path)
    with db.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, display_name, organization, role_title, created_at, last_login_at "
            "FROM users WHERE auth_mode = 'local' ORDER BY last_login_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def create_local_profile(
    display_name: str,
    organization: str = "",
    role_title: str = "",
    db_path: Optional[Path] = None,
) -> dict:
    if is_public_hosted_mode():
        raise PermissionError("Offline local profile creation is disabled in public hosted mode.")
    clean_name = (display_name or "").strip()
    if not 2 <= len(clean_name) <= 64:
        raise ValueError("Display name must be between 2 and 64 characters.")
    db.init_db(db_path)
    now = db.utc_now_iso()
    user_id = db.new_id("loc")
    with db.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO users (id, email, display_name, auth_mode, organization, role_title, created_at, last_login_at)
            VALUES (?, NULL, ?, 'local', ?, ?, ?, ?)
            """,
            (user_id, clean_name, organization.strip()[:80], role_title.strip()[:80], now, now),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _serialize_user(row)


def _issue_session(conn, user_id: str, auth_mode: str, verified: bool) -> dict:
    now_dt = datetime.now(timezone.utc)
    exp_dt = now_dt + timedelta(hours=_session_ttl_hours())
    raw_token = secrets.token_urlsafe(32)
    signed_token = _sign_session_id(raw_token)
    token_hash = _sha256_hex(signed_token)
    conn.execute(
        """
        INSERT INTO sessions (token_hash, user_id, auth_mode, verified, created_at, expires_at, revoked)
        VALUES (?, ?, ?, ?, ?, ?, 0)
        """,
        (token_hash, user_id, auth_mode, 1 if verified else 0, now_dt.isoformat(), exp_dt.isoformat()),
    )
    conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_dt.isoformat(), user_id))
    user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return {
        "session_token": signed_token,
        "expires_at": exp_dt.isoformat(),
        "auth_mode": auth_mode,
        "identity_verified": verified,
        "access_badge": "Verified Online Account" if verified else "Local Profile (Offline · Unverified Identity)",
        "user": _serialize_user(user_row),
    }


def login_local_profile(user_id: str, db_path: Optional[Path] = None) -> dict:
    if is_public_hosted_mode():
        raise PermissionError("Offline local login is disabled in public hosted mode.")
    db.init_db(db_path)
    with db.connect(db_path) as conn:
        user_row = conn.execute(
            "SELECT * FROM users WHERE id = ? AND auth_mode = 'local'",
            (user_id,),
        ).fetchone()
        if user_row is None:
            raise KeyError("Local profile not found.")
        return _issue_session(conn, user_row["id"], "local", verified=False)


def _send_verification_email(smtp_cfg: SmtpConfig, recipient: str, otp_code: str, challenge_id: str, link_token: str) -> None:
    verify_link = f"{smtp_cfg.app_origin}/?verify_challenge={challenge_id}&verify_token={link_token}"
    msg = EmailMessage()
    msg["Subject"] = "ZENNO Verification Code & Sign-In Link"
    msg["From"] = smtp_cfg.sender
    msg["To"] = recipient
    msg.set_content(
        "ZENNO — Intelligence Beyond Energy\n\n"
        f"Your one-time verification code is: {otp_code}\n"
        f"It expires in {OTP_EXPIRY_MINUTES} minutes.\n\n"
        f"Or open this verification link:\n{verify_link}\n\n"
        "If you did not request this login, you can ignore this message."
    )
    with smtplib.SMTP(smtp_cfg.host, smtp_cfg.port, timeout=10) as client:
        if smtp_cfg.use_tls:
            client.starttls()
        if smtp_cfg.username:
            client.login(smtp_cfg.username, smtp_cfg.password)
        client.send_message(msg)


def request_online_verification(email: str, db_path: Optional[Path] = None) -> dict:
    smtp_cfg = get_smtp_config()
    if smtp_cfg is None:
        raise RuntimeError(
            "Online passwordless authentication is disabled until SMTP credentials "
            "(ZENNO_SMTP_HOST and ZENNO_SMTP_FROM) are configured."
        )
    clean_email = (email or "").strip().lower()
    if not EMAIL_RE.fullmatch(clean_email) or len(clean_email) > 254:
        raise ValueError("Enter a valid email address.")

    db.init_db(db_path)
    now_dt = datetime.now(timezone.utc)
    exp_dt = now_dt + timedelta(minutes=OTP_EXPIRY_MINUTES)
    challenge_id = db.new_id("chl")
    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    link_token = secrets.token_urlsafe(24)

    with db.connect(db_path) as conn:
        recent_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM email_challenges WHERE email = ? AND created_at >= ?",
            (clean_email, (now_dt - timedelta(hours=1)).isoformat()),
        ).fetchone()["cnt"]
        if recent_cnt >= 8:
            raise ValueError("Rate limit exceeded: too many verification code requests in the past hour.")
        # Invalidate prior unconsumed challenges for this email.
        conn.execute(
            "UPDATE email_challenges SET consumed = 1 WHERE email = ? AND consumed = 0",
            (clean_email,),
        )
        conn.execute(
            """
            INSERT INTO email_challenges (id, email, otp_hash, link_token_hash, created_at, expires_at, attempts, consumed)
            VALUES (?, ?, ?, ?, ?, ?, 0, 0)
            """,
            (
                challenge_id,
                clean_email,
                _hash_challenge_secret(challenge_id, otp_code),
                _hash_challenge_secret(challenge_id, link_token),
                now_dt.isoformat(),
                exp_dt.isoformat(),
            ),
        )

    try:
        _send_verification_email(smtp_cfg, clean_email, otp_code, challenge_id, link_token)
    except OSError as exc:
        with db.connect(db_path) as conn:
            conn.execute("UPDATE email_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
        raise RuntimeError(f"Failed to deliver verification email: {exc}") from exc

    return {
        "challenge_id": challenge_id,
        "email": clean_email,
        "expires_at": exp_dt.isoformat(),
        "delivery": "email_sent",
    }


def verify_online_login(
    *,
    challenge_id: str,
    otp_code: Optional[str] = None,
    link_token: Optional[str] = None,
    display_name: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> dict:
    smtp_cfg = get_smtp_config()
    if smtp_cfg is None:
        raise RuntimeError("Online passwordless authentication is currently disabled.")
    if not otp_code and not link_token:
        raise ValueError("Provide either the 6-digit verification code or the verification link token.")

    db.init_db(db_path)
    now_dt = datetime.now(timezone.utc)
    with db.connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM email_challenges WHERE id = ?",
            (challenge_id,),
        ).fetchone()
        if row is None or row["consumed"]:
            raise ValueError("Verification challenge is invalid or has already been used.")
        if datetime.fromisoformat(row["expires_at"]) <= now_dt:
            conn.execute("UPDATE email_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
            raise ValueError("Verification code expired. Request a new code.")
        if row["attempts"] >= MAX_OTP_ATTEMPTS:
            conn.execute("UPDATE email_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
            raise ValueError("Maximum verification attempts exceeded. Request a new code.")

        matched = False
        if otp_code:
            candidate = _hash_challenge_secret(challenge_id, otp_code.strip())
            matched = hmac.compare_digest(candidate, row["otp_hash"])
        if not matched and link_token:
            candidate = _hash_challenge_secret(challenge_id, link_token.strip())
            matched = hmac.compare_digest(candidate, row["link_token_hash"])

        if not matched:
            conn.execute(
                "UPDATE email_challenges SET attempts = attempts + 1 WHERE id = ?",
                (challenge_id,),
            )
            raise ValueError("Invalid verification code or token.")

        conn.execute("UPDATE email_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
        email = row["email"]
        user_row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        now_iso = now_dt.isoformat()
        if user_row is None:
            user_id = db.new_id("usr")
            label = (display_name or email.split("@")[0]).strip()[:64]
            conn.execute(
                """
                INSERT INTO users (id, email, display_name, auth_mode, organization, role_title, created_at, last_login_at)
                VALUES (?, ?, ?, 'online', '', '', ?, ?)
                """,
                (user_id, email, label, now_iso, now_iso),
            )
        else:
            user_id = user_row["id"]
        return _issue_session(conn, user_id, "online", verified=True)


def authenticate_token(token: Optional[str], db_path: Optional[Path] = None) -> Optional[dict]:
    if not _verify_signed_token(token or ""):
        return None
    token_hash = _sha256_hex(token)
    now_dt = datetime.now(timezone.utc)
    db.init_db(db_path)
    with db.connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT s.auth_mode, s.verified, s.expires_at, s.revoked, u.*
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()
        if row is None or row["revoked"]:
            return None
        if datetime.fromisoformat(row["expires_at"]) <= now_dt:
            return None
        verified = bool(row["verified"])
        return {
            "user_id": row["id"],
            "email": row["email"],
            "display_name": row["display_name"],
            "organization": row["organization"],
            "role_title": row["role_title"],
            "rbac_role": row["rbac_role"] if ("rbac_role" in row.keys() and row["rbac_role"] in RBAC_ROLES) else "engineer",
            "auth_mode": row["auth_mode"],
            "identity_verified": verified,
            "expires_at": row["expires_at"],
            "access_badge": "Verified Online Account" if verified else "Local Profile (Offline · Unverified Identity)",
        }


def logout_token(token: Optional[str], db_path: Optional[Path] = None) -> bool:
    if not token:
        return False
    token_hash = _sha256_hex(token)
    db.init_db(db_path)
    with db.connect(db_path) as conn:
        cur = conn.execute("UPDATE sessions SET revoked = 1 WHERE token_hash = ?", (token_hash,))
        return cur.rowcount > 0


def _serialize_user(row) -> dict:
    keys = row.keys()
    return {
        "id": row["id"],
        "email": row["email"],
        "display_name": row["display_name"],
        "auth_mode": row["auth_mode"],
        "organization": row["organization"],
        "role_title": row["role_title"],
        "rbac_role": row["rbac_role"] if ("rbac_role" in keys and row["rbac_role"] in RBAC_ROLES) else "engineer",
        "created_at": row["created_at"],
        "last_login_at": row["last_login_at"],
    }


RBAC_ROLES = ("administrator", "engineer", "researcher", "analyst", "viewer")


def update_user_rbac_role(actor_user: dict, target_user_id: str, new_role: str, db_path: Optional[Path] = None) -> dict:
    if actor_user.get("rbac_role") != "administrator":
        raise PermissionError("Only Administrator role may modify enterprise RBAC permissions.")
    clean_role = (new_role or "").strip().lower()
    if clean_role not in RBAC_ROLES:
        raise ValueError(f"Invalid role '{new_role}'. Choose one of {', '.join(RBAC_ROLES)}.")
    db.init_db(db_path)
    with db.connect(db_path) as conn:
        cur = conn.execute("UPDATE users SET rbac_role = ? WHERE id = ?", (clean_role, target_user_id))
        if cur.rowcount == 0:
            raise KeyError("Target user not found.")
        row = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
    return _serialize_user(row)
