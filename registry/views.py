from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache

from .arrest_report import REPORTS, build_report, detail_groups, overview
from .forms import AssignmentForm, CaseForm, DirectorReportFilter, EntryForm, RecordForm, ReviewForm
from .models import Alert, Case, CaseEntry, Circle, Profile, Record, Review


def access(request):
    user = request.user
    if user.is_superuser:
        return "Admin", None
    profile = getattr(user, "profile", None)
    if profile and profile.role in Profile.Role.values:
        if profile.circle in Circle.values or (not profile.circle and profile.role != Profile.Role.CIRCLE):
            return profile.get_role_display(), profile.circle or None
    raise PermissionDenied


def scoped(queryset, field, circle):
    return queryset.filter(**{field: circle}) if circle else queryset


def visible_cases(queryset, circle):
    return queryset.filter(Q(circle=circle) | Q(assigned_circle=circle)) if circle else queryset


def render_page(request, template, **context):
    role, circle = access(request)
    return render(request, template, {
        "role": role, "user_circle": circle, "director_reports": REPORTS if role == "Admin" else {}, **context,
    })


def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HttpResponse("OK", content_type="text/plain")


@login_required
@never_cache
def dashboard(request):
    role, circle = access(request)
    if role == "Director":
        return director_circle_dashboard(request, circle)
    cases = visible_cases(Case.objects.all(), circle)
    if role == "Case Desk":
        title = "Case Desk"
        cards = [
            ("All FIR cases", cases.count(), "cases", ""),
            ("Awaiting assignment", cases.filter(assigned_circle="").count(), "cases", "?assignment=unassigned"),
            ("Assigned", cases.exclude(assigned_circle="").count(), "cases", "?assignment=assigned"),
        ]
    else:
        requests = scoped(Record.objects.all(), "case__circle", circle)
        if role == "Circle User":
            requests = requests.filter(submitted_by=request.user)
        title = f"{circle} workspace" if circle else "Administration"
        cards = [
            ("Pending approval", requests.filter(approval=Record.Approval.PENDING).count(), "queue", "?state=pending"),
            ("Returned for correction", requests.filter(approval=Record.Approval.RETURNED).count(), "queue", "?state=returned"),
            ("FIR cases", cases.count(), "cases", ""),
        ]
    return render_page(request, "dashboard.html", page="dashboard", title=title, cards=cards,
                       recent_cases=cases.select_related("officer")[:8] if role == "Case Desk" else None)


def director_circle_dashboard(request, scope):
    """Director overview: restore circle cards without exposing Admin reports."""
    _, circle = access(request)
    _, _, circle_cards = build_report(circle, selected_circle=circle)
    return render_page(
        request, "director_circles.html", page="dashboard",
        title="Director dashboard", circle_cards=circle_cards,
    )


@login_required
@never_cache
def admin_reports(request):
    """Admin-only reporting area; separate from the Director circle dashboard."""
    role, circle = access(request)
    if role != "Admin":
        raise PermissionDenied
    return director_dashboard(request, circle)


def director_dashboard(request, scope):
    from .exports import response, section
    role, _ = access(request)
    if role != "Admin":
        raise PermissionDenied

    active_report = request.GET.get("view")
    if active_report not in REPORTS:
        active_report = "overview"
    filters = DirectorReportFilter(request.GET, scope=scope)
    report = []
    undated = 0
    circle_cards = []
    selected_circle = scope
    if filters.is_valid():
        selected_circle = scope or filters.cleaned_data.get("circle")
        start = filters.cleaned_data.get("start")
        end = filters.cleaned_data.get("end")
        exporting = request.GET.get("format")
        report, undated, circle_cards = build_report(
            selected_circle if exporting else scope, start, end, selected_circle=selected_circle,
        )
        if exporting:
            sections = [
                section(table["title"], ["Type", *table["columns"]], table["rows"])
                for table in report if active_report in ("overview", table["key"])
            ]
            period = f"{start or 'Any start date'} to {end or 'Any end date'}"
            note = f"{selected_circle or 'All circles'} · {period}. At-large counts reflect current status."
            if undated:
                note += f" {undated} arrests without a saved date are outside this report."
            return response(request, "PO / CA Arrest Report", sections, request.GET["format"], note)
    selected = next((table for table in report if table["key"] == active_report), None)
    return render_page(request, "director.html", page="dashboard", filters=filters, report=report,
                       title=REPORTS.get(active_report, "Director dashboard"),
                       active_report=active_report, charts=overview(report) if report and not selected else None,
                       groups=detail_groups(selected) if selected else None,
                       selected_circle=selected_circle, undated=undated, circle_cards=circle_cards)


