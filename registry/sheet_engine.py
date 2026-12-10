"""Server-owned workbook calculations. No evaluation of user-entered formulas."""
import json
from pathlib import Path
from collections import Counter
from datetime import date
from django.utils import timezone

SCHEMA=json.loads(Path(__file__).with_name('sheet_schema.json').read_text())
CIRCLES=['ACC','AHTC','AMLC','CBC','CCC']

def norm(v): return str(v or '').strip().casefold()
def yes(v): return norm(v)=='yes'
def missing(v): return norm(v) in ('','nil')
def year(v):
    try: return str(date.fromisoformat(v).year)
    except (ValueError,TypeError): return ''

def calculate(key, rows):
    """Rows ordered by stable database ID; calculations precede filtering/sorting."""
    seen=Counter(); arrest_seen=Counter()
    groups=Counter((r['circle'],norm(r['values'].get('G'))) for r in rows) if key=='nova' else Counter()
    arrests=Counter((r['circle'],norm(r['values'].get('G'))) for r in rows if yes(r['values'].get('Q'))) if key=='nova' else Counter()
    result=[]
    for i,r in enumerate(rows,1):
        v=dict(r['values']); c=r['circle'];
        if key!='nb': v['A']=str(i)
        if key=='poca':
            f=str(v.get('F','')).strip(); k=(c,norm(f)); seen[k]+=1
            v['G']='Empty' if not f else 'CNIC Missing' if norm(f)=='nil' else 'Wrong' if len(f)!=13 or not f.isascii() or not f.isdigit() else 'Duplicate' if seen[k]>1 else 'Correct'
            v['Q']=year(v.get('P')); v['Z']=year(v.get('Y'))
            v['X']='CNIC Missing' if missing(f) else 'Single'
            v['AJ']='Empty' if not norm(v.get('AH')) else ('Wrong' if yes(v.get('W')) else 'Correct') if yes(v.get('AH')) else ''
            v['AM']='Empty' if not norm(v.get('AK')) else ('Wrong' if yes(v.get('AH')) or yes(v.get('W')) else 'Correct') if yes(v.get('AK')) else ''
        elif key=='nova':
            f=norm(v.get('G')); k=(c,f); seen[k]+=1
            # Missing identifiers are treated as separate records, not a single person.
            v['H']='CNIC Missing' if missing(f) else 'Duplicate' if groups[k]>1 else 'Single'
            arrested=yes(v.get('Q')); arrest_seen[k]+=int(arrested)
            v['R']='Empty' if not arrested else 'CNIC Missing' if missing(f) else 'Duplicate Arrest' if arrests[k]>1 else 'Single Arrest'
            v['T']=year(v.get('S')); v['Y']=int(arrested and (missing(f) or arrest_seen[k]==1))
            v['Z']=0 if missing(f) else groups[k]-1 if seen[k]==1 else 0
            v['AA']=int(missing(f) or seen[k]==1)
        result.append({**r,'values':v})
    return result

def summaries(key,rows,scope=None):
    columns=[]; out=[]
    if key=='poca':
        columns=['Circle','PO at Large','Missing CNIC of PO','Available CNIC of PO','CA at Large','Missing CNIC of CA','Available CNIC of CA','Total at Large','PO Arrested','CA Arrested','Total Arrested','PO Deleted Through Court','PO Removal','CA Removal','Total Removal','Overall rows','FIA arrests','Police arrests','NOVA alerts','Intel support']
        for c in sorted(set(scope or []) | {r['circle'] for r in rows}):
            data=[r['values'] for r in rows if r['circle']==c]
            def count(cat=None,condition=lambda v:True): return sum((not cat or norm(v.get('C'))==cat) and condition(v) for v in data)
            def large(v): return norm(v.get('T'))=='at large' and not any(yes(v.get(x)) for x in ('W','AH','AK'))
            def arrest(v): return yes(v.get('W'))
            po=count('po',large); ca=count('ca',large); pa=count('po',arrest); aa=count('ca',arrest); pr=count('po',lambda v:v.get('AM')=='Correct'); cr=count('ca',lambda v:v.get('AM')=='Correct')
            out.append([c,po,count('po',lambda v:large(v) and missing(v.get('F'))),count('po',lambda v:large(v) and not missing(v.get('F'))),ca,count('ca',lambda v:large(v) and missing(v.get('F'))),count('ca',lambda v:large(v) and not missing(v.get('F'))),po+ca,pa,aa,pa+aa,count('po',lambda v:v.get('AJ')=='Correct'),pr,cr,pr+cr,len(data),count(None,lambda v:arrest(v) and 'fia' in norm(v.get('AA'))),count(None,lambda v:arrest(v) and 'police' in norm(v.get('AA'))),count(None,lambda v:yes(v.get('AB'))),count(None,lambda v:yes(v.get('AC')))])
    elif key=='nova':
        columns=['Circle','Total NOVA Alerts','Duplicate Alerts','Net Alerts','Arrests']
        for c in sorted(set(scope or []) | {r['circle'] for r in rows}):
            data=[r['values'] for r in rows if r['circle']==c]; out.append([c,len(data),sum(v['Z'] for v in data),sum(v['AA'] for v in data),sum(v['Y'] for v in data)])
    elif key=='ib':
        columns=['Circle','Total requisitions',"Today's requisitions"]
        today=timezone.localdate().isoformat()
        for c in sorted(set(scope or []) | {r['circle'] for r in rows}):
            data=[r['values'] for r in rows if r['circle']==c]; out.append([c,len(data),sum(v.get('F')==today for v in data)])
    else:
        columns=['Circle','Total entries']; out=[[c,len([r for r in rows if r['circle']==c])] for c in sorted(set(scope or []) | {r['circle'] for r in rows})]
    totals=['TOTAL']+[sum(r[i] for r in out) for i in range(1,len(columns))]
    extra=[]
    if key=='ib':
        types=['CDR','Location','SIM Details','IMEI Details','Subscriber Details','Verisys','Family Tree','Locator']
        extra=[{'title':'Data / Facility Requisitioned','columns':['Type','Requisitions'],'rows':[[t,sum(norm(t) in norm(r['values'].get('E')) for r in rows)] for t in types]}, {'title':'Officer-wise Requisitions','columns':['Officer','Designation','Requisitions'],'rows':[[a,b,n] for (a,b),n in sorted(Counter((r['values'].get('J',''),r['values'].get('K','')) for r in rows if r['values'].get('J')).items())]}]
    return {'columns':columns,'rows':out+[totals],'extra':extra}
