from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.cache import never_cache

from .views import access
from .cms_client import CaseSourceError, search_appointments


@login_required
@never_cache
def cms_search(request):
    role, circle = access(request)
    query = request.GET.get("q", "").strip()[:100]
    page_raw = request.GET.get("page", "1")
    try:
        page = max(1, min(int(page_raw), 10000))
    except (TypeError, ValueError):
        page = 1

    results = []
    count = None
    has_next = False
    error = ""
    if query:
        try:
            data = search_appointments(query, page)
            results = data["results"]
            count = data["count"]
            has_next = data["has_next"]
        except CaseSourceError as exc:
            error = str(exc)
    return render(request, "cms_search.html", {
        "role": role,
        "user_circle": circle,
        "page": "cms-search",
        "query": query,
        "results": results,
        "result_count": count,
        "has_next": has_next,
        "current_page": page,
        "error": error,
        "can_edit_cms": role == "Admin",
    })