def filter_list(request, queryset, circle_field, search, *, case_scope=False):
    _, scope = access(request)
    circle = request.GET.get("circle", "")
    query = request.GET.get("q", "").strip()[:100]
    queryset = visible_cases(queryset, scope) if case_scope else scoped(queryset, circle_field, scope)
    if circle in Circle.values:
        queryset = visible_cases(queryset, circle) if case_scope else queryset.filter(**{circle_field: circle})
    if query:
        # Ciphertext cannot be substring-searched in SQL. First scope access,
        # then search only the already-authorized decrypted records.
        def field_value(obj, path):
            for part in path.split('__'):
                obj = getattr(obj, part, None)
            return str(obj or '').casefold()
        needle = query.casefold()
        return [obj for obj in queryset.iterator(chunk_size=200)
                if any(needle in field_value(obj, key) for key in search)]
    return queryset


def listing(request, mode):
    role, circle = access(request)
    if role == "Director" or (role == "Case Desk" and mode != "cases"):
        raise PermissionDenied
    title, caption = {
        "records": ("PO / CA Register", "Approved records by circle and current status."),
        "queue": ("Approval Queue", "Submissions awaiting a decision and recent review outcomes."),
        "cases": ("Case Desk", "FIR entries, assignments and case follow-up."),
        "alerts": ("NOVA Alerts", "Alerts linked to approved PO / CA records."),
    }[mode]
    options = []
    if mode in ("records", "queue"):
        queryset = Record.objects.select_related("case")
        if mode == "records":
            queryset = queryset.filter(approval=Record.Approval.APPROVED)
            options = Record.Status.choices
            if request.GET.get("status") in Record.Status.values:
                queryset = queryset.filter(status=request.GET["status"])
            if request.GET.get("cnic") == "missing":
                queryset = queryset.filter(has_cnic=False)
        else:
            if role == "Circle User":
                queryset = queryset.filter(submitted_by=request.user)
            options = Record.Approval.choices
            if request.GET.get("state") in Record.Approval.values:
                queryset = queryset.filter(approval=request.GET["state"])
        queryset = filter_list(request, queryset, "case__circle", ["name", "case__fir"])
    elif mode == "cases":
        queryset = Case.objects.select_related("officer")
        if request.GET.get("assignment") == "unassigned":
            queryset = queryset.filter(assigned_circle="")
        elif request.GET.get("assignment") == "assigned":
            queryset = queryset.exclude(assigned_circle="")
        queryset = filter_list(request, queryset, "circle", ["fir", "title", "officer__name"], case_scope=True)
    else:
        queryset = Alert.objects.filter(record__approval=Record.Approval.APPROVED).select_related("record__case")
        kind = request.GET.get("kind")
        if kind in ("duplicate", "net"):
            queryset = queryset.filter(duplicate=kind == "duplicate")
        queryset = filter_list(request, queryset, "record__case__circle", ["number", "record__case__fir", "record__name"])
    if request.GET.get('format'):
        from .exports import response, section
        if mode == 'cases':
            cols=['Circle','FIR number','Case','Assigned to']
            rows=[[x.circle,x.fir,x.title,str(x.officer) if x.officer else x.assigned_circle or 'Unassigned'] for x in sorted(queryset, key=lambda x: (x.circle, x.fir.casefold(), x.pk))]
        elif mode == 'alerts':
            cols=['Circle','Alert number','FIR number','Name','Type','Date','Follow-up']
            rows=[[x.record.case.circle,x.number,x.record.case.fir,x.record.name,'Duplicate' if x.duplicate else 'Net',x.date,x.follow_up] for x in sorted(queryset, key=lambda x: (x.record.case.circle, -x.date.toordinal(), x.pk))]
        else:
            cols=['Circle','FIR number','Name','Type','Status','CNIC']
            rows=[[x.case.circle,x.case.fir,x.name,x.category,x.get_approval_display() if mode=='queue' else x.get_status_display(),'Available' if x.has_cnic else 'Missing'] for x in sorted(queryset, key=lambda x: (x.case.circle, x.case.fir.casefold(), x.name.casefold(), x.pk))]
        return response(request,'My Requests' if mode=='queue' and role=='Circle User' else title,[section(title,cols,rows)],request.GET['format'],'Current filters applied; all matching saved rows, sorted by circle.')
    items = Paginator(queryset, 25).get_page(request.GET.get("p"))
    return render_page(request, "list.html", title=title, caption=caption, page=mode, items=items,
                       circles=[circle] if circle else Circle.values, options=options)


