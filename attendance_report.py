"""Excel export of one authorized team's monthly schedule."""
from rotation import duration
from collections import defaultdict
from datetime import date
from io import BytesIO

STATUS = {'done':'Đã duyệt','pending':'Chờ Supervisor','review':'Chờ Head of','returned':'Trả lại'}


def export_excel(data):
    try:
        import xlsxwriter
    except ImportError:
        raise ValueError('Cần cài XlsxWriter trên máy chạy ứng dụng. Xem README.md.')
    from xlsxwriter.utility import xl_col_to_name
    people, plan = data['people'], data['plan']
    codes, roster = data['codes'], data['roster']
    team = people[0]['team']
    period = data['month'][5:] + '/' + data['month'][:4]
    names = {p['id']: p['name'] for p in people}
    used = defaultdict(int)
    waiting = defaultdict(int)
    for x in data['shifts']:
        if x['status']=='done':
            used[x['uid'],x['start'][:10]] += x['minutes']
        elif x['status'] in ('pending','review'):
            waiting[x['uid']] += 1
    buf = BytesIO()
    wb = xlsxwriter.Workbook(buf, {'in_memory':True,'strings_to_formulas':False,'strings_to_urls':False})
    wb.set_properties({'title':f'Bảng công {team} • {period}', 'author':'Chấm công'})
    navy, teal, grey, white = '#142D4A','#087B70','#526680','#FFFFFF'

    def style(bg=white, fg=navy, size=10, bold=False, align='center', **kw):
        return wb.add_format(dict(font_name='Calibri',font_size=size,bold=bold,font_color=fg,
                                  bg_color=bg,align=align,valign='vcenter',**kw))
    title = style(navy,white,18,True,'left',indent=1)
    meta = style('#E9F0F9',navy,11,True,'left',indent=1,text_wrap=True)
    note = style('#F2F6FA',grey,10,False,'left',indent=1,text_wrap=True)
    header = style(teal,white,10,True,text_wrap=True)
    weekend = style('#475B76',white,10,True,text_wrap=True)
    total = style(navy,white,11,True,num_format='#,##0.00')
    sign = style(white,navy,11,True)
    off = style('#E4EAF2',grey,9)
    holiday = style('#ECE7FF','#5D4196',9,True)
    partial = style('#FFEDD1','#954C09',10,True,num_format='0.00')
    hours_fmt = [style(c,teal,10,True,num_format='#,##0.00') for c in ['#E2F6F0','#D8F0EB']]
    body = [style(c) for c in [white,'#F2F6FA']]
    nums = [style(c,num_format='0.00') for c in [white,'#F2F6FA']]
    left = [style(c,align='left',indent=1,text_wrap=True) for c in [white,'#F2F6FA']]
    shifts_fmt = {k:style(bg,fg,10,True) for k,bg,fg in [
        ('C1','#DAF4ED',teal),('C2','#DEEBFF','#234EAA'),
        ('HC1','#FFF1D6','#875213'),('HC2','#EEE6FF','#6744A0')]}
    def sheet(name, heading, widths, info, wide=False):
        sh = wb.add_worksheet(name)
        last = len(widths)-1
        sh.hide_gridlines(2)
        sh.set_tab_color(teal if not wide else '#325EB6')
        sh.set_landscape()
        sh.set_paper(8 if wide else 9)
        sh.fit_to_pages(1,0)
        sh.repeat_rows(0,4)
        sh.set_margins(.28,.28,.45,.55)
        sh.set_footer('&LChấm công    /    '+period+'&RTrang &P / &N')
        sh.set_zoom(85 if wide else 95)
        for i,w in enumerate(widths):
            sh.set_column(i,i,w)
        for i,(v,fmt,height) in enumerate([
            ('CHẤM CÔNG     /     '+heading+'     •     '+period,title,38),
            (people[0]['dept']+'     /     '+team+'      •      '+str(len(people))+' nhân viên',meta,32),
            (info,note,29),
            ('Xuất bởi '+data['me']['name']+'  ('+data['me']['id']+')    ·    '+data['stamp']+'  GMT+7    ·    Giờ dự kiến theo lịch, chưa xác nhận có mặt.',note,26)]):
            sh.merge_range(i,0,i,last,v,fmt)
            sh.set_row(i,height)
        sh.freeze_panes(5,2)
        sh.set_row(4,34)
        sh.set_default_row(23)
        return sh

    summary = sheet('Tổng hợp','TỔNG HỢP CHẤM CÔNG',[16,31,14,14,14,14,14,14,16,16,15],
                    'Bốn cột ca tính theo số ngày phân công, gồm cả ngày nghỉ phép. Giờ dự kiến chỉ trừ phép đã duyệt.')
    summary.write_row(4,0,['Mã NV','Họ và tên','Ca 1','Ca 2','HC1','HC2','Ngày lịch','Giờ chuẩn','Giờ phép','Giờ dự kiến','Đơn chờ'],header)
    grids = []
    for name,heading,info in [
        ('Giờ công','GIỜ LÀM DỰ KIẾN','Ô cam có nghỉ phép đã duyệt. CN = Chủ nhật   •   CT = nghỉ công ty   •   Đơn vị tính là giờ.'),
        ('Lịch ca','PHÂN CA','   •   '.join(k+' '+v[0]+'–'+v[1] for k,v in codes.items()))]:
        sh=sheet(name,heading,[14,28]+[7.8]*len(plan)+[13],info,True)
        sh.write_row(4,0,['Mã NV','Họ và tên'],header)
        for j,d in enumerate(plan,2):
            dt=date.fromisoformat(d['date'])
            sh.write(4,j,dt.strftime('%d')+'\n'+('T2','T3','T4','T5','T6','T7','CN')[dt.weekday()],header if d['minutes'] else weekend)
        sh.write(4,len(plan)+2,'Tổng giờ' if not grids else 'Ngày lịch',header)
        grids.append(sh)
    end=xl_col_to_name(len(plan)+1)
    totals=[0]*9
    daily=[0]*len(plan)
    for row,p in enumerate(people,5):
        uid=p['id']
        alt=row%2
        for sh in [summary]+grids:
            sh.set_row(row,32 if len(p['name'])<40 else 64)
            sh.write(row,0,uid,body[alt])
            sh.write(row,1,p['name'],left[alt])
        counts=defaultdict(int)
        scheduled=leave=0
        for j,d in enumerate(plan,2):
            key=d['date']
            if not d['minutes']:
                for sh in grids:
                    sh.write(row,j,'CT' if d['holiday'] else 'CN',holiday if d['holiday'] else off)
                continue
            code=roster[uid][j-2]
            counts[code]+=1
            scheduled+=duration(code)
            mins=used[uid,key]
            leave+=mins
            value=(duration(code)-mins)/60
            daily[j-2]+=value
            grids[0].write_number(row,j,value,partial if mins else nums[alt])
            grids[1].write(row,j,code,shifts_fmt.get(code,body[alt]))
        n=row+1
        values=[counts[k] for k in codes]+[sum(counts.values()),scheduled/60,leave/60,(scheduled-leave)/60,waiting[uid]]
        for j,value in enumerate(values,2):
            totals[j-2]+=value
            if j==9:
                summary.write_formula(row,j,f'=H{n}-I{n}',hours_fmt[alt],value)
            elif j==6:
                summary.write_formula(row,j,f'=SUM(C{n}:F{n})',body[alt],value)
            else:
                summary.write_number(row,j,value,nums[alt] if j in (7,8) else body[alt])
        grids[0].write_formula(row,len(plan)+2,f'=SUM(C{n}:{end}{n})',hours_fmt[alt],values[7])
        grids[1].write_number(row,len(plan)+2,values[4],body[alt])
    r=5+len(people)
    for sh,vals in [(summary,totals),(grids[0],daily+[totals[7]])]:
        sh.merge_range(r,0,r,1,'TỔNG NHÓM',total)
        sh.set_row(r,28)
        for j,value in enumerate(vals,2):
            col=xl_col_to_name(j)
            sh.write_formula(r,j,f'=SUM({col}6:{col}{r})',total,value)
    summary.autofilter(4,0,r-1,10)
    summary.print_area(0,0,r+5,10)
    for a,b,v in [(0,2,'NGƯỜI LẬP'),(3,6,'SUPERVISOR'),(7,10,'HEAD OF')]:
        summary.merge_range(r+2,a,r+2,b,v,sign)
        summary.merge_range(r+5,a,r+5,b,'Ký và ghi rõ họ tên',style(white,grey,10))
    holidays=[d['date'][8:]+'/'+d['date'][5:7]+' · '+d['holiday'] for d in plan if d['holiday']]
    for i,v in enumerate(holidays):
        grids[1].merge_range(r+1+i,0,r+1+i,len(plan)+2,v,note)
    from leave_forms import KINDS,LEGACY
    detail=sheet('Nghỉ phép','CHI TIẾT NGHỈ PHÉP',[15,30,17,11,11,11,12,24,19,17,30],
                 'Tính trọn khung ca, kể cả giờ nghỉ giữa ca. Đơn V3 giữ nguyên số giờ đã ghi. Đơn chờ duyệt và đơn trả lại không giảm giờ dự kiến.')
    detail.write_row(4,0,['Mã NV','Họ và tên','Ngày','Ca','Từ','Đến','Giờ phép','Trạng thái','Supervisor','Head of','Loại phép'],header)
    for i,x in enumerate(sorted(data['shifts'],key=lambda x:(x['start'],x['uid'])),5):
        uid=x['uid']
        day=x['start'][:10]
        detail.set_row(i,32)
        detail.write_row(i,0,[uid,names[uid],'/'.join(reversed(day.split('-'))),roster[uid][int(day[8:])-1],
                     x['start'][11:16],x['finish'][11:16],x['minutes']/60,STATUS[x['status']],x['supervisor'],x['head'],KINDS.get(x['kind'],LEGACY)],body[i%2])
        detail.write_number(i,6,x['minutes']/60,nums[i%2])
        detail.write(i,1,names[uid],left[i%2])
    if data['shifts']:
        detail.autofilter(4,0,len(data['shifts'])+4,10)
    else:
        detail.merge_range(5,0,5,10,'Không phát sinh đơn nghỉ phép trong tháng.',note)
    wb.close()
    return buf.getvalue()
