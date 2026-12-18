"""Read-only external case-search adapter.

For the integration test, point this adapter only at the isolated AMS Render
TEST instance. Never configure the Oracle production AMS URL here.
"""
from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


class CaseSourceError(Exception):
    """Safe, user-displayable error from the external case source."""


def _configuration():
    base = os.environ.get("CMS_API_BASE_URL", "").strip().rstrip("/")
    token = os.environ.get("CMS_API_TOKEN", "").strip()
    path = os.environ.get("CMS_SEARCH_PATH", "/api/appointments/").strip()
    if not base or not token:
        raise CaseSourceError(
            "External search is not configured yet. Ask the administrator to configure the test API connection."
        )
    parsed = urlsplit(base)
    local_http = parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
    if parsed.scheme != "https" and not local_http:
        raise CaseSourceError("The external API must use HTTPS.")
    if not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise CaseSourceError("The external API address is invalid.")
    if not path.startswith("/") or ".." in path or "?" in path or "#" in path:
        raise CaseSourceError("The external API search path is invalid.")
    return base + path, token


def search_appointments(query: str, page: int = 1):
    """Fetch one page using GET only; never calls any write endpoint."""
    endpoint, token = _configuration()
    params = {"search": query, "page": max(1, min(int(page), 10000))}
    request = Request(
        endpoint + "?" + urlencode(params),
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {token}",
            "Cache-Control": "no-store",
            "User-Agent": "POCA-CMS-Search/1.0",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=12) as response:
            if response.status != 200:
                raise CaseSourceError("The external search service returned an unexpected response.")
            payload = json.loads(response.read(2_000_001).decode("utf-8"))
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise CaseSourceError("External API authentication failed. Check the test service token.") from None
        if exc.code == 429:
            raise CaseSourceError("The external search service is temporarily rate-limiting requests.") from None
        raise CaseSourceError(f"External search service returned HTTP {exc.code}.") from None
    except (URLError, TimeoutError, OSError):
        raise CaseSourceError("Could not connect to the external search service. Please try again later.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise CaseSourceError("The external search service returned invalid JSON.") from None

    if isinstance(payload, dict) and isinstance(payload.get("results"), list):
        rows = payload["results"]
        count = payload.get("count", len(rows))
        next_page = bool(payload.get("next"))
    elif isinstance(payload, list):
        rows, count, next_page = payload, len(payload), False
    elif isinstance(payload, dict):
        rows, count, next_page = [payload], 1, False
    else:
        raise CaseSourceError("The external search service returned an unsupported data format.")

    # Only expose known AMS appointment fields to POCA's template.
    allowed = (
        "id", "id_no", "circle_code", "room_name", "io_name", "case_no",
        "party_type", "party_name", "additional_parties", "date", "start_time",
        "end_time", "status",
    )
    safe_rows = []
    for row in rows[:25]:
        if not isinstance(row, dict):
            continue
        item = {key: row.get(key) for key in allowed}
        parties = item.get("additional_parties")
        item["additional_parties"] = [
            {"name": p.get("name"), "party_type": p.get("party_type")}
            for p in parties[:20] if isinstance(p, dict)
        ] if isinstance(parties, list) else []
        safe_rows.append(item)
    return {"results": safe_rows, "count": count, "has_next": next_page}
