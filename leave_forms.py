"""Filtered leave register and printable forms for a single month."""
from io import BytesIO
from attendance_report import STATUS

KINDS = {
    'AL': 'AL / ANL · Nghỉ phép năm', 'SL': 'SL · Nghỉ ốm',
    'ML': 'ML / MAT · Nghỉ thai sản', 'UL': 'UL · Nghỉ không lương',
    'PH': 'PH · Nghỉ lễ', 'BL': 'BL · Nghỉ công tác',
    'EO': 'EO · Về sớm', 'L': 'L · Đi muộn'
}
LEGACY='Chưa phân loại'


def filtered(data, params):
    users={p['id']:p for p in data['people']}
    fields=('team','dept','person','kind','status','code','from','to')
    f={k:params.get(k,'') for k in fields}
    first=f['from'] or data['plan'][0]['date']
    last=f['to'] or data['plan'][-1]['date']
    dates={d['date'] for d in data['plan']}
    if first not in dates or last not in dates or first>last:
        raise ValueError('Khoảng ngày phải nằm trong tháng đang xem.')
    rows=[]
    for x in data['shifts']:
        u=users[x['uid']]
        day=x['start'][:10]
        code=data['roster'][u['id']][int(day[-2:])-1]
        attrs=dict(team=u['team'],dept=u['dept'],person=u['id'],kind=x['kind'] or 'old',
                   status=x['status'],code=code)
        if first<=day<=last and all(not f[k] or f[k]==v for k,v in attrs.items()):
            rows.append((x,u,code))
    if not rows:
        raise ValueError('Không có đơn phù hợp trong phạm vi của bạn.')
    return sorted(rows,key=lambda item:(item[0]['start'],item[1]['id']))


def export_forms(data):
    import xlsxwriter
    buf=BytesIO()
    wb=xlsxwriter.Workbook(buf,{'in_memory':True,'strings_to_formulas':False,'strings_to_urls':False})
    summary=wb.add_worksheet('Danh sách đơn')
    forms=wb.add_worksheet('Đơn in A4')
    for sh in (summary,forms):
        sh.hide_gridlines(2)
        sh.set_paper(9)
        sh.set_margins(.35,.35,.5,.55)
        sh.set_footer('&LChấm công    /    '+data['month']+'&RTrang &P / &N')
    summary.set_landscape()
    summary.fit_to_pages(1,0)
    summary.freeze_panes(4,3)
    summary.repeat_rows(0,3)
    def fmt(bg='#FFFFFF',fg='#173250',size=11,bold=False,align='left',**kw):
        return wb.add_format(dict(font_name='Calibri',font_size=size,bold=bold,align=align,
                                  valign='vcenter',bg_color=bg,font_color=fg,text_wrap=True,**kw))
    title=fmt('#16334E','#FFFFFF',17,True,'center')
    accent=fmt('#076B60','#FFFFFF',11,True,'center')
    key=fmt('#E9F1F8','#284663',11,True,indent=1)
    body=[fmt(bg,indent=1) for bg in ('#FFFFFF','#F3F7FA')]
    amount=fmt('#E0F5ED','#065547',11,True,'center',num_format='0.00')
    signature=fmt(bold=True,align='center')
    centered=fmt(align='center')
    rows=data['entries']
    summary.merge_range(0,0,0,13,'DANH SÁCH ĐƠN NGHỈ PHÉP    /    '+data['month'],title)
    summary.merge_range(1,0,1,13,f"{len(rows)} đơn    •    Xuất bởi {data['me']['name']}    •    {data['stamp']} GMT+7",key)
    summary.merge_range(2,0,2,13,'Trang Đơn in A4 sắp theo thứ tự dưới đây. Chỉ đơn đã duyệt được trừ giờ công dự kiến.',body[0])
    summary.set_row(0,38)
    summary.set_row(1,26)
    summary.set_row(2,22)
    summary.set_row(3,30)
    for j,w in enumerate((10,14,26,21,18,16,9,12,12,29,10,20,20,32)):
        summary.set_column(j,j,w)
    summary.write_row(3,0,['Đơn','Mã NV','Họ tên','Bộ phận','Nhóm','Ngày','Ca','Từ','Đến','Loại phép','Giờ','Trạng thái','Xử lý bởi','Lý do trả lại'],accent)
    summary.autofilter(3,0,len(rows)+3,13)
    forms.set_portrait()
    forms.set_column(0,7,10)
    forms.center_horizontally()
    forms.set_print_scale(90)
    stride=18
    for i,(x,u,code) in enumerate(rows):
        day='/'.join(x['start'][:10].split('-')[::-1])
        start,end=x['start'][11:16],x['finish'][11:16]
        label=KINDS.get(x['kind'],LEGACY)
        handler=x['head'] or x['supervisor'] or '—'
        status=STATUS[x['status']]
        summary.set_row(4+i,45)
        summary.write_row(4+i,0,[x['num'],u['id'],u['name'],u['dept'],u['team'],day,code,start,end,label,x['minutes']/60,status,handler,x['reason']],body[i%2])
        summary.write_number(4+i,10,x['minutes']/60,amount)
        r=i*stride
        def line(offset,text,style,height):
            forms.set_row(r+offset,height)
            forms.merge_range(r+offset,0,r+offset,7,text,style)
        line(0,'ĐƠN XIN NGHỈ PHÉP',title,46)
        line(1,f"Mã đơn {x['num']}     •     {status}",accent,30)
        fields=[('Người đề nghị',u['name']+'  ·  '+u['id']),('Bộ phận',u['dept']),('Nhóm',u['team']),
                ('Loại phép',label),('Ngày nghỉ',day+'  ·  '+code),('Giờ nghỉ',start+' – '+end),
                ('Thời lượng',f"{x['minutes']//60} giờ {x['minutes']%60:02d} phút"),('Mã người xử lý',handler)]
        for j,(k,v) in enumerate(fields,2):
            forms.set_row(r+j,37)
            forms.merge_range(r+j,0,r+j,1,k,key)
            forms.merge_range(r+j,2,r+j,7,v,body[j%2])
        line(10,'Lý do trả lại',key,25)
        line(11,x['reason'] or '—',body[0],90)
        for a,b,t in [(0,3,'Người đề nghị'),(4,7,'Head of' if u['role']=='supervisor' else 'Supervisor')]:
            forms.merge_range(r+13,a,r+13,b,t,signature)
            forms.merge_range(r+14,a,r+14,b,'Ký và ghi rõ họ tên',centered)
        forms.set_row(r+13,25)
        forms.set_row(r+14,23)
        forms.set_row(r+15,60)
        line(16,'Trạng thái tại thời điểm xuất    ·    '+data['stamp'],centered,25)
    forms.set_h_pagebreaks([stride*i for i in range(1,len(rows))])
    forms.print_area(0,0,stride*len(rows)-1,7)
    wb.close()
    return buf.getvalue()
