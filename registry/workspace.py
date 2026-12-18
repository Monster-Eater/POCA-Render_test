import json,re
from datetime import date
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.http import JsonResponse, Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from .arrest_report import REPORT_FIELDS
from .views import access, render_page
from .models import SheetRow,SheetAudit
from .sheet_engine import SCHEMA,CIRCLES,calculate,summaries


REGISTER_TITLES = {
    "poca": "PO / CA register",
    "nova": "NOVA alerts",
    "misc": "Miscellaneous records",
    "ib": "IB–FIA requisitions",
    "commitments": "Commitments",
    "nb": "NB integration",
}
LIST_COLUMNS = {
    "poca": (("B", "Name"), ("C", "Type"), ("M", "FIR number"), ("T", "Status")),
    "nova": (("B", "Alert number"), ("D", "Name"), ("E", "Type"), ("C", "Alert date")),
}
FORM_LABELS = {
    "poca": {"C": "PO / CA type", "D": "Accused category", "F": "CNIC number",
             "M": "FIR number", "O": "Circle", "S": "Case description", "T": "Current status",
             "W": "Arrest confirmed", "Y": "Arrest date", "AA": "Arresting agency",
             "AB": "NOVA alert issued", "AN": "Remarks"},
    "nova": {"C": "Alert date", "D": "Name", "E": "PO / CA type", "F": "Accused category",
             "G": "CNIC number", "I": "FIR number", "K": "Circle", "O": "Case description",
             "P": "Current status", "Q": "Arrest confirmed", "S": "Arrest date", "AB": "Follow-up"},
}
REQUIRED = {
    "poca": ("B", "C", "M"), "nova": ("B",), "misc": ("D",), "ib": ("F",),
    "commitments": ("B", "D"), "nb": ("A",),
}
ENTRY_FIRST = {
    "poca": ("B", "C", "M", "O", "N", "F", "T"),
    "nova": ("B", "C", "D", "E", "K", "G", "I", "J", "P"),
}


def register_columns(key):
    columns = SCHEMA[key]["columns"]
    if key in ("poca", "nova"):
        columns = [*columns, *(
            {"key": name, "label": label, "choices": options, "computed": False}
            for name, label, options in REPORT_FIELDS
        )]
    return columns


def permitted(request, key):
    if key not in SCHEMA:
        raise Http404
    role, circle = access(request)
    if role not in ("Admin", "Director", "Case Desk", "Circle User"):
        raise PermissionDenied
    if key == "nb" and role != "Admin":
        raise PermissionDenied
    return role, circle


def can_edit_register(role):
    return role in ("Admin", "Circle User")


def query(request, key):
    role, circle = permitted(request, key)
    qs = SheetRow.objects.filter(sheet=key, deleted=False)
    # Any account with an assigned circle is restricted to that circle in SQL.
    # Admin and unscoped Director/Case Desk accounts may see all circles.
    return qs.filter(circle=circle) if circle else qs


def data(request,key):
    rows=list(query(request,key).values('id','circle','values','revision'))
    return calculate(key,rows)


