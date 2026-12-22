"""Quản lý nghỉ phép."""
import calendar
import vn_calendar
import hashlib
import unicodedata
from staff_excel import read_staff, workbook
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
ADMIN = 'Admin'
ROLES = (EMP, SUP, HOD, ADMIN)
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
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=8), MAX_CONTENT_LENGTH=5*1024*1024)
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


def migrate_staff(schema):
    # Rebuild only the original table to widen the role constraint. Preserve all IDs.
    if 'area' not in {r['name'] for r in sql('PRAGMA table_info(users)')}:
        sql(schema.split(';', 1)[0].replace('IF NOT EXISTS users(', 'users_new('))
        cols = 'id,code,name,password,version,role,team,shift,quota,email,active'
        sql(f'INSERT INTO users_new({cols}) SELECT {cols} FROM users')
        sql('DROP TABLE users')
        sql('ALTER TABLE users_new RENAME TO users')
    if 'position' not in {r['name'] for r in sql('PRAGMA table_info(users)')}:
        sql("ALTER TABLE users ADD COLUMN position TEXT NOT NULL DEFAULT ''")
    if 'kind' not in {r['name'] for r in sql('PRAGMA table_info(holidays)')}:
        sql("ALTER TABLE holidays ADD COLUMN kind TEXT NOT NULL DEFAULT 'company'")
        sql("ALTER TABLE holidays ADD COLUMN name TEXT NOT NULL DEFAULT 'Nghỉ công ty'")
    sql("""CREATE VIEW IF NOT EXISTS supervisors AS
           SELECT id,department,area,team,email FROM users WHERE active=1 AND role='Supervisor'
           UNION ALL SELECT u.id,u.department,x.area,x.team,u.email FROM users u
           JOIN extra_groups x ON u.id=x.uid WHERE u.active=1 AND u.role='Supervisor'""")
    snapshot('events', 'actor', {'actor_role': 'role'})


def snapshot(table, owner, fields):
    # Preserve the signer's role and the owner's scope across later transfers.
    columns = {c['name'] for c in sql(f'PRAGMA table_info({table})')}
    assignments = []
    for name, source in fields.items():
        expr = f'{name}=(SELECT {source} FROM users WHERE id={table}.{owner})'
        if name not in columns:
            sql(f'ALTER TABLE {table} ADD COLUMN {name} TEXT')
            sql(f'UPDATE {table} SET {expr}')
        assignments.append(expr)
    sql(f"""CREATE TRIGGER IF NOT EXISTS capture_{table} AFTER INSERT ON {table}
            BEGIN UPDATE {table} SET {','.join(assignments)} WHERE id=new.id; END""")