@login_required
@never_cache
def records(request):
    return listing(request, "records")


@login_required
@never_cache
def queue(request):
    return listing(request, "queue")


@login_required
@never_cache
def cases(request):
    return listing(request, "cases")


@login_required
@never_cache
def alerts(request):
    return listing(request, "alerts")


@login_required
@never_cache
def record_detail(request, pk):
    role, circle = access(request)
    if role not in ("Admin", "Circle User"):
        raise PermissionDenied
    records = scoped(Record.objects.select_related("case", "submitted_by"), "case__circle", circle)
    if role == "Circle User":
        records = records.filter(Q(approval=Record.Approval.APPROVED) | Q(submitted_by=request.user))
    record = get_object_or_404(records, pk=pk)
    form = ReviewForm(request.POST if request.method == "POST" else None)
    can_review = role == "Admin" and record.approval == Record.Approval.PENDING
    if request.method == "POST":
        if not can_review:
            raise PermissionDenied
        if form.is_valid():
            decision = form.cleaned_data["decision"]
            with transaction.atomic():
                updated = Record.objects.filter(pk=pk, approval=Record.Approval.PENDING).update(approval=decision)
                if updated:
                    Review.objects.create(record=record, actor=request.user, **form.cleaned_data)
            if updated:
                messages.success(request, f"Submission {Record.Approval(decision).label.lower()}.")
            else:
                messages.error(request, "This submission has already been reviewed.")
            return redirect("record_detail", pk=pk)
    show_history = role == "Admin" or record.submitted_by_id == request.user.pk
    if request.method=='GET' and request.GET.get('format'):
        from .exports import response, section
        sections=[section('Record details',['Field','Value'],[
            ('Name',record.name),('Circle',record.case.circle),('FIR number',record.case.fir),('Type',record.category),('Approval',record.get_approval_display()),('Current status',record.get_status_display()),('CNIC','Available' if record.has_cnic else 'Missing'),('Proclamation date',record.proclamation_date),('Submitted on',record.created),('Notes',record.notes)])]
        if show_history:
            sections.append(section('Review history',['Decision','Reviewer','Date','Reason'],[(e.get_decision_display(),e.actor.username,e.created,e.reason) for e in record.reviews.select_related('actor').order_by('created','pk')]))
        return response(request,'PO CA Record',sections,request.GET['format'])
    return render_page(request, "record.html", page="records", record=record, can_review=can_review,
                       form=form, show_history=show_history)


@login_required
@never_cache
def submit_record(request, pk=None):
    role, circle = access(request)
    if role not in ("Admin", "Circle User"):
        raise PermissionDenied
    record = None
    if pk:
        options = Record.objects.filter(approval=Record.Approval.RETURNED)
        if role == "Circle User":
            options = options.filter(case__circle=circle, submitted_by=request.user)
        record = get_object_or_404(options, pk=pk)
    form = RecordForm(request.POST if request.method == "POST" else None, instance=record)
    form.fields["case"].queryset = scoped(Case.objects.order_by("circle", "pk"), "circle", circle)
    if request.method == "POST" and form.is_valid():
        entry = form.save(commit=False)
        if record:
            values = {field: getattr(entry, field) for field in form.fields}
            updated = Record.objects.filter(pk=pk, approval=Record.Approval.RETURNED).update(
                **values, approval=Record.Approval.PENDING
            )
            if not updated:
                messages.error(request, "This record has already been resubmitted.")
                return redirect("record_detail", pk=pk)
        else:
            entry.submitted_by = request.user
            entry.save()
        messages.success(request, "Submitted for Admin approval.")
        return redirect("record_detail", pk=entry.pk)
    return render_page(request, "form.html", page="queue", title="Correct submission" if pk else "Submit PO / CA",
                       caption="Choose an existing FIR from your circle and send the record for review.",
                       form=form, action="Send for approval")


