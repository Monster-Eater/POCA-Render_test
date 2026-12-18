import json,re
from datetime import date
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import JsonResponse, Http404, HttpResponseBadRequest
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from .views import access, render_page
from .models import SheetRow,SheetAudit
from .sheet_engine import SCHEMA,CIRCLES,calculate,summaries


def permitted(request,key):
    if key not in SCHEMA: raise Http404
    role,circle=access(request)
    if key=='nb' and role not in ('Admin','Director'): raise PermissionDenied
    return role,circle, role=='Admin' or (role=='Circle User' and key!='nb')


def query(request,key):
    _,circle,_=permitted(request,key)
    qs=SheetRow.objects.filter(sheet=key,deleted=False)
    return qs.filter(circle=circle) if circle else qs


def data(request,key):
    rows=list(query(request,key).values('id','circle','values','revision'))
    return calculate(key,rows)


def clean(key,values,role,circle,previous=None):
    if not isinstance(values,dict): raise ValidationError('Invalid row values.')
    schema=SCHEMA[key]; allowed={c['key']:c for c in schema['columns'] if not c['computed']}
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
            if match is None: raise ValidationError(f'{col["label"]}: choose a valid value.')
            v=match
        result[k]=v
    ck=schema['circle']; selected=''
    if ck:
        selected=(circle or result.get(ck,'')).upper()
        if circle and ck in values and values[ck].upper()!=circle: raise ValidationError('Cannot change your assigned circle.')
        if len(selected)>80: raise ValidationError('Circle name is too long.')
        if selected not in CIRCLES and not (role=='Admin' and key in ('misc','ib','commitments') and selected): raise ValidationError('Select a valid circle.')
        result[ck]=selected
    required={'poca':['B','C','M'],'nova':['B'],'misc':['D'],'ib':['F'],'commitments':['B','D'],'nb':['A']}[key]
    if any(not result.get(k) for k in required): raise ValidationError('Required: '+', '.join(allowed[k]['label'] for k in required))
    return result,selected

@login_required
@never_cache
def workspace(request,key='poca'):
    role,circle,editable=permitted(request,key)
    return render_page(request,'workspace.html',page='workspace-'+key,key=key,schema=SCHEMA[key],editable=editable,summary_only=request.GET.get('view')=='summary')

@login_required
@never_cache
@require_http_methods(['GET','POST'])
def workspace_api(request,key):
    role,circle,editable=permitted(request,key)
    if request.method=='GET':
        rows=data(request,key)
        return JsonResponse({'schema':SCHEMA[key],'rows':rows,'summary':summaries(key,rows,([circle] if circle else CIRCLES) if key!='nb' else None),'editable':editable,'circle':circle,'circles':CIRCLES})
    if not editable: raise PermissionDenied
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
                    if action=='delete': row.deleted=True
                    else: row.values,row.circle=clean(key,change.get('values'),role,circle,row.values)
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
    _,circle,_=permitted(request,key)
    params=request.POST if request.method=='POST' else request.GET
    rows=data(request,key); schema=SCHEMA[key]; title=schema['title']; fmt=params.get('format','xlsx')
    if params.get('view')=='summary':
        summary=summaries(key,rows,([circle] if circle else CIRCLES) if key!='nb' else None)
        sections=[section(title+' - Summary',summary['columns'],summary['rows'])]
        sections += [section(t['title'],t['columns'],t['rows']) for t in summary['extra']]
        return response(request,title+' Summary',sections,fmt,'Full permitted live summary of saved records.')
    columns=schema['columns']; valid={c['key'] for c in columns}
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
