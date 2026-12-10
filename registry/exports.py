"""Authorized report rendering. Values are snapshots, never executable formulas."""
import io
import math
import re
from datetime import date, datetime
from xml.sax.saxutils import escape
from pathlib import Path

import xlsxwriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, LongTable, TableStyle, Spacer, PageBreak
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

NAVY='#17344D'; TEAL='#127D83'; PALE='#EAF4F4'; INK='#21374B'

def section(title, columns, rows, repeat=1):
    return dict(title=title, columns=list(columns), rows=[list(r) for r in rows], repeat=repeat)

def clean(value):
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', str(value if value is not None else ''))

def make_xlsx(title, sections, scope, stamp, note):
    stream=io.BytesIO()
    book=xlsxwriter.Workbook(stream, {'strings_to_formulas':False, 'strings_to_urls':False, 'strings_to_numbers':False})
    title_fmt=book.add_format({'bold':True,'font_size':19,'font_color':'white','bg_color':NAVY,'valign':'vcenter'})
    meta_fmt=book.add_format({'font_color':INK,'bg_color':PALE,'text_wrap':True,'valign':'vcenter'})
    head=book.add_format({'bold':True,'font_color':'white','bg_color':TEAL,'text_wrap':True,'valign':'vcenter','border':1,'border_color':'#FFFFFF'})
    body=[book.add_format({'font_color':INK,'bg_color':bg,'text_wrap':True,'valign':'top','bottom':1,'bottom_color':'#DDE7EC'}) for bg in ('#FFFFFF','#F0F5F8')]
    total=book.add_format({'bold':True,'bg_color':'#D6EBEA','font_color':NAVY,'text_wrap':True,'top':1,'top_color':TEAL})
    used=set()
    for i,s in enumerate(sections,1):
        name=re.sub(r'[\[\]:*?/\\]',' ',s['title']).strip()[:31] or 'Report'; original=name; j=2
        while name.casefold() in used: name=original[:27]+f' {j}'; j+=1
        used.add(name.casefold()); ws=book.add_worksheet(name); ws.hide_gridlines(2); ws.set_tab_color(TEAL)
        n=len(s['columns']); end=max(n-1,1)
        ws.merge_range(0,0,0,end,clean(s['title']),title_fmt); ws.set_row(0,33)
        ws.merge_range(1,0,1,end,f'FIA | POCA & NOVA  •  Scope: {scope}  •  {stamp} PKT',meta_fmt); ws.set_row(1,30)
        ws.merge_range(2,0,2,end,f'{len(s["rows"])} row(s)  |  {note}  |  Restricted / official use',meta_fmt); ws.set_row(2,34)
        widths=[]
        for c,h in enumerate(s['columns']):
            samples=[len(clean(r[c])) for r in s['rows'][:300] if c<len(r)]
            width=min(43,max(12, min(32,len(h)*.65+3), min(43,max(samples,default=0)*.7+3)))
            widths.append(width); ws.set_column(c,c,width); ws.write_string(4,c,clean(h),head)
        ws.set_row(4,min(105,max(32,max(math.ceil(len(h)/max(9,w*.9)) for h,w in zip(s['columns'],widths))*15)))
        for r_idx,row in enumerate(s['rows'],5):
            fmt=total if row and row[0]=='TOTAL' else body[(r_idx-5)%2]
            for c,v in enumerate(row):
                if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v): ws.write_number(r_idx,c,v,fmt)
                else: ws.write_string(r_idx,c,clean(v),fmt)
            lines=max((sum(max(1,math.ceil(len(line)/max(8,widths[c]*.9))) for line in clean(v).split('\n')) for c,v in enumerate(row)),default=1)
            ws.set_row(r_idx,min(409,max(20,lines*15+4)))
        last=4+len(s['rows']); filter_end=last-1 if s['rows'] and s['rows'][-1][0]=='TOTAL' else last
        if filter_end>4: ws.autofilter(4,0,filter_end,n-1)
        ws.freeze_panes(5,min(s['repeat'],n)); ws.set_landscape(); ws.set_paper(8); ws.fit_to_pages(1,0); ws.repeat_rows(0,4)
        ws.set_footer('&LRestricted / official use&RPage &P of &N')
    book.close(); return stream.getvalue()

