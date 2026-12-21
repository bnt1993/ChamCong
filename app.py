import calendar
import rotation
import staff_import
import leave_forms
from attendance_report import export_excel
import hashlib, secrets, time, sqlite3, json, re, webbrowser, sys, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone, timedelta
from contextlib import closing

ROOT = Path(__file__).resolve().parent
# PyInstaller extracts bundled resources into a temporary folder.
DATA_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else ROOT
DB = DATA_DIR / 'chamcong.db'
VN = timezone(timedelta(hours=7))
FIELDS = 'id,name,role,dept,team,active'
def check(ok, msg='Bạn không có quyền thực hiện thao tác này.'):
    if not ok:
        raise ValueError(msg)

def password(p, salt=None):
    check(6 <= len(p) <= 128, 'Mật khẩu cần từ 6 đến 128 ký tự.')
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),600000).hex()

def parse_date(value):
    try:
        return datetime.strptime(value,'%Y-%m-%d').date()
    except ValueError:
        raise ValueError('Chọn ngày hợp lệ.')

def closed(db, d):
    return d.weekday()==6 or db.execute('SELECT 1 FROM holidays WHERE day=?',(d.isoformat(),)).fetchone()

def month_plan(month, holidays):
    first=parse_date(month+'-01')
    return [{'date':d.isoformat(),'holiday':holidays.get(d.isoformat(),''),'sunday':d.weekday()==6,
             'minutes':0 if d.weekday()==6 or d.isoformat() in holidays else WORK_MIN}
            for d in (first+timedelta(days=j) for j in range(calendar.monthrange(first.year,first.month)[1]))]

WORK_MIN=570
def leave_period(d,p,code):
    try:
        a,b=[datetime.strptime(p[k],'%H:%M') for k in ('start','finish')]
    except (KeyError,ValueError):
        raise ValueError('Chọn giờ bắt đầu và kết thúc nghỉ.')
    lo,hi=[t.hour*60+t.minute for t in (a,b)]
    start,end=rotation.CODES[code]
    check(rotation.minute(start)<=lo<hi<=rotation.minute(end),f'Ca {code} chỉ cho nghỉ trong khoảng {start}–{end}.')
    amount=hi-lo
    return (d.isoformat()+a.strftime(' %H:%M:00'),d.isoformat()+b.strftime(' %H:%M:00'),amount)

def holiday_options(month):
    from holidays.countries.vietnam import Vietnam
    year=int(month[:4])
    if not 2000<=year<=2099:
        return []
    days=Vietnam(years=year,observed=False,language='vi')
    return [{'date':key.isoformat(),'label':label} for key,label in sorted(days.items())
            if key.isoformat().startswith(month)]