def clean(key,values,role,circle,previous=None):
    if not isinstance(values,dict): raise ValidationError('Invalid row values.')
    schema=SCHEMA[key]; allowed={c['key']:c for c in register_columns(key) if not c['computed']}
    if set(values)-set(allowed): raise ValidationError('Calculated or unknown columns cannot be edited.')
    result=dict(previous or {})
    for k,v in values.items():
        if not isinstance(v,str): raise ValidationError('Enter cell values as text.')
        v=v.strip()
        if len(v)>3000: raise ValidationError('Cell exceeds 3000 characters.')
        col=allowed[k]
        if v and col.get('type')=='date':
            try: v=date.fromisoformat(v).isoformat()
            except ValueError: raise ValidationError(f'{col["label"]}: use YYYY-MM-DD.')
        if v and col.get('choices'):
            match=next((x for x in col['choices'] if x.casefold()==v.casefold()),None)
            if match is None and v != (previous or {}).get(k):
                raise ValidationError(f'{col["label"]}: choose a valid value.')
            v=match or v
        result[k]=v
    ck=schema['circle']; selected=''
    if ck:
        selected=(circle or result.get(ck,'')).upper()
        if circle and ck in values and values[ck].upper()!=circle: raise ValidationError('Cannot change your assigned circle.')
        if len(selected)>80: raise ValidationError('Circle name is too long.')
        if selected not in CIRCLES and not (role=='Admin' and key in ('misc','ib','commitments') and selected): raise ValidationError('Select a valid circle.')
        result[ck]=selected
    required=REQUIRED[key]
    if any(not result.get(k) for k in required): raise ValidationError('Required: '+', '.join(allowed[k]['label'] for k in required))
    return result,selected

def filtered_rows(rows, keys, selected, search):
    if selected:
        rows = rows.filter(circle=selected)
    if search:
        return [
            row for row in rows.iterator(chunk_size=250)
            if any(search in str(row.values.get(key, "")).casefold() for key in keys)
        ]
    return rows


@login_required
@never_cache
def workspace(request, key):
    role, circle = permitted(request, key)
    editable = can_edit_register(role)
    choices = query(request, key)
    if key != "nb":
        circles = sorted((set(CIRCLES) | set(choices.order_by().values_list("circle", flat=True).distinct())) - {""})
    else:
        circles = []
    selected = request.GET.get("circle") if not circle else None
    if selected not in circles:
        selected = None
    columns = LIST_COLUMNS.get(key)
    if not columns:
        columns = tuple((col["key"], col["label"]) for col in register_columns(key)
                        if not col["computed"] and col["key"] != SCHEMA[key]["circle"])[:4]
    search = request.GET.get("q", "").strip()[:200]
    qs = filtered_rows(choices.order_by("-id"), [name for name, _ in columns], selected, search.casefold())
    items = Paginator(qs, 25).get_page(request.GET.get("p"))
    rows = [(row, [row.values.get(field) or "—" for field, _ in columns]) for row in items]
    if request.GET.get("format"):
        from .exports import response, section
        all_columns = [col for col in register_columns(key) if not col["computed"]]
        export_rows = [[row.values.get(col["key"], "") for col in all_columns] for row in qs]
        return response(request, REGISTER_TITLES[key], [
            section(REGISTER_TITLES[key], [col["label"] for col in all_columns], export_rows)
        ], request.GET["format"])
    return render_page(request, "workspace.html", page=f"register-{key}", key=key,
                       title=REGISTER_TITLES[key], columns=[label for _, label in columns],
                       items=items, rows=rows, circles=circles, selected=selected, search=search,
                       editable=editable)


class RemoveEntryForm(forms.Form):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)


def register_entry_form(key, circle, row, data):
    previous = row.values if row else {}
    initial = {**previous, "revision": row.revision if row else None}
    form = forms.Form(data, initial=initial)
    for col in register_columns(key):
        name = col["key"]
        if col["computed"] or (circle and name == SCHEMA[key]["circle"]):
            continue
        label = FORM_LABELS.get(key, {}).get(name, col["label"])
        required = name in REQUIRED[key] or name == SCHEMA[key]["circle"]
        choices = CIRCLES if key in ("poca", "nova") and name == SCHEMA[key]["circle"] else col.get("choices")
        if choices:
            options = [("", "Select"), *((item, item) for item in choices)]
            old = previous.get(name)
            if old and old not in choices:
                options.append((old, old))
            field = forms.ChoiceField(label=label, required=required, choices=options)
        elif col.get("type") == "date":
            field = forms.CharField(label=label, required=required, widget=forms.DateInput(attrs={"type": "date"}))
        else:
            multiline = name in (("S", "AN") if key == "poca" else ("O", "AB") if key == "nova" else ())
            field = forms.CharField(label=label, max_length=3000, required=required,
                                    widget=forms.Textarea(attrs={"rows": 3}) if multiline else None)
        form.fields[name] = field
    if row:
        form.fields["revision"] = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    return form