def make_pdf(title,sections,scope,stamp,note):
    stream=io.BytesIO(); size=landscape(A3); margin=35; available=size[0]-2*margin-12
    font='Helvetica'; bold='Helvetica-Bold'
    for folder in (Path('/usr/share/fonts/truetype/dejavu'),):
        try:
            pdfmetrics.registerFont(TTFont('ExportSans',str(folder/'DejaVuSans.ttf'))); pdfmetrics.registerFont(TTFont('ExportSansBold',str(folder/'DejaVuSans-Bold.ttf'))); font='ExportSans'; bold='ExportSansBold'; break
        except Exception: pass
    styles={
        'title':ParagraphStyle('title',fontName=bold,fontSize=19,leading=24,textColor=colors.HexColor(NAVY),spaceAfter=7),
        'meta':ParagraphStyle('meta',fontName=font,fontSize=9,leading=13,textColor=colors.HexColor(INK)),
        'head':ParagraphStyle('head',fontName=bold,fontSize=9,leading=12,textColor=colors.white,splitLongWords=True),
        'body':ParagraphStyle('body',fontName=font,fontSize=9,leading=12,textColor=colors.HexColor(INK),splitLongWords=True),
        'total':ParagraphStyle('total',fontName=bold,fontSize=9,leading=12,textColor=colors.HexColor(NAVY),splitLongWords=True),
    }
    def p(v,style): return Paragraph(escape(clean(v)).replace('\n','<br/>') or '&#160;',styles[style])
    story=[]
    for s in sections:
        n=len(s['columns']); repeat=min(s['repeat'],n); fixed=list(range(repeat)); rest=list(range(repeat,n)); step=max(1,9-repeat)
        bands=[fixed+rest[i:i+step] for i in range(0,len(rest),step)] or [fixed]
        for ix,indices in enumerate(bands,1):
            if story: story.append(PageBreak())
            story += [p(s['title']+ (f' | Column group {ix} of {len(bands)}' if len(bands)>1 else ''),'title'),p(f'Scope: {scope}  |  {stamp} PKT  |  {len(s["rows"])} rows','meta'),p(note+('  |  Match groups by report row number.' if len(bands)>1 else ''),'meta'),Spacer(1,10)]
            if not s['rows']: story.append(p('No matching records.','meta')); continue
            weights=[min(2.5,max(.7,len(s['columns'][i])/24)) for i in indices]
            widths=[available*w/sum(weights) for w in weights]
            data=[[p(s['columns'][i],'head') for i in indices]]
            for row in s['rows']:
                data.append([p(row[i], 'total' if row[0]=='TOTAL' else 'body') for i in indices])
            table=LongTable(data,colWidths=widths,repeatRows=1,splitByRow=1,splitInRow=1,hAlign='LEFT')
            commands=[('BACKGROUND',(0,0),(-1,0),colors.HexColor(TEAL)),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F0F5F8')]),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#D4E0E7')),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]
            if s['rows'][-1][0]=='TOTAL': commands.append(('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#D6EBEA')))
            table.setStyle(TableStyle(commands)); story.append(table)
    def frame(c,doc):
        c.setFont(bold,10); c.setFillColor(colors.HexColor(NAVY)); c.drawString(margin,size[1]-24,'FIA  |  POCA & NOVA MANAGEMENT SYSTEM'); c.setStrokeColor(colors.HexColor(TEAL)); c.line(margin,size[1]-30,size[0]-margin,size[1]-30)
        c.setFont(font,8); c.drawString(margin,22,'Restricted / official use'); c.drawRightString(size[0]-margin,22,f'Page {doc.page}')
    doc=SimpleDocTemplate(stream,pagesize=size,leftMargin=margin,rightMargin=margin,topMargin=46,bottomMargin=40,title=title,author='FIA POCA & NOVA Management System')
    doc.build(story,onFirstPage=frame,onLaterPages=frame); return stream.getvalue()


def response(request,title,sections,fmt,note='Saved records; calculated values are server-generated.'):
    from django.http import HttpResponse, HttpResponseBadRequest
    from django.utils import timezone
    from .views import access
    if fmt not in ('pdf','xlsx'): return HttpResponseBadRequest('Choose PDF or Excel.')
    _,circle=access(request); scope=circle or 'All permitted circles'; now=timezone.localtime(); stamp=now.strftime('%d %b %Y %H:%M')
    payload=(make_pdf if fmt=='pdf' else make_xlsx)(title,sections,scope,stamp,note)
    mime='application/pdf' if fmt=='pdf' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    filename=re.sub(r'[^a-zA-Z0-9]+','-',title).strip('-')[:70] or 'POCA-report'
    res=HttpResponse(payload,content_type=mime); res['Content-Disposition']=f'attachment; filename="{filename}-{now:%Y%m%d-%H%M}.{fmt}"'; res['Cache-Control']='private, no-store'; res['X-Content-Type-Options']='nosniff'; return res
