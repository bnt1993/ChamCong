"""BNT Works • Nghỉ phép. One database per department."""
import calendar
import io
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
import sys
import threading
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlsplit

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, send_file, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parent
FROZEN = getattr(sys, 'frozen', False)
# PyInstaller extracts resources to a temporary folder on each launch.
DATA_ROOT = Path(sys.executable).resolve().parent if FROZEN else ROOT
HOD, SUP, EMP = 'Head of Department', 'Supervisor', 'Employee'
VN = timezone(timedelta(hours=7))
STATES = dict(sup='Chờ Supervisor', hod='Chờ trưởng bộ phận', approved='Đã duyệt',
              rejected='Từ chối', cancelled='Đã hủy')
TYPES = dict(AL='Phép năm', SL='Nghỉ ốm', UL='Không lương', MAT='Thai sản',
             BL='Tang chế', EO='Việc riêng')
PENDING = ('sup', 'hod')
# Keep the original database keys so that team assignments, limits and history stay linked.
SHIFTS = {'A': '1', 'B': '2', 'C': 'HC1', 'D': 'HC2'}
OPEN = "('sup','hod','approved')"
app = Flask(__name__, root_path=str(ROOT))
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=os.getenv('LEAVE_HTTPS') == '1',
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=8), MAX_CONTENT_LENGTH=32768)
attempts = {}


def now():
    return datetime.now(VN)


def stamp():
    return now().strftime('%d/%m/%Y %H:%M')