def migrate_requests():
    snapshot('requests', 'uid', {'owner_role':'role', 'area':'area', 'department':'department'})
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
               WHERE e.rid=r.id AND e.action='Duyệt bước 1' AND e.actor_role=?
                 AND e.actor<>r.uid AND e.id=(SELECT MAX(id) FROM events WHERE rid=r.id)
           ) THEN 'approved' ELSE 'sup' END,
           revision=revision+1
           WHERE r.state='hod' AND r.owner_role=?""", SUP, EMP)


def init(folder=None, demo=False):
    folder = Path(folder or DATA_ROOT / 'instance')
    folder.mkdir(exist_ok=True, parents=True)
    app.config.update(DB=folder / ('demo.db' if demo else 'leave.db'), DEMO=demo,
                      SECRET_KEY=secrets.token_hex(32), SETUP=secrets.token_hex(5))
    with app.app_context(), db():
        schema = (ROOT / 'schema.sql').read_text(encoding='utf-8')
        db().executescript(schema)
        db().execute('PRAGMA foreign_keys=OFF')
        db().execute('BEGIN IMMEDIATE')
        migrate_staff(schema)
        migrate_requests()
        migrate_approvals()
        if not one('SELECT 1 FROM users WHERE role=?', ADMIN):
            if demo:
                from demo import seed, add_admin
                if not one('SELECT 1 FROM users'):
                    seed(db(), now().date())
                add_admin(db(), now().date())
            else:
                print('Ma khoi tao / Setup code:', app.config['SETUP'], flush=True)
        refresh_vietnam_calendar()
        if one('PRAGMA foreign_key_check'):
            raise RuntimeError('Kiểm tra liên kết dữ liệu thất bại.')
        db().commit()
        db().execute('PRAGMA foreign_keys=ON')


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
    check(7 <= len(p) <= 128, 'Mật khẩu mới cần từ 7 đến 128 ký tự.')
    check(any(unicodedata.category(c) == 'Lu' for c in p), 'Mật khẩu cần có chữ in hoa.')
    check(re.search('[0-9]', p), 'Mật khẩu cần có chữ số từ 0 đến 9.')
    check(any(unicodedata.category(c)[0] in 'PS' for c in p), 'Mật khẩu cần có ký tự đặc biệt.')
    return generate_password_hash(p)


def temp_password():
    value = request.form.get('password', '')
    check(re.fullmatch('[0-9]{6}', value), 'Mật khẩu tạm phải gồm đúng 6 chữ số.')
    return generate_password_hash(value)


def new_pins(count):
    pins = set()
    while len(pins) < count:
        pin = f'{secrets.randbelow(1_000_000):06d}'
        if pin not in pins:
            pins.add(pin)
            yield pin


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


    if (g.user and g.user['must_change'] and request.endpoint not in ('logout', 'first_password')
            and not (request.endpoint == 'change' and request.view_args['action'] == 'password')):
        return redirect('/first-password')


@app.after_request
def headers(response):
    response.headers.update({'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'no-store',
                             'Referrer-Policy': 'no-referrer',
                             'Content-Security-Policy': "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"})
    return response


@app.context_processor
def common():
    return dict(u=g.get('user'), ADMIN=ADMIN, roles=ROLES, HOD=HOD, SUP=SUP, EMP=EMP, states=STATES, types=TYPES,
                shifts=SHIFTS, pending=PENDING, today=now().date(), demo=app.config['DEMO'])


REMEMBER_SECONDS = 30 * 24 * 3600


def cookie_name(uid):
    prefix = 'nghiphep_demo_' if app.config['DEMO'] else 'nghiphep_user_'
    return prefix + str(uid)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def saved_accounts():
    # A cookie is a random device credential, never a password or a session ID.
    prefix = cookie_name('')
    result = []
    for name, token in request.cookies.items():
        if not name.startswith(prefix):
            continue
        user = one("""SELECT u.id,u.code,u.name FROM users u JOIN saved_logins s ON s.uid=u.id
                      WHERE s.digest=? AND s.version=u.version AND u.active=1
                      AND u.must_change=0 AND s.expires>?""", digest(token), int(time.time()))
        if user and cookie_name(user['id']) == name:
            result.append(user)
    return result


def set_device(response, uid, version, remember, expires=None):
    """Replace, revoke or rotate the credential for this account on this browser."""
    key = cookie_name(uid)
    old = request.cookies.get(key)
    now_sec = int(time.time())
    expires = expires or now_sec + REMEMBER_SECONDS
    with db():
        sql('DELETE FROM saved_logins WHERE expires<=?', now_sec)
        if old:
            sql('DELETE FROM saved_logins WHERE uid=? AND digest=?', uid, digest(old))
        if remember:
            token = secrets.token_urlsafe(32)
            sql('INSERT INTO saved_logins VALUES(?,?,?,?)', digest(token), uid, version, expires)
            response.set_cookie(key, token, max_age=expires-now_sec, httponly=True,
                                samesite='Strict', secure=app.config['SESSION_COOKIE_SECURE'] or request.is_secure)
        elif old:
            response.delete_cookie(key)
    return response


def start_session(user, remember):
    session.clear()
    session.permanent = False
    session.update(id=user['id'], version=user['version'], remember=remember)


def use_saved():
    uid = number('saved', 99999999)
    token = request.cookies.get(cookie_name(uid), '')
    with db():
        db().execute('BEGIN IMMEDIATE')
        if 'forget' in request.form:
            return set_device(redirect('/login'), uid, 0, False)
        user = one("""SELECT u.*,s.expires FROM users u JOIN saved_logins s ON s.uid=u.id
                      WHERE u.id=? AND u.active=1 AND u.must_change=0 AND s.version=u.version
                      AND s.digest=? AND s.expires>?""", uid, digest(token), int(time.time()))
        check(user, 'Lượt ghi nhớ đã hết hạn. Vui lòng đăng nhập lại.')
        start_session(user, True)
        return set_device(redirect('/'), uid, user['version'], True, user['expires'])


def validate_login(user):
    # Limit guesses on short temporary codes across browsers, IPs and restarts.
    if user and user['must_change']:
        now_sec = int(time.time())
        with db():
            db().execute('BEGIN IMMEDIATE')
            sql('DELETE FROM temp_failures WHERE until<=?', now_sec)
            row = one('SELECT failures FROM temp_failures WHERE uid=?', user['id'])
            check(not row or row['failures'] < 5, 'Đã thử sai nhiều lần. Vui lòng thử lại sau 10 phút.')
            valid = check_password_hash(user['password'], request.form.get('password', ''))
            if valid:
                sql('DELETE FROM temp_failures WHERE uid=?', user['id'])
            else:
                sql("""INSERT INTO temp_failures VALUES(?,1,?) ON CONFLICT(uid)
                       DO UPDATE SET failures=failures+1""", user['id'], now_sec + 600)
    else:
        valid = user and check_password_hash(user['password'], request.form.get('password', ''))
    check(valid, 'Mã nhân viên hoặc mật khẩu chưa đúng.')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if g.user:
        return redirect('/')
    available = not one('SELECT 1 FROM users WHERE role=?', ADMIN)
    setup = available and (not one('SELECT 1 FROM users') or 'setup' in request.args or 'setup' in request.form)
    g.can_setup = available and not setup
    g.saved = [] if setup else saved_accounts()
    if request.method == 'POST':
        key = request.remote_addr
        t = time.monotonic()
        attempts[key] = [a for a in attempts.get(key, []) if t-a < 60]
        if len(attempts[key]) >= 10:
            return render_template('login.html', setup=setup, error='Thử lại sau 1 phút.'), 429
        try:
            if 'saved' in request.form and not setup:
                return use_saved()
            code = field('code', 32).upper()
            check(re.fullmatch(r'[A-Z0-9_.-]+', code), 'Mã chỉ gồm chữ không dấu, số, dấu chấm, gạch ngang hoặc dưới.')
            if setup:
                check(field('setup') == app.config['SETUP'], 'Mã khởi tạo chưa đúng.')
                with db():
                    db().execute('BEGIN IMMEDIATE')
                    check(not one('SELECT 1 FROM users WHERE role=?', ADMIN), 'Đã có Admin.')
                    check(not one('SELECT 1 FROM users WHERE code=?',code), 'ID đã tồn tại. Chọn ID mới cho Admin.')
                    sql("INSERT INTO users(code,name,password,role,team,shift,quota,email) VALUES(?,?,?,?,'Bộ phận','A',0,?)",
                        code, field('name', 80), password(), ADMIN, email())
            user = one('SELECT * FROM users WHERE code=? AND active=1', code)
            validate_login(user)
            remember = 'remember' in request.form and not setup
            start_session(user, remember)
            attempts.pop(key, None)
            return set_device(redirect('/'), user['id'], user['version'],
                              remember and not user['must_change'])
        except ValueError as e:
            attempts[key].append(t)
            return render_template('login.html', setup=setup, error=str(e)), 400
    return render_template('login.html', setup=setup)


@app.post('/logout')
def logout():
    response = redirect('/login')
    if 'switch' not in request.form or not session.get('remember'):
        set_device(response, g.user['id'], g.user['version'], False)
    session.clear()
    return response


def scope():
    u = g.user
    if u['role'] == ADMIN:
        return '0', ()
    if u['role'] == HOD:
        return 'r.department=?', (u['department'],)
    if u['role'] == SUP:
        return """(r.uid=? OR (r.owner_role=? AND EXISTS(
                  SELECT 1 FROM supervisors s WHERE s.id=? AND s.department=r.department
                  AND s.area=r.area AND s.team=r.team)))""", (u['id'], EMP, u['id'])
    return 'r.uid=?', (u['id'],)


def can_act(row):
    # Both the inbox and the write transaction load the row through scope().
    return row['uid'] != g.user['id'] and (
        (row['owner_role'] == EMP and row['state'] == 'sup' and g.user['role'] == SUP)
        or (row['owner_role'] == SUP and row['state'] == 'hod' and g.user['role'] == HOD))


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
        cond += ' AND substr(r.start_date,1,7)<=? AND substr(r.end_date,1,7)>=?'
        args += (str(month)[:7],)*2
    if queue:
        head = g.user['role'] == HOD
        cond += ' AND r.state=? AND r.owner_role=? AND r.uid<>?'
        args += ('hod' if head else 'sup', SUP if head else EMP, g.user['id'])
    rows = [dict(r) for r in sql(f"""SELECT r.*,u.name,u.code FROM requests r
        JOIN users u ON u.id=r.uid WHERE {cond} ORDER BY r.id DESC""", *args)]
    for r in rows:
        r['days'] = [d[0] for d in sql('SELECT day FROM days WHERE rid=? ORDER BY day', r['id'])]
        r['history'] = sql('SELECT e.*,u.name,e.actor_role AS role FROM events e JOIN users u ON u.id=e.actor WHERE rid=? ORDER BY e.id', r['id']).fetchall()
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
           AND r.department=? GROUP BY d.day,r.shift""", exclude, str(start), str(end), g.user['department'])})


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
    holidays = {x[0] for x in sql('SELECT day FROM days_off WHERE day BETWEEN ? AND ?', str(start), str(end))}
    days = [str(d) for i in range((end-start).days+1)
            if (d := start + timedelta(days=i)).weekday() != 6 and str(d) not in holidays]
    if not days:
        label = 'Lịch dự kiến. ' if start.year in vn_calendar.LUNAR and start.year not in vn_calendar.NOTICES else ''
        raise ValueError(label + 'Khoảng này chỉ gồm Chủ nhật, ngày lễ, nghỉ bù hoặc lịch nghỉ công ty.')
    return days


