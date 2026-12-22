"""Synthetic data for the isolated local demo."""
from datetime import timedelta
from werkzeug.security import generate_password_hash


def seed(db, today):
    pw = generate_password_hash('Demo@12345')
    names = ['Hoàng Hải Nam', 'Nguyễn An', 'Vũ Hương', 'Trần Minh Anh', 'Đỗ Nhật Linh',
             'Lê Quang Huy', 'Bùi Tuấn Kiệt', 'Phạm Thanh Hà', 'Võ Khánh Ly', 'Trịnh Gia Bảo']
    for i, name in enumerate(names, 1):
        code = ['HOD', 'SUP', 'SUP2'][i-1] if i <= 3 else f'NV{i-3:02}'
        role = 'Head of Department' if i == 1 else 'Supervisor' if i <= 3 else 'Employee'
        db.execute('INSERT INTO users(id,code,name,password,role,team,shift,quota) VALUES(?,?,?,?,?,?,?,?)',
                   (i, code, name, pw, role, 'Kho xuất' if i in (3, 8, 9, 10) else 'Kho nhập',
                    'ABCAABCAAD'[i-1], 0))
    db.execute("UPDATE users SET area='Kho A',department='Vận hành'")
    for n, (uid, day, count, kind, state) in enumerate([
        (6, 3, 2, 'SL', 'approved'), (7, 7, 3, 'AL', 'approved'), (8, 11, 1, 'UL', 'approved'),
        (4, 14, 2, 'AL', 'approved'), (5, 17, 1, 'SL', 'approved'), (9, 23, 2, 'AL', 'approved'),
        (6, 27, 1, 'AL', 'sup'), (4, 23, 2, 'AL', 'sup'), (10, 19, 1, 'EO', 'approved'),
        (2, 26, 2, 'UL', 'hod'), (5, 23, 1, 'AL', 'sup')], 1):
        team, shift = db.execute('SELECT team,shift FROM users WHERE id=?', (uid,)).fetchone()
        when = today.strftime('%d/%m/%Y 09:00')
        start = d = today.replace(day=day)
        days = []
        while count and d.month == today.month:
            if d.weekday() != 6:
                days.append(str(d))
                count -= 1
            d += timedelta(days=1)
        minutes = db.execute('SELECT minutes FROM shift_duration WHERE shift=?', (shift,)).fetchone()[0]
        db.execute("""INSERT INTO requests(id, uid, team, shift, kind, reason, link, state, created,
                      written_on, start_date, end_date, daily_minutes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (n, uid, team, shift, kind, 'Sắp xếp việc gia đình', '', state,
                    when, str(today), str(start), days[-1], minutes))
        db.executemany('INSERT INTO days VALUES(?,?)', [(n, day) for day in days])
        db.execute('INSERT INTO events(rid,actor,action,note,at) VALUES(?,?,?,?,?)',
                   (n, uid, 'Gửi đơn', '', when))
        if state == 'approved':
            approver = 2 if team == 'Kho nhập' else 3
            db.execute('INSERT INTO events(rid,actor,action,note,at) VALUES(?,?,?,?,?)',
                       (n, approver, 'Duyệt đơn', '', when))


def add_admin(db, today):
    db.execute("""INSERT INTO users(code,name,password,role,team,shift,quota)
                  VALUES('ADMIN','Quản trị viên',?,'Admin','Quản trị','A',0)""",
               (generate_password_hash('Demo@12345'),))
    for day, name, kind in [(1,'Ngày lễ mẫu','public'), (21,'Nghỉ toàn công ty','company')]:
        db.execute('INSERT OR IGNORE INTO holidays(day,name,kind) VALUES(?,?,?)',
                   (str(today.replace(day=day)), name, kind))
