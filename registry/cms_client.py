"""Read-only external CMS/AMS adapter. Never sends write requests."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen


class CMSClientError(Exception):
    pass


def search_cases(term):
    base = os.environ.get("CMS_API_BASE_URL", "").strip().rstrip("/")
    token = os.environ.get("CMS_API_TOKEN", "").strip()
    path = os.environ.get("CMS_SEARCH_PATH", "/api/appointments/").strip()
    if not base or not token:
        raise CMSClientError("External search is not configured yet.")
    parsed = urlparse(base)
    if parsed.scheme != "https" and parsed.hostname not in ("localhost", "127.0.0.1"):
        raise CMSClientError("External API must use HTTPS.")
    if not path.startswith("/") or path.startswith("//"):
        raise CMSClientError("External API path is invalid.")
    url = f"{base}{path}?{urlencode({'search': term})}"
    request = Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Cache-Control": "no-store",
    }, method="GET")
    try:
        with urlopen(request, timeout=12) as response:
            payload = json.loads(response.read(2_000_001))
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise CMSClientError("External API authentication or permission was denied.") from exc
        raise CMSClientError(f"External API returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        raise CMSClientError("External API could not be reached or returned invalid data.") from exc
    if isinstance(payload, dict):
        rows = payload.get("results", [])
        if not isinstance(rows, list) and payload:
            rows = [payload]
    elif isinstance(payload, list):
        rows = payload
    else:
        rows = []
    return [row for row in rows if isinstance(row, dict)][:100]