@app.get('/preview')
def preview():
    if g.user['role'] not in (EMP,SUP):
        abort(403)
    try:
        rid = request.args.get('rid', 0, type=int)
        minutes = (editable_request(rid)['daily_minutes'] if rid
                   else shift_lengths()[g.user['shift']])
        start = parse_day(request.args.get('start', ''))
        days = workdays(start, parse_day(request.args.get('end', '')))
    except ValueError as e:
        return jsonify(error=str(e))
    shift = g.user['shift']
    load = workload(days[0], days[-1], rid)
    limit = caps()[shift]
    return jsonify(count=len(days), cap=limit, shift=SHIFTS[shift],
                   projected=start.year in vn_calendar.LUNAR and start.year not in vn_calendar.NOTICES,
                   daily=duration(minutes), duration=duration(minutes * len(days)),
                   busy=[f'{vn(d)} ({load[d, shift] + 1}/{limit})' for d in days if load[d, shift] >= limit])


def log(rid, action, note=''):
    sql('INSERT INTO events(rid,actor,action,note,at) VALUES(?,?,?,?,?)',
        rid, g.user['id'], action, note, stamp())


def apply_leave(rid=0):
    u = g.user
    if u['role'] not in (EMP,SUP):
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
        check(one('SELECT 1 FROM supervisors WHERE department=? AND area=? AND team=?', u['department'],u['area'],u['team']),
              'Nhóm chưa có Supervisor đang hoạt động. Hãy báo Admin.')
    else:
        check(one('SELECT 1 FROM users WHERE department=? AND active=1 AND role=?', u['department'], HOD),
              'Bộ phận chưa có Head. Hãy báo Admin.')
    check(not one(f"""SELECT 1 FROM requests r WHERE r.uid=?
                AND r.id<>? AND r.state IN {OPEN} AND r.end_date>=? AND r.start_date<=?""", u['id'], rid, str(start), str(end)),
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
    row = one(f'SELECT r.* FROM requests r JOIN users u ON u.id=r.uid WHERE r.id=? AND {cond}', rid, *args)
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
            check(one('SELECT 1 FROM days WHERE rid=?', rid), 'Đơn trùng toàn bộ lịch nghỉ. Hãy yêu cầu sửa hoặc hủy đơn.')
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
    if state == 'sup':
        recipients.update(r[0] for r in sql('SELECT email FROM supervisors WHERE department=? AND area=? AND team=?',
                                           row['department'],row['area'],row['team']))
    elif state == 'hod':
        recipients.update(r[0] for r in sql('SELECT email FROM users WHERE active=1 AND department=? AND role=?',
                                           row['department'],HOD))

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
                    msg.set_content('Vui lòng đăng nhập Quản lý nghỉ phép để xem chi tiết đơn.')
                    smtp.send_message(msg)
        except Exception:
            app.logger.exception('Lỗi gửi thông báo đơn %s', rid)

    threading.Thread(target=send, daemon=True).start()


def calendar_days():
    return {r[0] for r in sql('SELECT day FROM days_off')}


def reconcile(previous):
    """Charge each working day at most once, even if both calendars cover it."""
    current = calendar_days()
    if current == previous or not one('SELECT 1 FROM requests LIMIT 1'):
        return
    for day in current ^ previous:
        if date.fromisoformat(day).weekday() == 6:
            continue
        if day in current:
            sql("""DELETE FROM days WHERE day=? AND rid IN
                   (SELECT id FROM requests WHERE state IN ('sup','hod','approved'))""", day)
        else:
            sql("""INSERT OR IGNORE INTO days SELECT id,? FROM requests
                   WHERE ? BETWEEN start_date AND end_date AND state IN ('sup','hod','approved')""", day, day)
        sql("""UPDATE requests SET revision=revision+1
               WHERE ? BETWEEN start_date AND end_date AND state IN ('sup','hod')""", day)


def refresh_vietnam_calendar():
    """Called inside the migration or Admin transaction. Reopening is idempotent."""
    previous = calendar_days()
    old = {day: (name, origin) for day, name, origin in sql('SELECT * FROM vn_holidays')}
    choices = {y: (b, a) for y, b, a in sql('SELECT * FROM vn_plan')}
    manual = dict(sql('SELECT day,name FROM holidays'))
    generated = {}
    for y in vn_calendar.LUNAR:
        before, adjacent = vn_calendar.defaults(y)
        if y in choices:
            before, adjacent = choices[y]
        elif not old and manual:
            # Preserve an unambiguous company plan entered before the upgrade.
            options = [b for b in (1,2,3) if all(str(d) in manual or d.weekday() == 6
                                               for d in vn_calendar.tet_dates(y, b))]
            if len(options) == 1:
                before = options[0]
            sep = [a for a in (1,3) if str(date(y,9,a)) in manual]
            if len(sep) == 1 and (str(date(y, 9, 2)) in manual
                                  or 'quốc khánh' in manual[str(date(y, 9, sep[0]))].casefold()):
                adjacent = sep[0]
            if (before, adjacent) != vn_calendar.defaults(y):
                sql('INSERT INTO vn_plan VALUES(?,?,?)', y, before, adjacent)
        generated.update(vn_calendar.schedule(y, before, adjacent))
    if old != generated:
        db().executemany('DELETE FROM vn_holidays WHERE day=?', [(d,) for d in old.keys()-generated.keys()])
        db().executemany('INSERT OR REPLACE INTO vn_holidays VALUES(?,?,?)',
                         [(d, *v) for d, v in generated.items() if old.get(d) != v])
        reconcile(previous)


def year_calendar(year):
    prefix = f'{year}-%'
    dates = {r['day']: dict(r) for r in sql('SELECT * FROM holidays WHERE day LIKE ?', prefix)}
    for d, title, origin in sql('SELECT * FROM vn_holidays WHERE day LIKE ?', prefix):
        manual = dates.get(d)
        dates[d] = dict(day=d, name=title, kind='public', automatic=True, manual=manual, origin=origin)
    if year not in vn_calendar.LUNAR:
        return dict(sorted(dates.items())), None
    choice = one('SELECT before,adjacent FROM vn_plan WHERE year=?', year)
    before, adjacent = choice or vn_calendar.defaults(year)
    source = vn_calendar.NOTICES.get(year)
    plan = dict(before=before, adjacent=adjacent, source=source, choices=vn_calendar.tet_choices(year),
                custom=bool(choice), projected=not source,
                total=sum(1 for h in dates.values() if h.get('automatic') and not h.get('origin')),
                makeup=sum(1 for h in dates.values() if h.get('origin')))
    return dict(sorted(dates.items())), plan


def set_annual_plan():
    year = period().year
    check(year in vn_calendar.LUNAR, 'Năm chưa hỗ trợ lịch tự động.')
    if 'reset' in request.form:
        sql('DELETE FROM vn_plan WHERE year=?', year)
    else:
        before, adjacent = number('before', 3), number('adjacent', 3)
        check(before in (1, 2, 3) and adjacent in (1, 3), 'Kiểm tra phương án nghỉ lễ.')
        sql('INSERT OR REPLACE INTO vn_plan VALUES(?,?,?)', year, before, adjacent)
    refresh_vietnam_calendar()


def holiday():
    start = parse_day(field('day'))
    end = parse_day(request.form.get('until') or str(start))
    check(0 <= (end-start).days <= 365, 'Chọn khoảng nghỉ từ 1 đến 366 ngày.')
    remove = request.form.get('remove') == '1'
    if not remove:
        kind = request.form.get('kind', 'company')
        check(kind in ('public', 'company'), 'Loại ngày nghỉ không hợp lệ.')
        name = field('name', 80) if 'name' in request.form else 'Nghỉ công ty'
    previous = calendar_days()
    if remove:
        sql('DELETE FROM holidays WHERE day BETWEEN ? AND ?', str(start), str(end))
    else:
        db().executemany('INSERT OR REPLACE INTO holidays(day,kind,name) VALUES(?,?,?)',
                         [(str(start + timedelta(days=i)),kind,name) for i in range((end-start).days+1)])
    reconcile(previous)
    return start


def save_person(edit):
    uid = number('uid', 99999999) if edit else None
    old = one('SELECT * FROM users WHERE id=?', uid)
    check(not edit or old, 'Không tìm thấy tài khoản.')
    position = (field('position', 80, True) if 'position' in request.form
                else (old['position'] if old else ''))
    role = field('role') if 'role' in request.form else (old['role'] if old else EMP)
    shift, team = field('shift', 1), field('team', 60)
    area, dept = (field(k, 60) if k in request.form else (old[k] if old else 'Chung')
                  for k in ('area', 'department'))
    check(role in ROLES and shift in SHIFTS, 'Vai trò hoặc ca không hợp lệ.')
    active = int(not edit or 'active' in request.form)
    managed = set()
    if role == SUP:
        for val in request.form.getlist('groups'):
            group = one('SELECT area,team FROM users WHERE id=? AND department=?', val, dept)
            check(group, 'Kiểm tra lại nhóm phụ trách trong bộ phận này.')
            if tuple(group) != (area, team):
                managed.add(tuple(group))
    if edit:
        check(uid != g.user['id'] or (role == ADMIN and active),
              'Bạn không thể tự khóa hoặc tự hạ quyền Admin.')
        if not active or (area, dept, team, shift, role) != tuple(old[k] for k in
                ('area','department','team','shift','role')):
            check(not one("""SELECT 1 FROM requests WHERE uid=? AND
                (state IN ('sup','hod') OR (state='approved' AND end_date>=?))""",
                uid, str(now().date())), 'Còn đơn chờ hoặc phép đã duyệt chưa kết thúc.')
        reset = bool(request.form.get('password'))
        check(uid != g.user['id'] or not reset, 'Đổi mật khẩu của bạn từ hồ sơ cá nhân.')
        sql("""UPDATE users SET name=?,area=?,department=?,team=?,shift=?,role=?,email=?,
               password=?,must_change=?,active=?,version=version+1 WHERE id=?""",
            field('name',80), area, dept, team, shift, role, email(),
            temp_password() if reset else old['password'], 1 if reset else old['must_change'], active, uid)
        sql('DELETE FROM saved_logins WHERE uid=?', uid)
        if reset:
            sql('DELETE FROM temp_failures WHERE uid=?', uid)
        sql('DELETE FROM extra_groups WHERE uid=?', uid)
        if uid == g.user['id']:
            session['version'] += 1
    else:
        code = field('code',32).upper()
        check(re.fullmatch('[A-Z0-9_.-]+', code), 'ID không hợp lệ.')
        check(not one('SELECT 1 FROM users WHERE code=?', code), 'ID đã tồn tại.')
        uid = sql("""INSERT INTO users(code,name,password,role,team,shift,quota,email,area,department,must_change)
                     VALUES(?,?,?,?,?,?,0,?,?,?,1)""",
                  code, field('name',80), temp_password(), role, team, shift, email(), area, dept).lastrowid
    sql('UPDATE users SET position=? WHERE id=?', position, uid)
    db().executemany('INSERT INTO extra_groups VALUES(?,?,?)', [(uid,a,t) for a,t in managed])
    if edit and old['role'] == SUP:
        check(not one("""SELECT 1 FROM requests r WHERE r.department=? AND r.state='sup'
                  AND NOT EXISTS (SELECT 1 FROM supervisors s WHERE s.department=r.department
                  AND s.area=r.area AND s.team=r.team)""", old['department']),
              'Cần Supervisor thay thế cho nhóm đang có đơn chờ.')
    if edit and old['role'] == HOD:
        check(one('SELECT 1 FROM users WHERE role=? AND active=1 AND department=?', HOD, old['department'])
              or not one("SELECT 1 FROM requests WHERE department=? AND state='hod'", old['department']),
              'Cần Head thay thế để duyệt đơn Supervisor đang chờ.')


@app.get('/staff/template.xlsx')
def staff_template():
    if g.user['role'] != ADMIN:
        abort(403)
    return send_file(workbook(), as_attachment=True, download_name='NhanSu-Mau.xlsx')


@app.post('/staff/import')
def import_staff():
    if g.user['role'] != ADMIN:
        abort(403)
    try:
        shift = field('shift',1)
        check(shift in SHIFTS, 'Ca không hợp lệ.')
        rows = read_staff(request.files.get('staff'))
        def validate_ids():
            for code, *_ in rows:
                check(not one('SELECT 1 FROM users WHERE code=?', code), f'ID {code} đã tồn tại.')
        validate_ids()
        accounts = [(r[0], r[1], pin) for r, pin in zip(rows, new_pins(len(rows)))]
        hashed = [generate_password_hash(a[2]) for a in accounts]
        output = workbook(accounts)
        with db():
            db().execute('BEGIN IMMEDIATE')
            if not one('SELECT 1 FROM users WHERE id=? AND version=? AND active=1 AND role=?',
                       session['id'], session['version'], ADMIN):
                abort(403)
            validate_ids()
            for (code,name,area,team,dept,position), pw in zip(rows, hashed):
                sql("""INSERT INTO users(code,name,area,team,department,position,password,shift,role,quota,must_change)
                       VALUES(?,?,?,?,?,?,?,?,?,0,1)""", code,name,area,team,dept,position,pw,shift,EMP)
        flash(f'Đã thêm {len(rows)} nhân sự. Mật khẩu tạm chỉ tải một lần. Hãy gửi riêng cho từng người.')
        return send_file(output, as_attachment=True, download_name='TaiKhoan-Moi.xlsx')
    except ValueError as e:
        flash(f'Chưa nhập nhân sự. {e}', 'error')
        return redirect('/?page=team')


@app.errorhandler(413)
def too_large(_err):
    return 'Tệp quá lớn. Vui lòng chọn tệp dưới 5 MB.', 413


@app.get('/first-password')
def first_password():
    return render_template('first.html') if g.user['must_change'] else redirect('/')


def manage(action):
    if g.user['role'] != ADMIN:
        abort(403)
    if action == 'limits':
        for shift in SHIFTS:
            sql('UPDATE limits SET cap=? WHERE shift=?', number(shift, 9999), shift)
    elif action == 'hours':
        for shift in SHIFTS:
            minutes = number('hours_' + shift, 24) * 60 + number('minutes_' + shift, 59)
            check(1 <= minutes <= 1440, 'Thời lượng mỗi ca phải từ 1 phút đến 24 giờ.')
            sql('UPDATE shift_duration SET minutes=? WHERE shift=?', minutes, shift)
    elif action == 'annual-plan':
        set_annual_plan()
    elif action == 'holiday':
        return holiday()
    elif action in ('new', 'edit'):
        save_person(action == 'edit')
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
                check(request.form.get('old') != request.form.get('password'), 'Hãy chọn mật khẩu mới khác mật khẩu cũ.')
                sql('UPDATE users SET password=?,email=?,must_change=0,version=version+1 WHERE id=?',
                    password(), email(), g.user['id'])
                sql('DELETE FROM saved_logins WHERE uid=?', g.user['id'])
                sql('DELETE FROM temp_failures WHERE uid=?', g.user['id'])
                session['version'] += 1
                session['remember'] = 'remember' in request.form
                msg = 'Đã cập nhật tài khoản.'
            else:
                month = manage(action) or month
                msg = 'Đã lưu thay đổi.'
        flash(msg)
        if action == 'password':
            return set_device(redirect(url_for('dashboard', page=page, month=str(month)[:7])),
                              g.user['id'], session['version'], session['remember'])
        if notification:
            notify(*notification)
    except ValueError as err:
        flash(str(err), 'error')
    return redirect(url_for('dashboard', page=page, month=str(month)[:7], view=request.form.get('view')))


@app.get('/')
def dashboard():
    u = g.user
    page = request.args.get('page', 'home')
    if page not in ('home', 'list', 'calendar', 'review', 'team'):
        abort(404)
    admin = u['role'] == ADMIN
    if admin and page == 'home':
        page = 'team'
    if ((page == 'team' and not admin) or (page == 'review' and u['role'] not in (HOD,SUP))
            or (admin and page == 'list')):
        abort(403)
    m = period()
    last = m.replace(day=calendar.monthrange(m.year, m.month)[1])
    prev, nxt = str(m-timedelta(days=1))[:7], str(last+timedelta(days=1))[:7]
    yearly = page == 'calendar' and request.args.get('view') == 'year'
    rows = [] if admin or yearly else records(m)
    queue = records(queue=True) if u['role'] in (HOD,SUP) else []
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
    people, groups = [], []
    dates, plan = year_calendar(m.year)
    year = [calendar.Calendar().monthdayscalendar(m.year, n) for n in range(1,13)] if yearly else []
    used = {}
    if page == 'home' and u['role'] != HOD:
        used = annual_used(m.year, u['id'])
    if page == 'team':
        used = annual_used(m.year)
        groups = [dict(r) for r in sql('''SELECT MIN(id) AS id, department, area, team FROM users
                    WHERE role<>? GROUP BY department,area,team ORDER BY department,area,team''', ADMIN)]
        extras = defaultdict(list)
        for r in sql('SELECT * FROM extra_groups'):
            extras[r['uid']].append([r['area'], r['team']])
        people = [dict(r, groups=extras[r['id']]) for r in sql('''SELECT id,name,code,email,role,team,
                  area,department,position,shift,active,must_change FROM users ORDER BY department,area,team,role DESC,name''')]
    return render_template('dashboard.html', page=page, rows=rows, queue=queue, m=m, month=str(m)[:7],
                           prev=prev, nxt=nxt, limit=limit, loads=loads, by_day=by_day,
                           weeks=calendar.Calendar().monthdatescalendar(m.year, m.month),
                           holidays=dates, plan=plan, year=year, groups=groups,
                           warnings=sorted(warnings), shift_minutes=shift_lengths(), people=people, used=used,
                           stats=Counter(r['state'] for r in rows))


@app.get('/report.xlsx')
def report():
    if g.user["role"] == ADMIN:
        abort(403)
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
        print('Quản lý nghỉ phép | Ctrl+C to stop', flush=True)
        print('Database:', app.config['DB'], flush=True)
    if args.open:
        threading.Timer(1, webbrowser.open, [addr]).start()
    serve(app, host=args.host, port=args.port)
