from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .cms_client import CMSClientError, search_cases
from .views import access


@login_required
@never_cache
@require_GET
def cms_search(request):
    role, circle = access(request)
    if role not in ("Admin", "Director", "Case Desk", "Circle User"):
        raise PermissionDenied
    term = request.GET.get("q", "").strip()[:120]
    results, error = [], ""
    if term:
        try:
            results = search_cases(term)
        except CMSClientError as exc:
            error = str(exc)
    return render(request, "cms_search.html", {
        "role": role, "user_circle": circle, "page": "cms-search", "term": term,
        "results": results, "error": error, "can_edit": role == "Admin",
    })
