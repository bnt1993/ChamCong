"""Synthetic data for the isolated local demo."""
import calendar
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
                    'ABCAABCAAD'[i-1], 12))
    last = calendar.monthrange(today.year, today.month)[1]
    for n, (uid, day, count, kind, state) in enumerate([
        (6, 3, 2, 'SL', 'approved'), (7, 7, 3, 'AL', 'approved'), (8, 11, 1, 'UL', 'approved'),
        (4, 14, 2, 'AL', 'approved'), (5, 17, 1, 'SL', 'approved'), (9, 23, 2, 'AL', 'approved'),
        (6, 27, 1, 'AL', 'sup'), (4, 23, 2, 'AL', 'sup'), (10, 19, 1, 'EO', 'hod'),
        (7, 26, 2, 'UL', 'hod'), (5, 23, 1, 'AL', 'hod')], 1):
        team, shift = db.execute('SELECT team,shift FROM users WHERE id=?', (uid,)).fetchone()
        when = today.strftime('%d/%m/%Y 09:00')
        db.execute('INSERT INTO requests VALUES(?,?,?,?,?,?,?,?,?)',
                   (n, uid, team, shift, kind, 'Sắp xếp việc gia đình', '', state, when))
        d = today.replace(day=day)
        while count and d.day <= last and d.month == today.month:
            if d.weekday() != 6:
                db.execute('INSERT INTO days VALUES(?,?)', (n, str(d)))
                count -= 1
            d += timedelta(days=1)
        for actor, action in [(uid, 'Gửi đơn'), (2 if team == 'Kho nhập' else 3, 'Duyệt bước 1'), (1, 'Duyệt cuối')]:
            db.execute('INSERT INTO events(rid,actor,action,note,at) VALUES(?,?,?,?,?)', (n, actor, action, '', when))
            if (actor == uid and state == 'sup') or (actor in (2, 3) and state == 'hod'):
                break