def init():
    with closing(sqlite3.connect(DB)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,name TEXT,role TEXT,dept TEXT,team TEXT,active INTEGER DEFAULT 1,pw TEXT);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid TEXT,expires INTEGER);
        CREATE TABLE IF NOT EXISTS attempts(ip TEXT,stamp INTEGER);
        CREATE TABLE IF NOT EXISTS shifts(num INTEGER PRIMARY KEY,uid TEXT,start TEXT,finish TEXT,status TEXT,reason TEXT,supervisor TEXT,head TEXT,note TEXT);
        CREATE TABLE IF NOT EXISTS history(num INTEGER,actor TEXT,stamp TEXT,event TEXT,details TEXT);
        CREATE TABLE IF NOT EXISTS holidays(day TEXT PRIMARY KEY,title TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS leaves(num INTEGER PRIMARY KEY,uid TEXT,start TEXT,finish TEXT,status TEXT,reason TEXT,supervisor TEXT,head TEXT,note TEXT,minutes INTEGER);
        CREATE TABLE IF NOT EXISTS leave_history(num INTEGER,actor TEXT,stamp TEXT,event TEXT,details TEXT);
        CREATE TABLE IF NOT EXISTS rotations(uid TEXT,since TEXT,seq TEXT,PRIMARY KEY(uid,since));
        CREATE TABLE IF NOT EXISTS overrides(uid TEXT,day TEXT,code TEXT,PRIMARY KEY(uid,day));
        CREATE TABLE IF NOT EXISTS removed(uid TEXT PRIMARY KEY,stamp TEXT);
        -- V4 employee requests already signed by a Supervisor have their final approval.
        UPDATE leaves SET status=CASE WHEN coalesce(supervisor,'')='' THEN 'pending' ELSE 'done' END
        WHERE status='review' AND uid IN (SELECT id FROM users WHERE role='employee');
        """)
        if 'kind' not in [r[1] for r in db.execute('PRAGMA table_info(leaves)')]:
            db.execute("ALTER TABLE leaves ADD COLUMN kind TEXT NOT NULL DEFAULT ''")
        db.commit()

def run(db, action, p, token, ip):
    q=db.execute
    now=int(time.time())
    uid=p.get('id','').strip().upper()
    pw=p.get('pw','')
    empty=not q('SELECT 1 FROM users LIMIT 1').fetchone()
    local=ip=='127.0.0.1'
    if action=='setup':
        check(empty and local)
        q("INSERT INTO users VALUES('ADMIN','Quản trị viên','admin','','',1,?)",(password(pw),))
        return {}
    if action=='login':
        q('DELETE FROM attempts WHERE stamp<?',(now-300,))
        if q('SELECT COUNT(*) FROM attempts WHERE ip=?',(ip,)).fetchone()[0]>=15:
            return {'error':'Thử lại sau 5 phút.'}
        row=q('SELECT pw FROM users WHERE id=? AND active=1',(uid,)).fetchone()
        if not row or not 6<=len(pw)<=128 or not secrets.compare_digest(password(pw,row[0].split(':')[0]),row[0]):
            q('INSERT INTO attempts VALUES(?,?)',(ip,now))
            return {'error':'Sai mã, mật khẩu hoặc tài khoản bị khóa.'}
        sid=secrets.token_hex(32)
        q('DELETE FROM sessions WHERE expires<=?',(now,))
        q('INSERT INTO sessions VALUES(?,?,?)',(sid,uid,now+43200))
        return {'cookie':sid}
    me=q(f'SELECT {FIELDS} FROM users WHERE active=1 AND id=(SELECT uid FROM sessions WHERE token=? AND expires>?)',(token,now)).fetchone()
    if not me and action=='state':
        return {'setup':empty and local,'waiting':empty and not local}
    check(me,'Vui lòng đăng nhập lại.')
    user,role=me['id'],me['role']
    admin=role=='admin'
    if action=='logout':
        q('DELETE FROM sessions WHERE token=?',(token,))
        return {'cookie':''}
    if action=='password':
        old=q('SELECT pw FROM users WHERE id=?',(user,)).fetchone()[0]
        check(secrets.compare_digest(password(p.get('old',''),old.split(':')[0]),old),'Mật khẩu hiện tại chưa đúng.')
        q('UPDATE users SET pw=? WHERE id=?',(password(pw),user))
        q('DELETE FROM sessions WHERE uid=?',(user,))
        return {'cookie':''}
    if action=='suggest':
        check(admin)
        month=p.get('month','')
        check(re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',month),'Tháng không hợp lệ.')
        try:
            return {'days':holiday_options(month)}
        except (ImportError,RuntimeError,NotImplementedError):
            raise ValueError('Chưa có dữ liệu gợi ý. Vẫn có thể nhập ngày nghỉ thủ công.')
    if action=='template':
        check(admin)
        return {'template':True}
    if action=='import':
        check(admin)
        items=staff_import.read_staff(p.get('file',''))
        for n,account in items:
            try:
                run(db,'create',account,token,ip)
            except ValueError as e:
                raise ValueError(f'Dòng {n} · {e} Chưa nhập tài khoản nào.')
        return {'created':len(items)}
    if action=='create':
        check(admin)
        name,dept,team,r=[p.get(k,'').strip() for k in ('name','dept','team','role')]
        check(re.fullmatch('[A-Z0-9_-]{1,32}',uid) and r in ('employee','supervisor','head') and all(0<len(s)<=80 for s in (name,dept,team)), 'Kiểm tra mã, tên, vai trò, bộ phận và nhóm.')
        check(not q('SELECT 1 FROM users WHERE id=?',(uid,)).fetchone(),'Mã nhân viên đã tồn tại.')
        q('INSERT INTO users VALUES(?,?,?,?,?,1,?)',(uid,name,r,dept,team,password(pw)))
        if r in ('employee','supervisor') and (p.get('current') or p.get('seq')):
            stamp=datetime.now(VN).strftime('%Y-%m-%d %H:%M:%S')
            rotation.change(db,dict(id=uid,kind='cycle',date=p.get('date') or stamp[:10],
                                    seq=p.get('seq',''),current=p.get('current','')),me,role,stamp)
        return {}
    if action in ('edit_user','delete_user','restore_user','toggle'):
        check(admin and uid!=user)
        target=q("SELECT * FROM users WHERE id=? AND role!='admin'",(uid,)).fetchone()
        check(target,'Tài khoản không hợp lệ.')
        removed=q('SELECT 1 FROM removed WHERE uid=?',(uid,)).fetchone()
        check(bool(removed)==(action=='restore_user'),'Hãy tải lại danh sách tài khoản.')
        stamp=datetime.now(VN).strftime('%Y-%m-%d %H:%M:%S')
        if action=='delete_user':
            q('INSERT INTO removed VALUES(?,?)',(uid,stamp))
            q('UPDATE users SET active=0 WHERE id=?',(uid,))
        elif action=='restore_user':
            q('DELETE FROM removed WHERE uid=?',(uid,))
            q('UPDATE users SET active=1 WHERE id=?',(uid,))
        elif action=='toggle':
            q('UPDATE users SET active=1-active WHERE id=?',(uid,))
        else:
            name,dept,team,r=[p.get(k,'').strip() for k in ('name','dept','team','role')]
            check(r in ('employee','supervisor','head') and all(0<len(s)<=80 for s in (name,dept,team)),
                  'Kiểm tra họ tên, bộ phận, nhóm và vai trò.')
            if r!=target['role']:
                check(not q("SELECT 1 FROM leaves WHERE uid=? AND status IN ('pending','review','returned')",(uid,)).fetchone(),
                      'Xử lý xong các đơn đang chờ và trả lại trước khi đổi vai trò.')
            q('UPDATE users SET name=?,dept=?,team=?,role=?,pw=? WHERE id=?',
              (name,dept,team,r,password(pw) if pw else target['pw'],uid))
            if r!='head' and p.get('current'):
                rotation.change(db,dict(id=uid,kind='cycle',date=stamp[:10],current=p['current']),me,role,stamp)
        q('DELETE FROM sessions WHERE uid=?',(uid,))
        q('INSERT INTO leave_history VALUES(?,?,?,?,?)',(None,user,stamp,action,uid))
        return {}
    stamp=datetime.now(VN).strftime('%Y-%m-%d %H:%M:%S')
    if action in ('holiday','remove_day'):
        check(admin)
        d=parse_date(p.get('date',''))
        end=parse_date(p.get('until') or d.isoformat()) if action=='holiday' else d
        check(0<=(end-d).days<366,'Chọn khoảng nghỉ từ 1 đến 366 ngày.')
        title=p.get('title','').strip() or 'Nghỉ công ty'
        check(len(title)<=80,'Tên ngày nghỉ tối đa 80 ký tự.')
        for j in range((end-d).days+1):
            key=(d+timedelta(days=j)).isoformat()
            if action=='holiday':
                q('INSERT OR REPLACE INTO holidays(day,title) VALUES(?,?)',(key,title))
            else:
                check(q('DELETE FROM holidays WHERE day=?',(key,)).rowcount,'Ngày nghỉ không còn tồn tại.')
            q('INSERT INTO leave_history VALUES(?,?,?,?,?)',(None,user,stamp,action,json.dumps([key,title])))
        return {}
    if action=='schedule':
        rotation.change(db,p,me,role,stamp)
        return {}
    if action in ('state','excel','forms','day_info'):
        month=p.get('month') or stamp[:7]
        check(re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',month),'Tháng không hợp lệ.')
        scope,args={'employee':('id=?',(user,)), 'supervisor':("dept=? AND team=? AND (role='employee' OR id=?)",(me['dept'],me['team'],user)), 'head':('dept=?',(me['dept'],)), 'admin':('1',())}[role]
        scope='('+scope+') AND id NOT IN (SELECT uid FROM removed)'
        if action=='forms':
            check(role in ('admin','supervisor','head'))
            scope+=" AND role IN ('employee','supervisor')"
        if action=='day_info':
            check(role in ('employee','supervisor'))
            d=parse_date(p.get('date',''))
            return dict(code=rotation.at_day(*rotation.load(q,user),d),off=bool(closed(db,d)))
        if action=='excel':
            check(role in ('supervisor','head'))
            team=p.get('team','')
            check(team and (role=='head' or team==me['team']))
            scope+=" AND team=? AND role IN ('employee','supervisor')"
            args+=(team,)
        people=[dict(x) for x in q(f'SELECT {FIELDS} FROM users WHERE '+scope+' ORDER BY name',args)]
        if action=='excel':
            check(people,'Nhóm không có nhân viên hoặc ngoài phạm vi.')
        old=[] if action=='excel' else [dict(x) for x in q('SELECT * FROM shifts WHERE uid IN (SELECT id FROM users WHERE '+scope+') AND substr(start,1,7)=? ORDER BY num DESC',args+(month,))]
        holidays=dict(q("SELECT day,title FROM holidays WHERE substr(day,1,7)=? ORDER BY day",(month,)))
        valid=" FROM leaves WHERE uid IN (SELECT id FROM users WHERE "+scope+") AND substr(start,1,10) NOT IN (SELECT day FROM holidays)"
        shifts=[dict(x) for x in q('SELECT *'+valid+' AND substr(start,1,7)=? ORDER BY num DESC',args+(month,))]
        plan=month_plan(month,holidays)
        roster=rotation.roster(q,people,plan)
        if role in ('employee','supervisor'):
            for d,code in zip(plan,roster[user]):
                if d['minutes']:
                    d['minutes']=rotation.duration(code)
        if action=='forms':
            data=dict(me=dict(me),people=people,shifts=shifts,month=month,stamp=stamp,plan=plan,roster=roster)
            return dict(forms=True,month=month,stamp=stamp,me=dict(me),entries=leave_forms.filtered(data,p))
        if action=='excel':
            return dict(report=True,me=dict(me),people=people,month=month,stamp=stamp,
                        shifts=shifts,plan=plan,codes=rotation.CODES,roster=roster)
        target={'supervisor':'pending','head':'review','employee':'returned'}.get(role)
        alerts=[dict(x) for x in q('SELECT num,uid,start,status'+valid+' AND status=? ORDER BY num DESC',args+(target,))] if target else []
        if role=='supervisor':
            alerts += [dict(x) for x in q("SELECT num,uid,start,status"+valid+" AND status='returned' AND uid=? ORDER BY num DESC",args+(user,))]
        removed=[dict(x) for x in q('SELECT id,name,stamp FROM users JOIN removed ON uid=id ORDER BY stamp DESC')] if admin else []
        return dict(removed=removed,kinds=leave_forms.KINDS,me=dict(me),alerts=alerts,people=people,shifts=shifts,month=month,stamp=stamp,plan=plan,old=old,codes=rotation.CODES,roster=roster)
    num=p.get('num','')
    if action=='submit':
        check(role in ('employee','supervisor'))
        d=parse_date(p.get('date',''))
        check(not closed(db,d),'Đây là ngày nghỉ chung hoặc Chủ nhật. Không cần xin phép.')
        code=rotation.at_day(*rotation.load(q,user),d)
        check(p.get('code',code)==code,'Lịch ca đã thay đổi. Tải lại trước khi gửi.')
        kind=p.get('kind','')
        check(kind in leave_forms.KINDS,'Chọn loại phép hợp lệ.')
        start,finish,amount=leave_period(d,p,code)
        check(not q("SELECT 1 FROM leaves WHERE uid=? AND start<? AND finish>? AND num<>? AND status!='returned'",(user,finish,start,num or -1)).fetchone(),'Trùng với đơn nghỉ phép đã gửi.')
        if num:
            check(q("""UPDATE leaves SET start=?,finish=?,minutes=?,status='pending',reason='',supervisor='',head=''
                WHERE num=? AND uid=? AND status='returned'""",(start,finish,amount,num,user)).rowcount)
        else:
            num=q("INSERT INTO leaves(uid,start,finish,status,reason,supervisor,head,note,minutes) VALUES(?,?,?,'pending','','','','',?)",(user,start,finish,amount)).lastrowid
        q('UPDATE leaves SET kind=? WHERE num=?',(kind,num))
        if role=='supervisor':
            q("UPDATE leaves SET status='review' WHERE num=?",(num,))
        q('INSERT INTO leave_history VALUES(?,?,?,?,?)',(num,user,stamp,action,json.dumps([start,finish,amount,kind])))
        return {}
    if action in ('approve','reject'):
        row=q('SELECT s.*,u.dept,u.team,u.role FROM leaves s JOIN users u ON u.id=s.uid WHERE num=? AND u.id NOT IN (SELECT uid FROM removed)',(num,)).fetchone()
        check(row and row['uid']!=user and row['dept']==me['dept'])
        check(not closed(db,parse_date(row['start'][:10])),'Ngày này đã được khai báo nghỉ chung.')
        first=role=='supervisor' and row['role']=='employee' and row['team']==me['team'] and row['status']=='pending'
        check(first or (role=='head' and row['role']=='supervisor' and row['status']=='review'))
        reason=p.get('reason','').strip() if action=='reject' else ''
        check(action=='approve' or 0<len(reason)<=300,'Cần lý do trả lại từ 1 đến 300 ký tự.')
        status='returned' if reason else 'done'
        col='supervisor' if first else 'head'
        q(f'UPDATE leaves SET status=?,reason=?,{col}=? WHERE num=?',(status,reason,user,num))
        q('INSERT INTO leave_history VALUES(?,?,?,?,?)',(num,user,stamp,action,reason))
        return {}
    raise ValueError('Thao tác không hợp lệ.')

class Handler(BaseHTTPRequestHandler):
    def send(self, data, mime, sid=None):
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        if sid is not None:
            self.send_header('Set-Cookie',f'sid={sid}; HttpOnly; SameSite=Strict; Path=/; Max-Age={43200 if sid else 0}')
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.path=='/licenses':
            self.send((ROOT/'THIRD_PARTY.txt').read_bytes(),'text/plain')
        elif self.path=='/':
            self.send((ROOT/'index.html').read_bytes(),'text/html')
        else:
            self.send_error(404)
    def do_POST(self):
        if self.headers.get('X-App')!='BNT':
            return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length',0))
            check(0<n<(7000000 if self.path=='/import' else 8192),'Tệp quá lớn hoặc yêu cầu không hợp lệ.')
            p=json.loads(self.rfile.read(n))
            check(isinstance(p,dict) and all(isinstance(v,str) for v in p.values()))
            sid=re.search(r'(?:^|; *)sid=([a-f0-9]{64})',self.headers.get('Cookie',''))
            with closing(sqlite3.connect(DB,timeout=10)) as db, db:
                db.row_factory=sqlite3.Row
                db.execute('BEGIN IMMEDIATE')
                data=run(db,self.path[1:],p,sid[1] if sid else '',self.client_address[0])
            if data.get('report') or data.get('template') or data.get('forms'):
                blob=staff_import.template() if data.get('template') else leave_forms.export_forms(data) if data.get('forms') else export_excel(data)
                filename='Mau-NhanSu' if data.get('template') else ('DonPhep-' if data.get('forms') else 'ChamCong-')+data['month']
                self.send_response(200)
                self.send_header('Content-Type','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
                self.send_header('Content-Disposition','attachment; filename="'+filename+'.xlsx"')
                self.send_header('Cache-Control','no-store')
                self.send_header('Content-Length',str(len(blob)))
                self.end_headers()
                self.wfile.write(blob)
                return
        except ValueError as e:
            data={'error':str(e)}
        except sqlite3.Error:
            data={'error':'Không thể truy cập dữ liệu. Vui lòng thử lại.'}
        cookie=data.pop('cookie',None)
        self.send(json.dumps(data).encode(),'application/json',cookie)

if __name__=='__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    init()
    server=ThreadingHTTPServer(('0.0.0.0' if '--lan' in sys.argv else '127.0.0.1',8765),Handler)
    print('Chấm công - http://127.0.0.1:8765 - Ctrl+C to stop')
    print('Database:', DB)
    if '--no-browser' not in sys.argv:
        webbrowser.open('http://127.0.0.1:8765')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
