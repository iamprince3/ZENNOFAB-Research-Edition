"""Environment settings and explicit, bounded retrieval of the published derivative."""
from dataclasses import dataclass
import json
import os
import re
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .health_data import UCONN_BYTES, UCONN_URL

MAX_DECISIONS = 1800


@dataclass(frozen=True)
class Settings:
    mode: str
    online_data: bool
    build_commit: str | None
    release_tag: str | None


def settings(env=None):
    env = os.environ if env is None else env
    mode = env.get("BESS_MODE","local")
    network = env.get("BESS_ONLINE_DATA","0")
    commit = env.get("BESS_BUILD_COMMIT")
    release = env.get("BESS_RELEASE_TAG")
    if mode not in ("local","hosted") or network not in ("0","1"):
        raise ValueError("BESS_MODE must be local or hosted and BESS_ONLINE_DATA must be 0 or 1.")
    if commit is not None and not re.fullmatch(r"[a-fA-F0-9]{7,40}",commit):
        raise ValueError("BESS_BUILD_COMMIT must be a Git hash.")
    if release is not None and (release != "v5.0.0" or not commit):
        raise ValueError("A packaged V5 release requires BESS_RELEASE_TAG=v5.0.0 and its verified Git commit.")
    return Settings(mode,network=="1",commit,release)


def load_user_json(payload):
    """Use data-only JSON with the same byte ceiling as the upload server."""
    if not isinstance(payload, (bytes, str)) or not 0 < len(payload) <= 8_000_000:
        raise ValueError("Use a JSON study file up to 8 MB.")
    try:
        return json.loads(payload)
    except (RecursionError, UnicodeError) as exc:
        raise ValueError("Invalid or excessively nested JSON study file.") from exc


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise URLError("Redirects are disabled for this pinned source.")


def retrieve_uconn(config, *, consent):
    """Fetch only the allowlisted HTTPS artifact after an explicit action."""
    if not config.online_data or consent is not True:
        raise ValueError("Online retrieval requires operator enablement and your explicit consent.")
    try:
        request = Request(UCONN_URL,headers={"User-Agent":"BESS-Decision-Reliability/4"})
        with build_opener(_NoRedirect()).open(request,timeout=12) as response:
            data = response.read(UCONN_BYTES+1)
    except (OSError,URLError) as exc:
        raise ValueError("The published dataset could not be retrieved. Use the verified local artifact.") from exc
    if len(data)!=UCONN_BYTES:
        raise ValueError("Published archive size disagrees with the pinned release.")
    return data


def bound_study(uncertainty, *, multiplier=1):
    if uncertainty.count*uncertainty.horizon*multiplier > MAX_DECISIONS:
        raise ValueError(f"Reduce the draw count or horizon to stay within {MAX_DECISIONS:,} draw-interval evaluations.")