def save_row(request, key, changes, row, role, circle):
    if row:
        current = query(request, key).select_for_update().filter(pk=row.pk).first()
        if not current:
            raise ValidationError("This entry is no longer available.")
        if current.revision != changes.pop("revision"):
            raise ValidationError("This entry changed while you were editing it. Reopen it and try again.")
        current.values, current.circle = clean(key, changes, role, circle, current.values)
        current.revision += 1
        current.save()
        action = "update"
    else:
        values, scope = clean(key, changes, role, circle)
        current = SheetRow.objects.create(sheet=key, circle=scope, values=values, created_by=request.user)
        action = "create"
    SheetAudit.objects.create(row=current, actor=request.user, action=action, revision=current.revision)


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def workspace_entry(request, key, pk=None):
    role, circle = permitted(request, key)
    if not can_edit_register(role):
        raise PermissionDenied
    row = get_object_or_404(query(request, key), pk=pk) if pk else None
    form = register_entry_form(key, circle, row, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                save_row(request, key, form.cleaned_data.copy(), row, role, circle)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Entry saved.")
            return redirect("workspace", key=key)
    report_keys = [name for name, _, _ in REPORT_FIELDS]
    if key in ENTRY_FIRST:
        confirmed, day = ("W", "Y") if key == "poca" else ("Q", "S")
        report_keys = [confirmed, day, *report_keys]
    primary_keys = ENTRY_FIRST.get(key, tuple(field.name for field in form.visible_fields()))
    primary = [form[name] for name in primary_keys if name in form.fields]
    report_fields = [form[name] for name in report_keys if name in form.fields]
    more = [field for field in form.visible_fields() if field.name not in (*primary_keys, *report_keys)]
    return render_page(request, "register_entry.html", page=f"register-{key}", key=key,
                       register=REGISTER_TITLES[key], title="Edit entry" if row else "New entry",
                       form=form, primary=primary, report_fields=report_fields, more=more, row=row)


def remove_row(row, actor):
    row.deleted = True
    row.revision += 1
    row.save(update_fields=["deleted", "revision", "updated_at"])
    SheetAudit.objects.create(row=row, actor=actor, action="delete", revision=row.revision)


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def workspace_remove(request, key, pk):
    role, _ = permitted(request, key)
    if not can_edit_register(role):
        raise PermissionDenied
    rows = query(request, key)
    row = get_object_or_404(rows, pk=pk)
    form = RemoveEntryForm(request.POST if request.method == "POST" else None,
                           initial={"revision": row.revision})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            current = get_object_or_404(rows.select_for_update(), pk=pk)
            if current.revision != form.cleaned_data["revision"]:
                form.add_error(None, "This entry changed. Reopen it before removing it.")
            else:
                remove_row(current, request.user)
                messages.success(request, "Entry removed.")
                return redirect("workspace", key=key)
    label = LIST_COLUMNS.get(key, ((REQUIRED[key][0], ""),))[0][0]
    return render_page(request, "register_remove.html", page=f"register-{key}", key=key,
                       register=REGISTER_TITLES[key], row=row, label=row.values.get(label), form=form)


@login_required
@never_cache
@require_http_methods(['GET','POST'])
def workspace_api(request,key):
    role,circle=permitted(request,key)
    if request.method=='GET':
        rows=data(request,key)
        return JsonResponse({'schema':{**SCHEMA[key], 'columns':register_columns(key)},'rows':rows,'summary':summaries(key,rows,([circle] if circle else CIRCLES) if key!='nb' else None),'editable':can_edit_register(role),'circle':circle,'circles':[circle] if role == 'Circle User' else CIRCLES})
    if not can_edit_register(role):
        raise PermissionDenied
    try:
        payload=json.loads(request.body); changes=payload['changes']
        if not isinstance(changes,list) or not 1<=len(changes)<=500: raise ValidationError('Save between 1 and 500 rows per batch.')
        with transaction.atomic():
            for change in changes:
                action=change.get('action'); pk=change.get('id')
                if action=='create':
                    values,scope=clean(key,change.get('values'),role,circle)
                    row=SheetRow.objects.create(sheet=key,circle=scope,values=values,created_by=request.user)
                elif action in ('update','delete'):
                    row=query(request,key).select_for_update().filter(pk=pk).first()
                    if row is None: raise ValidationError('Row not available in your workspace.')
                    if row.revision!=change.get('revision'): raise ValidationError('A row was changed by another user. Reload before saving.')
                    if action == 'delete':
                        remove_row(row, request.user)
                        continue
                    row.values,row.circle=clean(key,change.get('values'),role,circle,row.values)
                    row.revision+=1; row.save()
                else: raise ValidationError('Unknown action.')
                SheetAudit.objects.create(row=row,actor=request.user,action=action,revision=row.revision)
        rows=data(request,key)
        return JsonResponse({'rows':rows,'summary':summaries(key,rows,([circle] if circle else CIRCLES) if key!='nb' else None)})
    except (ValidationError,ValueError,TypeError,KeyError,AttributeError) as exc:
        return JsonResponse({'error':'; '.join(exc.messages) if isinstance(exc,ValidationError) else 'Invalid request.'},status=400)

@login_required
@never_cache
@require_http_methods(['GET','POST'])
def workspace_export(request,key):
    from .exports import response, section
    role,circle=permitted(request,key)
    params=request.POST if request.method=='POST' else request.GET
    rows=data(request,key); title=REGISTER_TITLES[key]; fmt=params.get('format','xlsx')
    if params.get('view')=='summary':
        summary=summaries(key,rows,([circle] if circle else CIRCLES) if key!='nb' else None)
        sections=[section(title+' - Summary',summary['columns'],summary['rows'])]
        sections += [section(t['title'],t['columns'],t['rows']) for t in summary['extra']]
        return response(request,title+' Summary',sections,fmt,'Full permitted live summary of saved records.')
    columns=register_columns(key); valid={c['key'] for c in columns}
    try:
        filters=json.loads(params.get('filters','{}'))
        if not isinstance(filters,dict) or any(k not in valid or not isinstance(v,str) or len(v)>3000 for k,v in filters.items()): raise ValueError
    except (ValueError,TypeError): return HttpResponseBadRequest('Invalid filters.')
    search=params.get('search','').casefold()[:3000]
    def val(r,k): return str(r['values'].get(k,'')).casefold()
    rows=[r for r in rows if (not search or any(search in val(r,k) for k in valid)) and all(v.casefold() in val(r,k) for k,v in filters.items())]
    sort=params.get('sort','')
    def natural(v): return [(0,int(x)) if x.isascii() and x.isdigit() else (1,x) for x in re.split(r'(\d+)',v)]
    rows.sort(key=lambda r:(r['circle'].casefold(),r['id']))
    if sort in valid: rows.sort(key=lambda r:natural(val(r,sort)),reverse=params.get('dir')=='-1')
    # A unique report row identifier stays visible in each wide PDF column group.
    labels=['Report row']+[c['label'] for c in columns]
    items=[[i]+[r['values'].get(c['key'],'') for c in columns] for i,r in enumerate(rows,1)]
    note='Saved records only; all columns included. '+('Current search/column filters applied. ' if search or any(filters.values()) else '')+('Sorted by '+next(c['label'] for c in columns if c['key']==sort) if sort in valid else 'Sorted by circle, then record ID.')
    return response(request,title,[section(title,labels,items)],fmt,note)
