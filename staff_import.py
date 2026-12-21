"""Account import: only new accounts, all rows committed together by the caller."""
import base64
import datetime
import io
import zipfile

OLD_HEADINGS = ['Mã nhân viên','Họ và tên','Bộ phận','Nhóm','Vai trò','Mật khẩu',
            'Ngày bắt đầu','Tuần 1','Tuần 2','Tuần 3','Tuần 4']
HEADINGS = OLD_HEADINGS[:7]+["Ca hiện tại"]
ROLES = {'nhân viên':'employee','employee':'employee','supervisor':'supervisor','sup':'supervisor',
         'head of':'head','head':'head'}


def template():
    import xlsxwriter
    buf=io.BytesIO()
    book=xlsxwriter.Workbook(buf,{'in_memory':True})
    sh=book.add_worksheet('Nhân sự')
    hd=book.add_format(dict(bold=True,bg_color='#15304F',font_color='white',valign='vcenter'))
    text=book.add_format({'num_format':'@'})
    dt=book.add_format({'num_format':'dd/mm/yyyy'})
    sh.write_row(0,0,HEADINGS,hd)
    sh.set_row(0,29)
    sh.freeze_panes(1,2)
    for i,w in enumerate([20,29,22,20,19,24,21,18]):
        sh.set_column(i,i,w,dt if i==6 else text)
    sh.data_validation('E2:E501',{'validate':'list','source':['Nhân viên','Supervisor','Head of']})
    sh.data_validation('H2:H501',{'validate':'list','source':['C1','C2','HC1','HC2']})
    info=book.add_worksheet('Hướng dẫn')
    info.set_column('A:A',113)
    info.write('A1','CHẤM CÔNG   /   NHẬP TÀI KHOẢN',hd)
    info.set_row(0,30)
    for i,s in enumerate([
        'Điền vào trang Nhân sự, giữ nguyên tiêu đề. Mỗi dòng tạo một tài khoản mới. Tối đa 500 tài khoản.',
        'Mã gồm chữ không dấu, số, gạch ngang hoặc gạch dưới. Nhập dạng văn bản để giữ số 0 đầu mã.',
        'Mật khẩu riêng 6–128 ký tự. Giữ kín và xóa bản chứa mật khẩu sau khi bàn giao tài khoản.',
        'Nhập cùng tên nhóm và bộ phận cho người cùng nhóm. Head of quản lý theo bộ phận.',
        'Ngày bắt đầu theo dd/mm/yyyy. Chu kỳ tính từ Thứ Hai của tuần đó. Bỏ trống ngày để dùng tuần hiện tại.',
        'C1 06:00–14:30, C2 14:30–23:00, HC1 08:00–17:30, HC2 08:00–16:30.',
        'Chỉ chọn ca hiện tại. C1 và C2 tự đổi mỗi Thứ Hai. HC1 và HC2 cố định. Để trống mặc định HC1.',
        'Head of không cần khai ca. Nếu có lỗi, cả tệp sẽ chưa được nhập.'],1):
        info.write(i,0,s)
        info.set_row(i,24)
    book.close()
    return buf.getvalue()


def read_staff(payload):
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise ValueError('Cài openpyxl trên máy chạy ứng dụng để nhập Excel.')
    try:
        raw=base64.b64decode(payload,validate=True)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if len(z.infolist())>400 or sum(x.file_size for x in z.infolist())>24000000:
                raise ValueError
        wb=load_workbook(io.BytesIO(raw),read_only=True,keep_links=False)
        try:
            sh=wb.worksheets[0]
            if (sh.max_row or 0)>501: raise ValueError
            sh.reset_dimensions()
            rows=list(sh.iter_rows(max_row=502,max_col=len(OLD_HEADINGS),values_only=True))
        finally:
            wb.close()
    except Exception:
        raise ValueError('Không đọc được tệp. Dùng mẫu .xlsx và bỏ bảo vệ bằng mật khẩu.')
    if not rows or list(rows[0]) not in (OLD_HEADINGS,HEADINGS+[None]*3):
        raise ValueError('Sai tiêu đề. Vui lòng dùng mẫu Excel trong Tài khoản.')
    if len(rows)>501:
        raise ValueError('Tối đa 500 dòng dữ liệu mỗi lần.')
    results=[]
    for n,row in enumerate(rows[1:],2):
        if not any(x is not None and str(x).strip() for x in row):
            continue
        vals=[str(x).strip() if x is not None else '' for x in row]
        uid,name,dept,team,r,pw,since,*codes=vals
        if isinstance(row[6],datetime.date):
            since=row[6].strftime('%Y-%m-%d')
        elif '/' in since:
            try:
                since=datetime.datetime.strptime(since,'%d/%m/%Y').date().isoformat()
            except ValueError:
                raise ValueError(f'Dòng {n} có ngày không hợp lệ.')
        legacy=list(rows[0])==OLD_HEADINGS
        seq=','.join(c.upper() for c in codes).rstrip(',') if legacy else ''
        if not legacy and any(codes[1:]):
            raise ValueError(f'Dòng {n} chỉ cần một ca hiện tại.')
        results.append((n,dict(id=uid,name=name,dept=dept,team=team,role=ROLES.get(r.lower(),''),
                               pw=pw,date=since,seq=seq,current='' if legacy else codes[0].upper())))
    if not results:
        raise ValueError('Tệp chưa có nhân viên.')
    return results