@login_required
@never_cache
def case_detail(request, pk):
    role, circle = access(request)
    if role == "Director":
        raise PermissionDenied
    case = get_object_or_404(visible_cases(Case.objects.select_related("officer"), circle), pk=pk)
    can_edit = role in ("Admin", "Case Desk")
    action = request.POST.get("action") if request.method == "POST" else None
    assignment = AssignmentForm(
        request.POST if action == "assign" else None,
        initial={"assigned_circle": case.assigned_circle, "officer": case.officer}, scope=circle,
    )
    entry = EntryForm(request.POST if action == "entry" else None)
    if request.method == "POST":
        if not can_edit:
            raise PermissionDenied
        if action == "assign" and assignment.is_valid():
            with transaction.atomic():
                current = get_object_or_404(visible_cases(Case.objects.select_for_update(), circle), pk=pk)
                old = assignment_label(current.assigned_circle, current.officer)
                new = assignment_label(**assignment.cleaned_data)
                if (current.assigned_circle, current.officer) != (
                    assignment.cleaned_data["assigned_circle"], assignment.cleaned_data["officer"]
                ):
                    Case.objects.filter(pk=pk).update(**assignment.cleaned_data)
                    CaseEntry.objects.create(case=current, actor=request.user, text=f"Assignment: {old} → {new}")
                    messages.success(request, "Assignment saved.")
            if circle and circle not in (current.circle, assignment.cleaned_data["assigned_circle"]):
                return redirect("cases")
            return redirect("case_detail", pk=pk)
        if action == "entry" and entry.is_valid():
            with transaction.atomic():
                current = get_object_or_404(visible_cases(Case.objects.select_for_update(), circle), pk=pk)
                CaseEntry.objects.create(case=current, actor=request.user, **entry.cleaned_data)
            messages.success(request, "Case entry added.")
            return redirect("case_detail", pk=pk)
        if action not in ("assign", "entry"):
            raise Http404
    if request.method=='GET' and request.GET.get('format'):
        from .exports import response, section
        sections=[section('Case details',['Field','Value'],[('FIR number',case.fir),('Case',case.title),('Circle',case.circle),('Assigned to',str(case.officer) if case.officer else case.assigned_circle or 'Unassigned')]),section('Case history',['Date','Actor','Entry'],[(e.created,e.actor.username,e.text) for e in case.entries.select_related('actor').order_by('created','pk')])]
        return response(request,'FIR Case',sections,request.GET['format'])
    return render_page(request, "case.html", page="cases", case=case, can_edit=can_edit,
                       assignment=assignment, entry=entry)


def assignment_label(assigned_circle, officer):
    return str(officer) if officer else assigned_circle or "Unassigned"


@login_required
@never_cache
def create_case(request):
    role, circle = access(request)
    if role not in ("Admin", "Case Desk"):
        raise PermissionDenied
    form = CaseForm(request.POST if request.method == "POST" else None, initial={"circle": circle})
    if circle:
        form.fields["circle"].disabled = True
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                case = form.save()
                CaseEntry.objects.create(case=case, actor=request.user, text="Case created.")
        except IntegrityError:
            form.add_error("fir", "A case with this FIR number already exists in this circle.")
        else:
            messages.success(request, "Case created.")
            return redirect("case_detail", pk=case.pk)
    return render_page(request, "form.html", page="cases", title="New FIR case",
                       caption="Add the case to the Case Desk before assigning it.", form=form, action="Create case")