def db():
    if 'db' not in g:
        g.db = sqlite3.connect(app.config['DB'], timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys=ON')
    return g.db


@app.teardown_appcontext
def close_db(_error):
    if 'db' in g:
        g.db.close()


def sql(query, *args):
    return db().execute(query, args)


def one(query, *args):
    return sql(query, *args).fetchone()


def migrate_requests():
    # V1 stored the submission clock and billable days, not the original range.
    columns = {c['name'] for c in sql('PRAGMA table_info(requests)')}
    if 'daily_minutes' not in columns:
        sql('ALTER TABLE requests ADD COLUMN daily_minutes INTEGER')
        sql('''UPDATE requests SET daily_minutes=(SELECT minutes FROM shift_duration
               WHERE shift=requests.shift)''')
    if 'written_on' in columns:
        return
    for name in ('written_on', 'start_date', 'end_date'):
        sql(f"ALTER TABLE requests ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
    sql("ALTER TABLE requests ADD COLUMN revision INTEGER NOT NULL DEFAULT 0")
    sql("""UPDATE requests SET
              written_on=substr(created,7,4)||'-'||substr(created,4,2)||'-'||substr(created,1,2),
              start_date=(SELECT MIN(day) FROM days WHERE rid=requests.id),
              end_date=(SELECT MAX(day) FROM days WHERE rid=requests.id)""")


def migrate_approvals():
    """Resolve only legacy employee requests awaiting a second signature."""
    # Keep the original actor, timestamp and comments. Never invent approval
    # if a Supervisor decision for the current submission is missing.
    sql("""UPDATE requests AS r
           SET state=CASE WHEN EXISTS (
               SELECT 1 FROM events e JOIN users a ON a.id=e.actor
               WHERE e.rid=r.id AND e.action='Duyệt bước 1' AND a.role=?
                 AND e.actor<>r.uid AND e.id=(SELECT MAX(id) FROM events WHERE rid=r.id)
           ) THEN 'approved' ELSE 'sup' END,
           revision=revision+1
           WHERE r.state='hod' AND r.uid IN (SELECT id FROM users WHERE role=?)""", SUP, EMP)


def init(folder=None, demo=False):
    folder = Path(folder or DATA_ROOT / 'instance')
    folder.mkdir(exist_ok=True, parents=True)
    app.config.update(DB=folder / ('demo.db' if demo else 'leave.db'), DEMO=demo,
                      SECRET_KEY=secrets.token_hex(32), SETUP=secrets.token_hex(5))
    with app.app_context(), db():
        db().executescript((ROOT / 'schema.sql').read_text(encoding='utf-8'))
        db().execute('BEGIN IMMEDIATE')
        migrate_requests()
        migrate_approvals()
        if not one('SELECT 1 FROM users'):
            if demo:
                from demo import seed
                seed(db(), now().date())
            else:
                print('Ma khoi tao / Setup code:', app.config['SETUP'], flush=True)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def field(key, limit=100, optional=False):
    v = request.form.get(key, '').strip()
    check((optional or v) and len(v) <= limit, 'Kiểm tra lại thông tin và độ dài các trường.')
    return v


def number(key, largest=366):
    v = field(key, 8)
    check(v.isascii() and v.isdigit() and 0 <= int(v) <= largest, 'Số nhập vào ngoài phạm vi.')
    return int(v)


def password():
    p = request.form.get('password', '')
    check(10 <= len(p) <= 128, 'Mật khẩu cần từ 10 đến 128 ký tự.')
    return generate_password_hash(p)


def email():
    v = field('email', 180, True)
    check(not v or re.fullmatch(r'[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+', v), 'Email chưa hợp lệ.')
    return v


def parse_day(value):
    try:
        d = date.fromisoformat(value)
        if 2000 <= d.year <= 2100 and str(d) == value:
            return d
    except ValueError:
        pass
    raise ValueError('Ngày không hợp lệ.')


def period():
    m = request.args.get('month') or now().strftime('%Y-%m')
    try:
        return parse_day(m + '-01')
    except ValueError:
        abort(400)


@app.template_filter('vn')
def vn(s):
    return date.fromisoformat(str(s)).strftime('%d/%m/%Y')


@app.before_request
def guard():
    if request.endpoint == 'static':
        return
    session.setdefault('csrf', secrets.token_urlsafe(24))
    if request.method == 'POST':
        if request.form.get('csrf') != session['csrf']:
            abort(400, 'Phiên đã hết hạn. Vui lòng tải lại trang.')
    g.user = one('SELECT * FROM users WHERE id=? AND version=? AND active=1',
                 session.get('id'), session.get('version'))
    if request.endpoint != 'login' and not g.user:
        return redirect(url_for('login'))


@app.after_request
def headers(response):
    response.headers.update({'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'no-store',
                             'Referrer-Policy': 'no-referrer',
                             'Content-Security-Policy': "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"})
    return response


@app.context_processor
def common():
    return dict(u=g.get('user'), HOD=HOD, SUP=SUP, EMP=EMP, states=STATES, types=TYPES,
                shifts=SHIFTS, pending=PENDING, today=now().date(), demo=app.config['DEMO'])


@app.route('/login', methods=['GET', 'POST'])
def login():
    if g.user:
        return redirect('/')
    setup = not one('SELECT 1 FROM users')
    if request.method == 'POST':
        key = request.remote_addr
        t = time.monotonic()
        attempts[key] = [a for a in attempts.get(key, []) if t-a < 60]
        if len(attempts[key]) >= 10:
            return render_template('login.html', setup=setup, error='Thử lại sau 1 phút.'), 429
        try:
            code = field('code', 32).upper()
            check(re.fullmatch(r'[A-Z0-9_.-]+', code), 'Mã chỉ gồm chữ không dấu, số, dấu chấm, gạch ngang hoặc dưới.')
            if setup:
                check(field('setup') == app.config['SETUP'], 'Mã khởi tạo chưa đúng.')
                with db():
                    db().execute('BEGIN IMMEDIATE')
                    check(not one('SELECT 1 FROM users'), 'Đã có tài khoản.')
                    sql("INSERT INTO users(code,name,password,role,team,shift,quota,email) VALUES(?,?,?,?,'Bộ phận','A',0,?)",
                        code, field('name', 80), password(), HOD, email())
            user = one('SELECT * FROM users WHERE code=? AND active=1', code)
            check(user and check_password_hash(user['password'], request.form.get('password', '')),
                  'Mã nhân viên hoặc mật khẩu chưa đúng.')
            session.clear()
            session.permanent = True
            session.update(id=user['id'], version=user['version'])
            attempts.pop(key, None)
            return redirect('/')
        except ValueError as e:
            attempts[key].append(t)
            return render_template('login.html', setup=setup, error=str(e)), 400
    return render_template('login.html', setup=setup)


@app.post('/logout')
def logout():
    session.clear()
    return redirect('/login')


def scope():
    u = g.user
    if u['role'] == HOD:
        return '1', ()
    if u['role'] == SUP:
        return '((r.team=? AND u.role=?) OR r.uid=?)', (u['team'], EMP, u['id'])
    return 'r.uid=?', (u['id'],)


def can_act(row):
    u = g.user
    return row['uid'] != u['id'] and (
        (row['owner_role'] == EMP and row['state'] == 'sup'
         and u['role'] == SUP and row['team'] == u['team'])
        or (row['owner_role'] == SUP and row['state'] == 'hod' and u['role'] == HOD))


def can_edit(row):
    u = g.user
    return row['uid'] == u['id'] and (
        (u['role'] == EMP and row['state'] == 'sup') or
        (u['role'] == SUP and row['state'] == 'hod'))


def editable_request(rid):
    row = one('SELECT * FROM requests WHERE id=? AND uid=?', rid, g.user['id'])
    if not row:
        abort(404)
    check(can_edit(row), 'Đơn đã được xử lý, không thể chỉnh sửa.')
    return row


def current_revision(row):
    # A stale approval screen must not approve changes it never displayed.
    value = request.form.get('revision', '0')
    check(value == str(row['revision']), 'Nội dung đơn đã thay đổi. Hãy mở lại đơn trước khi xử lý.')


def confirmation(r, role):
    # Preserve past decisions on closed requests from the two-step workflow.
    for e in reversed(r['history']):
        if e['role'] == role and e['action'] in ('Duyệt đơn', 'Duyệt bước 1', 'Duyệt cuối', 'Từ chối'):
            result = 'Từ chối' if e['action'] == 'Từ chối' else 'Đã duyệt'
            return f"{result} · {e['name']} · {e['at']}"
    if role == HOD and r['owner_role'] == EMP:
        return 'Chỉ xem'
    if role == SUP and r['owner_role'] == SUP:
        return 'Không áp dụng'
    return 'Chờ duyệt' if r['state'] == ('sup' if role == SUP else 'hod') else '—'


def records(month=None, queue=False):
    cond, args = scope()
    if month:
        cond += ' AND EXISTS(SELECT 1 FROM days d WHERE d.rid=r.id AND d.day LIKE ?)'
        args += (str(month)[:7] + '%',)
    if queue:
        head = g.user['role'] == HOD
        cond += ' AND r.state=? AND u.role=? AND r.uid<>?'
        args += ('hod' if head else 'sup', SUP if head else EMP, g.user['id'])
    rows = [dict(r) for r in sql(f"""SELECT r.*,u.name,u.code,u.role AS owner_role FROM requests r
        JOIN users u ON u.id=r.uid WHERE {cond} ORDER BY r.id DESC""", *args)]
    for r in rows:
        r['days'] = [d[0] for d in sql('SELECT day FROM days WHERE rid=? ORDER BY day', r['id'])]
        r['history'] = sql('SELECT e.*,u.name,u.role FROM events e JOIN users u ON u.id=e.actor WHERE rid=? ORDER BY e.id', r['id']).fetchall()
        r['total_minutes'] = len(r['days']) * r['daily_minutes']
        r['act'] = can_act(r)
        r['editable'] = can_edit(r)
        r['sup_confirmation'] = confirmation(r, SUP)
        r['head_confirmation'] = confirmation(r, HOD)
    return rows


def annual_used(year, uid=None):
    """Count actual approved AL dates in the selected year, up to today in Vietnam."""
    start = date(year, 1, 1)
    end = min(now().date(), date(year, 12, 31))
    query = """SELECT r.uid, COUNT(DISTINCT d.day)
               FROM requests r JOIN days d ON d.rid=r.id
               WHERE r.kind='AL' AND r.state='approved' AND d.day BETWEEN ? AND ?"""
    args = [str(start), str(end)]
    if uid is not None:
        query += ' AND r.uid=?'
        args.append(uid)
    return dict(sql(query + ' GROUP BY r.uid', *args))


def workload(start, end, exclude=0):
    # Only aggregate counts leave a team's scope, never names or reasons.
    return Counter({(r[0], r[1]): r[2] for r in sql(f"""SELECT d.day,r.shift,COUNT(DISTINCT r.uid)
           FROM days d JOIN requests r ON d.rid=r.id WHERE r.state IN {OPEN} AND r.id<>? AND d.day BETWEEN ? AND ?
           GROUP BY d.day,r.shift""", exclude, str(start), str(end))})


def caps():
    return dict(sql('SELECT shift,cap FROM limits'))


def shift_lengths():
    return dict(sql('SELECT shift, minutes FROM shift_duration'))


@app.template_filter('duration')
def duration(minutes):
    hours, extra = divmod(minutes, 60)
    return f'{hours} giờ {extra:02} phút' if extra else f'{hours} giờ'


def workdays(start, end):
    check(start <= end and start.year == end.year, 'Kiểm tra khoảng ngày. Tách đơn nếu nghỉ qua năm.')
    holidays = {x[0] for x in sql('SELECT day FROM holidays')}
    days = [str(d) for i in range((end-start).days+1)
            if (d := start + timedelta(days=i)).weekday() != 6 and str(d) not in holidays]
    check(days, 'Khoảng này chỉ có Chủ nhật hoặc ngày công ty nghỉ.')
    return days


@app.get('/preview')
def preview():
    if g.user['role'] == HOD:
        abort(403)
    try:
        rid = request.args.get('rid', 0, type=int)
        minutes = (editable_request(rid)['daily_minutes'] if rid
                   else shift_lengths()[g.user['shift']])
        days = workdays(parse_day(request.args.get('start', '')), parse_day(request.args.get('end', '')))
    except ValueError as e:
        return jsonify(error=str(e))
    shift = g.user['shift']
    load = workload(days[0], days[-1], rid)
    limit = caps()[shift]
    return jsonify(count=len(days), cap=limit, shift=SHIFTS[shift],
                   daily=duration(minutes), duration=duration(minutes * len(days)),
                   busy=[f'{vn(d)} ({load[d, shift] + 1}/{limit})' for d in days if load[d, shift] >= limit])


def log(rid, action, note=''):
    sql('INSERT INTO events(rid,actor,action,note,at) VALUES(?,?,?,?,?)',
        rid, g.user['id'], action, note, stamp())


def apply_leave(rid=0):
    u = g.user
    if u['role'] == HOD:
        abort(403)
    if rid:
        current_revision(editable_request(rid))
    written = parse_day(request.form.get('written_on', str(now().date())))
    start, end = parse_day(field('start')), parse_day(field('end'))
    days = workdays(start, end)
    kind = field('kind')
    check(kind in TYPES, 'Loại nghỉ không hợp lệ.')
    link = field('link', 500, True)
    check(not link or (urlsplit(link).scheme == 'https' and urlsplit(link).hostname),
          'Liên kết minh chứng cần bắt đầu bằng https://')
    if u['role'] == EMP:
        check(one('SELECT 1 FROM users WHERE active=1 AND team=? AND role=?', u['team'], SUP),
              'Nhóm chưa có Supervisor đang hoạt động. Hãy báo trưởng bộ phận.')
    check(not one(f"""SELECT 1 FROM requests r JOIN days d ON d.rid=r.id WHERE r.uid=?
                AND r.id<>? AND r.state IN {OPEN} AND d.day BETWEEN ? AND ?""", u['id'], rid, str(start), str(end)),
          'Trùng ngày với đơn đang chờ hoặc đã duyệt.')
    state = 'sup' if u['role'] == EMP else 'hod'
    fields = (kind, field('reason', 600), link, str(written), str(start), str(end))
    if rid:
        sql("""UPDATE requests SET kind=?,reason=?,link=?,written_on=?,start_date=?,end_date=?,
               revision=revision+1 WHERE id=?""", *fields, rid)
        sql('DELETE FROM days WHERE rid=?', rid)
        log(rid, 'Chỉnh sửa đơn')
    else:
        rid = sql("""INSERT INTO requests(uid,team,shift,state,created,kind,reason,link,written_on,start_date,end_date,daily_minutes)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", u['id'], u['team'], u['shift'], state, stamp(),
                  *fields, shift_lengths()[u['shift']]).lastrowid
        log(rid, 'Gửi đơn')
    db().executemany('INSERT INTO days VALUES(?,?)', [(rid, d) for d in days])
    return rid, state, days


def decide(rid, action):
    cond, args = scope()
    row = one(f'SELECT r.*,u.role AS owner_role FROM requests r JOIN users u ON u.id=r.uid WHERE r.id=? AND {cond}', rid, *args)
    if not row:
        abort(404)
    check(row['state'] in PENDING, 'Đơn đã được xử lý.')
    current_revision(row)
    if action == 'cancel':
        if row['uid'] != g.user['id']:
            abort(403)
        new, title, note = 'cancelled', 'Hủy đơn', ''
    else:
        if not can_act(row):
            abort(403)
        note = field('note', 400, True)
        if action == 'reject':
            check(note, 'Hãy ghi lý do từ chối.')
            new, title = 'rejected', 'Từ chối'
        else:
            new, title = 'approved', 'Duyệt đơn'
    sql('UPDATE requests SET state=? WHERE id=?', new, rid)
    log(rid, title, note)
    return new


def notify(rid, state):
    """Best effort email after commit. The database is the source of truth."""
    if not os.getenv('LEAVE_SMTP_HOST') or app.config['DEMO']:
        return
    row = one('SELECT r.*,u.email FROM requests r JOIN users u ON u.id=r.uid WHERE r.id=?', rid)
    recipients = {row['email']}
    if state in PENDING:
        recipients.update(r[0] for r in sql('SELECT email FROM users WHERE active=1 AND (role=? AND (team=? OR role=?))',
                                           SUP if state == 'sup' else HOD, row['team'], HOD))

    def send():
        try:
            with smtplib.SMTP_SSL(os.environ['LEAVE_SMTP_HOST'], 465, timeout=10,
                                  context=ssl.create_default_context()) as smtp:
                sender = os.environ['LEAVE_SMTP_USER']
                smtp.login(sender, os.environ['LEAVE_SMTP_PASSWORD'])
                for address in recipients - {''}:
                    msg = EmailMessage()
                    msg['From'], msg['To'] = sender, address
                    msg['Subject'] = f'Nghỉ phép #{rid} • {STATES[state]}'
                    msg.set_content('Vui lòng đăng nhập BNT Works để xem chi tiết đơn.')
                    smtp.send_message(msg)
        except Exception:
            app.logger.exception('Lỗi gửi thông báo đơn %s', rid)

    threading.Thread(target=send, daemon=True).start()


def manage(action):
    if g.user['role'] != HOD:
        abort(403)
    if action == 'limits':
        for shift in SHIFTS:
            sql('UPDATE limits SET cap=? WHERE shift=?', number(shift, 9999), shift)
    elif action == 'hours':
        for shift in SHIFTS:
            minutes = number('hours_' + shift, 24) * 60 + number('minutes_' + shift, 59)
            check(1 <= minutes <= 1440, 'Thời lượng mỗi ca phải từ 1 phút đến 24 giờ.')
            sql('UPDATE shift_duration SET minutes=? WHERE shift=?', minutes, shift)
    elif action == 'holiday':
        d = str(parse_day(field('day')))
        if one('SELECT 1 FROM holidays WHERE day=?', d):
            sql('DELETE FROM holidays WHERE day=?', d)
        else:
            check(not one(f"""SELECT 1 FROM days d JOIN requests r ON r.id=d.rid
                              WHERE d.day=? AND r.state IN {OPEN}""", d),
                  'Ngày đã có đơn. Không thay đổi hồi tố các đơn hiện có.')
            sql('INSERT INTO holidays VALUES(?)', d)
    elif action == 'new':
        role, shift, code = field('role'), field('shift', 1), field('code', 32).upper()
        check(role in (EMP, SUP) and shift in SHIFTS, 'Vai trò hoặc ca không hợp lệ.')
        check(re.fullmatch('[A-Z0-9_.-]+', code), 'Mã chỉ gồm chữ không dấu, số, dấu chấm, gạch ngang hoặc dưới.')
        check(not one('SELECT 1 FROM users WHERE code=?', code), 'Mã nhân viên đã tồn tại.')
        # Existing SQLite databases require a value here. It is never used to limit leave.
        sql('''INSERT INTO users(code,name,password,role,team,shift,quota,email) VALUES(?,?,?,?,?,?,0,?)''',
            code, field('name', 80), password(), role, field('team', 60), shift, email())
    elif action == 'edit':
        uid = number('uid', 99999999)
        person = one('SELECT * FROM users WHERE id=? AND role<>?', uid, HOD)
        check(person, 'Không tìm thấy tài khoản.')
        team, shift = field('team', 60), field('shift', 1)
        active = int('active' in request.form)
        check(shift in SHIFTS, 'Ca không hợp lệ.')
        if team != person['team'] or shift != person['shift'] or not active:
            check(not one("""SELECT 1 FROM requests r JOIN days d ON d.rid=r.id WHERE r.uid=?
                       AND (r.state IN ('sup','hod') OR (r.state='approved' AND d.day>=?))""",
                          uid, str(now().date())), 'Còn đơn chờ hoặc phép đã duyệt chưa kết thúc.')
        if person['role'] == SUP and (not active or team != person['team']):
            check(one('SELECT 1 FROM users WHERE id<>? AND role=? AND active=1 AND team=?', uid, SUP, person['team'])
                  or not one("SELECT 1 FROM requests WHERE team=? AND state='sup'", person['team']),
                  'Cần một Supervisor khác để tiếp nhận đơn đang chờ.')
        pw = password() if request.form.get('password') else person['password']
        sql('''UPDATE users SET name=?,team=?,shift=?,email=?,password=?,active=?,version=version+1
               WHERE id=?''', field('name', 80), team, shift, email(), pw, active, uid)
    else:
        abort(404)


@app.post('/action/<action>')
def change(action):
    page = request.form.get('page', 'home')
    if page not in ('home', 'list', 'review', 'team', 'calendar'):
        abort(400)
    month = period()
    notification = None
    try:
        with db():
            db().execute('BEGIN IMMEDIATE')
            g.user = one('SELECT * FROM users WHERE id=? AND version=? AND active=1',
                         session['id'], session['version'])
            if not g.user:
                abort(403)
            if action in ('apply', 'revise'):
                editing = action == 'revise'
                rid = number('rid', 99999999) if editing else 0
                check(not editing or rid > 0, 'Mã đơn không hợp lệ.')
                rid, state, days = apply_leave(rid)
                page, month = 'list', parse_day(days[0]).replace(day=1)
                notification = rid, state
                load = workload(days[0], days[-1])
                shift = g.user['shift']
                limit = caps()[shift]
                verb = 'cập nhật' if editing else 'gửi'
                msg = f'Đã {verb} đơn #{rid}. {STATES[state]}.'
                if any(load[d, shift] > limit for d in days):
                    msg += f' Ca {SHIFTS[shift]} vượt ngưỡng nghỉ. Quản lý sẽ cân nhắc khi duyệt.'
            elif action in ('approve', 'reject', 'cancel'):
                rid = number('rid', 99999999)
                state = decide(rid, action)
                notification = rid, state
                msg = f'Đơn #{rid} • {STATES[state]}'
            elif action == 'password':
                check(check_password_hash(g.user['password'], request.form.get('old', '')), 'Mật khẩu hiện tại chưa đúng.')
                sql('UPDATE users SET password=?,email=?,version=version+1 WHERE id=?',
                    password(), email(), g.user['id'])
                session['version'] += 1
                msg = 'Đã cập nhật tài khoản.'
            else:
                manage(action)
                msg = 'Đã lưu thay đổi.'
        flash(msg)
        if notification:
            notify(*notification)
    except ValueError as err:
        flash(str(err), 'error')
    return redirect(url_for('dashboard', page=page, month=str(month)[:7]))


@app.get('/')
def dashboard():
    u = g.user
    page = request.args.get('page', 'home')
    if page not in ('home', 'list', 'calendar', 'review', 'team'):
        abort(404)
    if (page == 'team' and u['role'] != HOD) or (page == 'review' and u['role'] == EMP):
        abort(403)
    m = period()
    last = m.replace(day=calendar.monthrange(m.year, m.month)[1])
    prev, nxt = str(m-timedelta(days=1))[:7], str(last+timedelta(days=1))[:7]
    rows = records(m)
    queue = [] if u['role'] == EMP else records(queue=True)
    limit = caps()
    days = [d for r in rows+queue for d in r['days']]
    loads = workload(min(days+[str(m)]), max(days+[str(last)]))
    by_day = defaultdict(list)
    warnings = set()
    for r in rows+queue:
        r['busy'] = []
        for day in r['days']:
            n = loads[day, r['shift']]
            if n > limit[r['shift']] and r['state'] in (*PENDING, 'approved'):
                r['busy'].append(f"{vn(day)} ({n}/{limit[r['shift']]})")
    for r in rows:
        if r['state'] in (*PENDING, 'approved'):
            for d in r['days']:
                if str(m) <= d <= str(last):
                    by_day[d].append(r)
                    if loads[d, r['shift']] > limit[r['shift']]:
                        warnings.add((d, r['shift']))
    people = []
    used = {}
    if page == 'home' and u['role'] != HOD:
        used = annual_used(m.year, u['id'])
    if page == 'team':
        used = annual_used(m.year)
        people = sql('SELECT id,name,code,email,role,team,shift,active FROM users WHERE role<>? ORDER BY team,role DESC,name', HOD).fetchall()
    return render_template('dashboard.html', page=page, rows=rows, queue=queue, m=m, month=str(m)[:7],
                           prev=prev, nxt=nxt, limit=limit, loads=loads, by_day=by_day,
                           weeks=calendar.Calendar().monthdatescalendar(m.year, m.month),
                           holidays=[r[0] for r in sql('SELECT day FROM holidays ORDER BY day')],
                           warnings=sorted(warnings), shift_minutes=shift_lengths(), people=people, used=used,
                           stats=Counter(r['state'] for r in rows))


@app.get('/report.xlsx')
def report():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    m = period()
    month = str(m)[:7]
    rows = records(m)
    book = Workbook()
    summary = book.active
    summary.title = 'Tổng hợp'
    details = book.create_sheet('Đơn nghỉ')
    days = book.create_sheet('Theo ngày')
    summary.append(['Mã NV', 'Họ tên', 'Nhóm', 'Ca', 'Phép năm đã duyệt', 'Nghỉ khác đã duyệt', 'Ngày chờ duyệt',
                    'Giờ nghỉ đã duyệt', 'Giờ chờ duyệt'])
    details.append(['Mã đơn', 'Mã NV', 'Họ tên', 'Nhóm', 'Ca', 'Loại phép', 'Từ ngày', 'Đến ngày',
                    'Tổng số giờ nghỉ', 'Số ngày trong tháng', 'Trạng thái', 'Lịch sử duyệt', 'Ngày viết đơn',
                    'Xác nhận Sup', 'Xác nhận Head', 'Giờ nghỉ trong tháng'])
    days.append(['Ngày', 'Mã NV', 'Họ tên', 'Nhóm', 'Ca', 'Loại', 'Trạng thái', 'Giờ nghỉ'])
    totals = defaultdict(lambda: [0, 0, 0, 0, 0])
    for r in rows:
        key = r['code'], r['name'], r['team'], 'Ca ' + SHIFTS[r['shift']]
        selected = [d for d in r['days'] if d.startswith(month)]
        month_minutes = len(selected) * r['daily_minutes']
        history = ' • '.join(f"{e['at']} {e['name']} – {e['action']}" for e in r['history'])
        details.append([r['id'], *key, r['kind'], date.fromisoformat(r['start_date']), date.fromisoformat(r['end_date']),
                        r['total_minutes'] / 60, len(selected), STATES[r['state']], history,
                        date.fromisoformat(r['written_on']), r['sup_confirmation'], r['head_confirmation'],
                        month_minutes / 60])
        if r['state'] in (*PENDING, 'approved'):
            col = 2 if r['state'] in PENDING else int(r['kind'] != 'AL')
            totals[key][col] += len(selected)
            totals[key][4 if col == 2 else 3] += month_minutes
            for day in selected:
                days.append([date.fromisoformat(day), *key, r['kind'], STATES[r['state']], r['daily_minutes'] / 60])
    for key in sorted(totals):
        al, other, held, approved_minutes, held_minutes = totals[key]
        summary.append([*key, al, other, held, approved_minutes / 60, held_minutes / 60])
    for sheet in book:
        sheet.freeze_panes = 'B2'
        sheet.auto_filter.ref = sheet.dimensions
        for row in sheet:
            for c in row:
                if isinstance(c.value, str):
                    c.data_type = 's'
                if c.row == 1:
                    c.font = Font(color='FFFFFF', bold=True)
                    c.fill = PatternFill('solid', fgColor='2049A4')
                if isinstance(c.value, date):
                    c.number_format = 'dd/mm/yyyy'
        for i in range(1, sheet.max_column+1):
            sheet.column_dimensions[get_column_letter(i)].width = 68 if i in (12, 14, 15) else 25
    out = io.BytesIO()
    book.save(out)
    out.seek(0)
    return send_file(out, as_attachment=True, download_name=f'NghiPhep-{month}.xlsx')


if __name__ == '__main__':
    import argparse
    import webbrowser
    from waitress import serve
    # A packaged process can inherit a non-Unicode code page when redirected.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='backslashreplace')
    parser = argparse.ArgumentParser()
    parser.add_argument('--demo', action='store_true')
    parser.add_argument('--open', action=argparse.BooleanOptionalAction, default=FROZEN)
    parser.add_argument('--port', type=int, default=8766)
    parser.add_argument('--host', default='127.0.0.1')
    args = parser.parse_args()
    if args.demo and args.host != '127.0.0.1':
        parser.error('Demo is local only')
    init(demo=args.demo)
    addr = f'http://127.0.0.1:{args.port}'
    print(addr, flush=True)
    if FROZEN:
        print('BNT Works - Nghi phep | Ctrl+C to stop', flush=True)
        print('Database:', app.config['DB'], flush=True)
    if args.open:
        threading.Timer(1, webbrowser.open, [addr]).start()
    serve(app, host=args.host, port=args.port)
