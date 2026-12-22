import io
from datetime import datetime
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

from app import app, init, db, one, annual_used, attempts, EMP, SUP, now, migrate_requests, migrate_approvals


class LeaveTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        init(temp.name)
        app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
        attempts.clear()
        ctx = app.app_context()
        ctx.push()
        self.addCleanup(ctx.pop)
        self.addCleanup(db().close)
        mock = patch('app.notify')
        mock.start()
        self.addCleanup(mock.stop)
        self.admin = app.test_client()
        self.admin.get('/login')
        resp = self.submit(self.admin, '/login', name='Admin', code='ROOT', setup=app.config['SETUP'],
                           password='Test@123')
        self.assertEqual(resp.status_code, 302)
        for code, role, team in [('S', SUP, 'North'), ('T', SUP, 'South'),
                                 ('A', EMP, 'North'), ('B', EMP, 'South'), ('H', 'Head of Department', 'Head')]:
            self.action(self.admin, 'new', code=code, role=role, team=team, name='Head' if code == 'H' else 'Name-' + code,
                        password='012345', shift='A')
        with db():
            db().execute("UPDATE users SET must_change=0,password=(SELECT password FROM users WHERE code='ROOT')")
        self.head = self.login('H')
        self.s, self.t, self.a, self.b = [self.login(c) for c in 'STAB']

    def login(self, code):
        client = app.test_client()
        client.get('/login')
        self.assertEqual(self.submit(client, '/login', code=code, password='Test@123').status_code, 302)
        return client

    def submit(self, client, url, **data):
        with client.session_transaction() as s:
            data['csrf'] = s['csrf']
        res = client.post(url, data=data)
        if res.status_code == 302:
            client.get('/')
        return res

    def action(self, client, action, **kwargs):
        return self.submit(client, '/action/' + action, **kwargs)

    def apply(self, client, start='2030-04-01', end='2030-04-02', kind='AL'):
        return self.action(client, 'apply', start=start, end=end, kind=kind, reason='Private')

    def state(self, rid=1):
        return one('SELECT state FROM requests WHERE id=?', rid)[0]

    def used(self, year=2030):
        uid = one("SELECT id FROM users WHERE code='A'")[0]
        with patch('app.now', return_value=datetime(2030, 12, 31)):
            return annual_used(year, uid).get(uid, 0)

    def test_workflow_and_scope(self):
        self.apply(self.a)
        self.assertEqual(self.state(), 'sup')
        self.assertEqual(self.used(), 0)
        self.assertEqual(self.action(self.t, 'approve', rid=1).status_code, 404)
        self.assertEqual(self.action(self.head, 'approve', rid=1).status_code, 403)
        self.assertEqual(self.action(self.a, 'approve', rid=1).status_code, 403)
        self.assertEqual(self.action(self.head, 'reject', rid=1, note='No').status_code, 403)
        self.assertEqual(self.state(), 'sup')
        self.action(self.s, 'approve', rid=1)
        self.assertEqual(self.state(), 'approved')
        self.assertEqual(self.used(), 2)
        self.action(self.head, 'reject', rid=1, note='No')
        self.action(self.a, 'cancel', rid=1)
        self.assertEqual(self.state(), 'approved')
        self.assertEqual(one('SELECT count(*) FROM events')[0], 2)
        self.apply(self.s)
        self.assertEqual(self.state(2), 'hod')
        self.assertEqual(self.action(self.s, 'approve', rid=2).status_code, 403)
        self.assertEqual(self.action(self.t, 'approve', rid=2).status_code, 404)
        self.action(self.head, 'approve', rid=2)
        self.assertEqual(self.state(2), 'approved')
        wb = load_workbook(io.BytesIO(self.head.get('/report.xlsx?month=2030-04').data))
        self.assertEqual(wb['Đơn nghỉ']['N2'].value, 'Không áp dụng')
        self.assertIn('Đã duyệt · Head', wb['Đơn nghỉ']['O2'].value)

    def test_only_supervisor_requests_reach_head(self):
        self.apply(self.a)
        self.apply(self.s)
        self.apply(self.b)
        head = self.head.get('/?page=review').text.split('id="results"')[1].split('</tbody>')[0]
        self.assertIn('data-open="r2"', head)
        self.assertNotIn('data-open="r1"', head)
        self.assertNotIn('data-open="r3"', head)
        group = self.s.get('/?page=review').text.split('id="results"')[1].split('</tbody>')[0]
        self.assertIn('data-open="r1"', group)
        self.assertNotIn('data-open="r2"', group)
        self.assertNotIn('data-open="r3"', group)
        full = self.head.get('/?page=list&month=2030-04').text
        for rid in (1, 3):
            dialog = full.split(f'id="r{rid}"')[1].split('</dialog>')[0]
            self.assertIn('Chỉ xem', dialog)
            self.assertNotIn('/action/approve', dialog)
            self.assertNotIn('/action/reject', dialog)
        self.assertIn('/action/approve', full.split('id="r2"')[1].split('</dialog>')[0])

    def test_legacy_approvals(self):
        self.apply(self.a)  # confirmed by supervisor
        self.apply(self.b)  # missing confirmation
        self.apply(self.s)  # still waiting for Head
        self.apply(self.a, '2030-04-03', '2030-04-04')  # old closed decision
        with db():
            db().execute("UPDATE requests SET state='hod' WHERE id IN (1,2)")
            db().execute("UPDATE requests SET state='rejected' WHERE id=4")
            db().executemany("""INSERT INTO events(rid,actor,action,note,at)
                VALUES(?,(SELECT id FROM users WHERE code=?),?,'','02/04/2030 07:00')""",
                [(1,'S','Duyệt bước 1'), (4,'S','Duyệt bước 1'), (4,'H','Từ chối')])
        # The old state alone never grants the Head access to approve Employee requests.
        self.assertEqual(self.action(self.head, 'approve', rid=1).status_code, 403)
        with db():
            migrate_approvals()
            migrate_approvals()
        self.assertEqual([self.state(i) for i in range(1,5)], ['approved','sup','hod','rejected'])
        self.assertEqual(self.used(), 2)
        self.assertEqual(one('SELECT COUNT(*) FROM events WHERE rid=1')[0], 2)
        self.assertEqual(one('SELECT revision FROM requests WHERE id=1')[0], 1)
        book = load_workbook(io.BytesIO(self.head.get('/report.xlsx?month=2030-04').data))
        self.assertIn('Từ chối · Head', book['Đơn nghỉ']['O2'].value)
        self.assertIn('Đã duyệt · Name-S', book['Đơn nghỉ']['N5'].value)
        self.assertEqual(book['Đơn nghỉ']['O5'].value, 'Chỉ xem')

    def test_cancel_reject_overlap(self):
        self.apply(self.a)
        self.apply(self.a, kind='SL')
        self.assertEqual(one('SELECT count(*) FROM requests')[0], 1)
        self.action(self.s, 'reject', rid=1, note='')
        self.assertEqual(self.state(), 'sup')
        self.action(self.s, 'reject', rid=1, note='Missing note')
        self.assertEqual(self.state(), 'rejected')
        self.apply(self.a)
        self.action(self.a, 'cancel', rid=2)
        self.assertEqual(self.state(2), 'cancelled')
        self.assertEqual(self.used(), 0)
        self.apply(self.a, kind='SL')
        self.action(self.s, 'reject', rid=3, note='Busy')
        self.assertEqual(self.state(3), 'rejected')
        self.assertEqual(self.used(), 0)

    def test_shift_and_report(self):
        self.action(self.admin, 'limits', A=1, B=2, C=3, D=4)
        self.action(self.admin, 'holiday', day='2030-04-01')
        self.apply(self.a, '2030-03-30', '2030-04-02')
        self.assertEqual(one('SELECT COUNT(*) FROM days')[0], 2)  # Sun 31 + Mon 1 excluded
        preview = self.b.get('/preview?start=2030-04-02&end=2030-04-02').json
        self.assertEqual(preview['busy'], ['02/04/2030 (2/1)'])
        self.apply(self.b, kind='SL')
        self.assertEqual(self.state(2), 'sup')
        self.assertNotIn('Name-B', self.s.get('/?month=2030-04').text)
        for client, n in [(self.head, 2), (self.a, 1), (self.s, 1), (self.t, 1)]:
            wb = load_workbook(io.BytesIO(client.get('/report.xlsx?month=2030-04').data))
            self.assertEqual(len(wb.sheetnames), 3)
            self.assertEqual(wb.worksheets[1].max_row, n+1)
            self.assertEqual(wb.worksheets[1]['J2'].value, 1)
            self.assertEqual(wb.worksheets[2].max_row, n+1)
            if client == self.s:
                self.assertEqual(wb.worksheets[1]['B2'].value, 'A')

    def test_employee_revision_and_approval_snapshot(self):
        self.apply(self.a)
        original = one('SELECT * FROM requests WHERE id=1')
        self.assertEqual(original['written_on'], now().date().isoformat())
        data = dict(rid=1, written_on='2030-03-15', start='2030-03-31',
                    end='2030-04-04', kind='AL', reason='Updated')
        self.assertEqual(self.action(self.head, 'revise', **data).status_code, 403)
        for client in (self.b, self.s):
            self.assertEqual(self.action(client, 'revise', **data).status_code, 404)
        self.action(self.admin, 'limits', A=1, B=2, C=2, D=2)
        preview = self.a.get('/preview?rid=1&start=2030-04-01&end=2030-04-04').json
        self.assertNotIn('available', preview)
        self.assertEqual(preview['busy'], [])
        self.action(self.a, 'revise', **data)
        updated = one('SELECT * FROM requests WHERE id=1')
        self.assertEqual(updated['revision'], 1)
        self.assertEqual(original['created'], updated['created'])
        self.assertEqual(updated['written_on'], '2030-03-15')
        self.assertEqual(updated['start_date'], '2030-03-31')  # Sunday retained on form
        self.assertEqual(self.used(), 0)
        self.action(self.s, 'approve', rid=1, revision=0)
        self.assertEqual(self.state(), 'sup')
        self.action(self.s, 'approve', rid=1, revision=1)
        self.assertEqual(self.state(), 'approved')
        data.update(kind='SL', revision=1)
        self.action(self.a, 'revise', **data)
        self.assertEqual(one('SELECT kind FROM requests WHERE id=1')[0], 'AL')
        self.assertEqual(self.used(), 4)
        wb = load_workbook(io.BytesIO(self.a.get('/report.xlsx?month=2030-04').data))
        detail = wb['Đơn nghỉ']
        self.assertEqual(detail['M2'].value.date().isoformat(), '2030-03-15')
        self.assertEqual(detail['G2'].value.date().isoformat(), '2030-03-31')
        self.assertEqual(detail['I2'].value, 34)
        self.assertIn('Đã duyệt · Name-S', detail['N2'].value)
        self.assertEqual(detail['O2'].value, 'Chỉ xem')
        self.assertNotIn('data-open="edit1"', self.a.get('/?page=list&month=2030-04').text)

    def test_revise_validation_and_direct_supervisor_request(self):
        self.apply(self.a)
        self.apply(self.a, '2030-04-06', '2030-04-06', 'SL')
        data = dict(rid=1, start='2030-04-05', end='2030-04-01', kind='AL', reason='Reversed dates')
        self.action(self.a, 'revise', **data)
        data.update(start='2030-04-06', end='2030-04-06', kind='SL')
        self.action(self.a, 'revise', **data)
        self.assertEqual(self.used(), 0)
        self.assertEqual(one('SELECT revision FROM requests WHERE id=1')[0], 0)
        self.action(self.a, 'cancel', rid=1)
        self.action(self.a, 'revise', **data)
        self.assertEqual(self.state(), 'cancelled')
        self.apply(self.s)
        self.action(self.s, 'revise', rid=3, kind='SL', start='2030-04-01', end='2030-04-01',
                    written_on='2030-03-29', reason='Doctor')
        self.assertEqual(one('SELECT revision FROM requests WHERE id=3')[0], 1)
        self.assertEqual(self.state(3), 'hod')
        self.action(self.head, 'reject', rid=3, revision=1, note='Busy')
        self.assertEqual(self.state(3), 'rejected')
        page = self.s.get('/?page=list&month=2030-04').text
        self.assertIn('Không áp dụng', page)
        self.assertNotIn('data-open="edit3"', page)

    def test_hours_across_shifts_and_months(self):
        self.action(self.admin, 'holiday', day='2030-04-01')
        uid = one("SELECT id FROM users WHERE code='A'")[0]
        for shift, label, expected in [('A', '1', '17 giờ'), ('B', '2', '17 giờ'),
                                       ('C', 'HC1', '17 giờ'), ('D', 'HC2', '19 giờ')]:
            self.action(self.admin, 'edit', uid=uid, name='Name-A', team='North', active='on',
                        shift=shift)
            self.a = self.login('A')
            data = self.a.get('/preview?start=2030-03-30&end=2030-04-02').json
            self.assertEqual((data['shift'], data['count'], data['duration']), (label, 2, expected))
        self.apply(self.a, '2030-03-30', '2030-04-02')
        self.action(self.s, 'approve', rid=1)
        for m in ('2030-03', '2030-04'):
            book = load_workbook(io.BytesIO(self.a.get('/report.xlsx?month=' + m).data))
            detail = book['Đơn nghỉ']
            self.assertEqual(detail['H1'].value, 'Đến ngày')
            self.assertEqual(detail['I1'].value, 'Tổng số giờ nghỉ')
            self.assertEqual(detail['I2'].value, 19)
            self.assertEqual(detail['P2'].value, 9.5)
            self.assertEqual(book['Tổng hợp']['H2'].value, 9.5)
            self.assertEqual(book['Theo ngày']['H2'].value, 9.5)
        self.assertEqual(self.used(), 2)

    def test_shift_changes_only_affect_new_requests(self):
        self.apply(self.a)
        values = {f'hours_{s}': '7' for s in 'ABCD'}
        values.update({f'minutes_{s}': '45' for s in 'ABCD'})
        self.assertEqual(self.action(self.s, 'hours', **values).status_code, 403)
        self.action(self.admin, 'hours', **values)
        self.assertEqual(one("SELECT minutes FROM shift_duration WHERE shift='A'")[0], 465)
        self.action(self.a, 'revise', rid=1, start='2030-04-01', end='2030-04-03',
                    reason='Change dates', kind='AL', written_on='2030-03-26')
        self.apply(self.a, '2030-04-04', '2030-04-04')
        book = load_workbook(io.BytesIO(self.a.get('/report.xlsx?month=2030-04').data))
        detail = book['Đơn nghỉ']
        self.assertEqual(detail['I2'].value, 7.75)
        self.assertEqual(detail['I3'].value, 25.5)
        self.assertEqual(book['Tổng hợp']['I2'].value, 33.25)

    def test_migration_from_original_schema(self):
        with db():
            # Recreate the request table as it existed before the upgrade.
            db().execute('DROP TABLE requests')
            db().execute("""CREATE TABLE requests(
                id INTEGER PRIMARY KEY, uid INTEGER NOT NULL REFERENCES users,
                team TEXT NOT NULL, shift TEXT NOT NULL, kind TEXT NOT NULL,
                reason TEXT NOT NULL, link TEXT NOT NULL, state TEXT NOT NULL, created TEXT NOT NULL
            )""")
            db().execute("""INSERT INTO requests VALUES(
                1,4,'North','D','AL','Old','','sup','08/04/2030 07:12')""")
            db().executemany('INSERT INTO days VALUES(1,?)', [('2030-04-10',), ('2030-04-12',)])
            migrate_requests()
            migrate_requests()
            row = one('SELECT * FROM requests WHERE id=1')
            self.assertEqual(row['daily_minutes'], 570)
            self.assertEqual((row['written_on'], row['start_date'], row['end_date'], row['revision']),
                             ('2030-04-08', '2030-04-10', '2030-04-12', 0))
        self.assertIn('19 giờ', self.a.get('/?page=list&month=2030-04').text)

    def test_used_days_by_year_and_person(self):
        # An older account can have a stored allowance. It no longer limits applications.
        with db():
            db().execute("UPDATE users SET quota=1 WHERE code='A'")
        self.action(self.admin, 'holiday', day='2030-04-01')
        self.apply(self.a, '2030-03-30', '2030-04-04')
        self.action(self.s, 'approve', rid=1)
        self.assertEqual(self.used(), 4)  # 30 March and 2–4 April
        self.apply(self.a, '2030-03-28', '2030-03-29', 'SL')
        self.action(self.s, 'approve', rid=2)
        self.apply(self.s, '2030-03-30', '2030-03-30')
        self.action(self.head, 'approve', rid=3)
        self.apply(self.a, '2029-01-02', '2029-01-02')
        self.action(self.s, 'approve', rid=4)
        self.assertEqual(self.used(2029), 1)
        self.assertEqual(self.used(), 4)
        with patch('app.now', return_value=datetime(2030, 4, 2, 10)):
            home = self.a.get('/?month=2030-06').text
            self.assertIn('Phép năm đã sử dụng</p><strong>2 ngày</strong>', home)
            self.assertNotIn('Phép năm còn lại', home)
            self.assertIn('Phép năm đã sử dụng</p><strong>1 ngày</strong>', self.s.get('/?month=2030-04').text)
            self.assertIn('Phép năm đã sử dụng</p><strong>0 ngày</strong>', self.b.get('/?month=2030-04').text)
            team = self.admin.get('/?page=team&month=2030-04').text
            self.assertIn('Đã dùng 2 ngày AL năm 2030', team)
            self.assertNotIn('name="quota"', team)
        with patch('app.now', return_value=datetime(2029, 12, 31)):
            self.assertEqual(annual_used(2030), {})

    def test_long_leave_without_annual_limit(self):
        self.apply(self.a, '2030-04-01', '2030-04-19')
        self.assertEqual(self.state(), 'sup')
        self.action(self.a, 'revise', rid=1, start='2030-04-01', end='2030-04-20',
                    reason='Change dates', kind='AL', written_on='2030-03-26')
        self.assertEqual(self.used(), 0)
        self.action(self.s, 'approve', rid=1, revision=1)
        self.assertEqual(self.used(), 17)  # 12/04/2030 is the projected Hung Kings holiday.

    def test_manage_and_access(self):
        self.assertEqual(self.a.get('/?page=review').status_code, 403)
        self.assertEqual(self.s.get('/?page=team').status_code, 403)
        self.assertEqual(self.action(self.s, 'limits', A=3).status_code, 403)
        self.assertEqual(self.a.post('/action/apply').status_code, 400)
        self.assertEqual(self.apply(self.head).status_code, 403)
        uid = one("SELECT id FROM users WHERE code='A'")[0]
        self.action(self.admin, 'edit', uid=uid, name='Name-A', team='North', shift='D')
        self.assertEqual(self.a.get('/').status_code, 302)
        self.assertEqual(app.test_client().get('/report.xlsx').status_code, 302)
        self.assertEqual(one('SELECT shift FROM users WHERE id=?', uid)[0], 'D')


    def test_import_access_and_password(self):
        for client in [self.head,self.a,self.s]:
            self.assertEqual(client.get('/staff/template.xlsx').status_code,403)
            self.assertEqual(self.submit(client,'/staff/import').status_code,403)
            self.assertEqual(self.action(client,'new').status_code,403)
        template = self.admin.get('/staff/template.xlsx')
        book = load_workbook(io.BytesIO(template.data))
        sheet = book.active
        self.assertEqual([c.value for c in sheet[1]], ['ID','Họ và Tên','Khu vực','Nhóm','Bộ phận','Chức vụ'])
        def upload():
            data = io.BytesIO()
            book.save(data)
            data.seek(0)
            return self.submit(self.admin,'/staff/import',shift='D',staff=(data,'staff.xlsx'))
        for i in (2,3):
            for n,v in enumerate(['0012','Nguyễn Hương','Kho','Ca 2','BP','Supervisor'],1):
                sheet.cell(i,n,v)
        self.assertEqual(upload().status_code,302)
        for bad in ['a', '=1+1', None]:
            sheet['A3'] = bad
            self.assertEqual(upload().status_code,302)
            self.assertFalse(one("SELECT id FROM users WHERE code='0012'"))
        sheet['A3'] = '0013'
        with patch('app.secrets.randbelow',side_effect=[42,42,567890]):
            response = upload()
        credentials = load_workbook(io.BytesIO(response.data)).active
        self.assertEqual(credentials['A2'].value,'0012')
        pw = credentials['C2'].value
        self.assertEqual(pw,'000042')
        self.assertNotEqual(pw,credentials['C3'].value)
        row = one("SELECT * FROM users WHERE code='0012'")
        self.assertEqual((row['shift'],row['role'],row['must_change']),('D',EMP,1))
        self.assertEqual(row['position'],'Supervisor')
        self.assertNotEqual(row['password'],pw)
        client = app.test_client()
        client.get('/login')
        self.submit(client,'/login',code='0012',password=pw)
        self.assertEqual(client.get('/report.xlsx').location,'/first-password')
        self.action(client,'password',old=pw,password='Changed!7')
        self.assertEqual(client.get('/').status_code,200)

    def test_groups_departments_and_admin(self):
        self.apply(self.b)
        self.assertEqual(self.action(self.admin,'approve',rid=1).status_code,404)
        self.assertEqual(self.apply(self.admin).status_code,403)
        self.assertEqual(self.admin.get('/report.xlsx').status_code,403)
        self.action(self.admin,'edit',uid=2,name='Name-S',team='North',active='on',shift='A',groups='5')
        self.assertEqual(self.s.get('/').status_code,302)
        self.s=self.login('S')
        self.action(self.s,'approve',rid=1)
        self.assertEqual(self.state(1),'approved')
        self.action(self.admin,'edit',uid=4,name='Name-A',team='North',active='on',shift='A',area='Other')
        self.a=self.login('A')
        self.apply(self.a)
        self.assertFalse(one('SELECT 1 FROM requests WHERE uid=4'))
        for uid in (2,4):
            self.action(self.admin,'edit',uid=uid,name='User',team='North',active='on',shift='A',department='Other',area='B')
        self.a=self.login('A')
        self.apply(self.a)
        self.assertEqual(self.state(2),'sup')
        self.assertNotIn('data-open="r2"',self.head.get('/?page=list&month=2030-04').text)
        self.assertEqual(self.action(self.head,'approve',rid=2).status_code,404)
        self.action(self.admin,'edit',uid=2,name='User',team='North',active='on',shift='A',role=EMP)
        self.assertEqual(one('SELECT role FROM users WHERE id=2')[0],SUP)
        self.action(self.admin,'edit',uid=1,name='Root',team='North',active='on',shift='A',role=EMP)
        self.assertEqual(one('SELECT role FROM users WHERE id=1')[0],'Admin')

    def test_promotion_and_history(self):
        self.apply(self.a)
        self.action(self.s,'approve',rid=1)
        self.action(self.admin,'edit',uid=2,name='Name-S',team='North',active='on',shift='A',role='Head of Department')
        self.assertEqual(one('SELECT role FROM users WHERE id=2')[0],'Head of Department')
        self.assertEqual(one("SELECT actor_role FROM events WHERE actor=2")[0],SUP)
        self.assertIn('Name-S', self.a.get('/?page=list&month=2030-04').text)
        self.action(self.admin,'edit',uid=5,name='Name-B',team='South',active='on',shift='A',role=SUP)
        self.b=self.login('B')
        self.apply(self.b)
        self.assertEqual(self.state(2),'hod')

    def test_shared_calendar(self):
        self.apply(self.a)
        for client in (self.s,self.head,self.a):
            self.assertEqual(self.action(client,'holiday',day='2030-04-01').status_code,403)
        self.action(self.admin,'holiday',day='2030-03-31',until='2030-04-01',name='Nghỉ chung',kind='public')
        self.action(self.admin,'holiday',day='2030-12-31',until='2031-01-01',name='Cuối năm',kind='company')
        for client in [self.a,self.b,self.s,self.head,self.admin]:
            month = client.get('/?page=calendar&month=2030-04').text
            year = client.get('/?page=calendar&month=2030-04&view=year').text
            self.assertIn('Nghỉ chung',month)
            self.assertNotIn('Cuối năm',month)
            self.assertIn('Cuối năm',year)
            self.assertEqual(year.count('class="panel mini"'),12)
            self.assertEqual('id="schedule"' in year,client==self.admin)
        self.action(self.s,'approve',rid=1)
        self.assertEqual(self.state(),'sup')
        self.action(self.s,'approve',rid=1,revision=1)
        self.assertEqual(self.used(),1)
        self.action(self.admin,'holiday',day='2030-04-01',remove=1)
        self.assertEqual(self.used(),2)
        self.action(self.admin,'holiday',day='2030-04-01',until='2030-04-02',name='Đổi lịch')
        self.assertEqual(self.used(),0)
        self.assertIn('0 giờ', self.a.get('/?page=list&month=2030-04').text)


    def test_password_rules_and_temp_reset(self):
        for bad in ('12345','1234567','12345X','１２３４５６'):
            self.action(self.admin,'new',name='New',team='North',code='U',role=EMP,shift='A',password=bad)
            self.assertIsNone(one("SELECT 1 FROM users WHERE code='U'"))
        self.action(self.admin,'edit',uid=4,name='Name-A',team='North',active='on',shift='A',
                    password='000042',position='Tổ trưởng')
        c=app.test_client()
        c.get('/login')
        self.submit(c,'/login',code='A',password='000042',remember='1')
        self.assertEqual(c.get('/').location, '/first-password')
        self.assertFalse(c.get_cookie('nghiphep_user_4'))
        self.assertEqual(c.get('/first-password').text.count('data-rule='),4)
        for bad in ['A!1234','abc!123','Abc1234','Abcdef!', 'ABC 123','AB1e\u0301aa']:
            self.action(c,'password',old='000042',password=bad,remember='1')
            self.assertEqual(c.get('/').location, '/first-password')
            self.assertFalse(c.get_cookie('nghiphep_user_4'))
        self.action(c,'password',old='000042',password='Đabc!12',remember='1')
        self.assertEqual(c.get('/').status_code,200)
        self.assertTrue(c.get_cookie('nghiphep_user_4'))
        self.assertIn('Tổ trưởng',c.get('/').text)
        self.action(c,'password',old='Đabc!12',password='notvalid')
        self.assertEqual(one('SELECT COUNT(*) FROM saved_logins')[0],1)
        self.action(c,'password',old='Đabc!12',password='New!456')
        self.assertIsNone(c.get_cookie('nghiphep_user_4'))
        self.assertEqual(one('SELECT COUNT(*) FROM saved_logins')[0],0)

    def test_temp_throttle(self):
        self.action(self.admin,'edit',uid=4,name='A',team='North',active='on',shift='A',password='000042')
        c=app.test_client()
        c.get('/login')
        for i in range(5):
            self.assertEqual(self.submit(c,'/login',code='A',password='000043').status_code,400)
        self.assertIn('10 phút',self.submit(c,'/login',code='A',password='000042').text)
        with db():
            db().execute('UPDATE temp_failures SET until=0')
        self.assertEqual(self.submit(c,'/login',code='A',password='000042').status_code,302)

    def test_remember_two_accounts_and_revoke(self):
        c=app.test_client()
        c.get('/login')
        self.assertFalse(self.a.get_cookie('nghiphep_user_4'))
        for code in ('A','B'):
            self.submit(c,'/login',code=code,password='Test@123',remember='1')
            self.submit(c,'/logout',switch='1')
        self.assertEqual(c.get('/login').text.count('class="saved-account"'),2)
        cookie=c.get_cookie('nghiphep_user_4')
        self.assertTrue(cookie.http_only)
        self.assertEqual(cookie.same_site,'Strict')
        self.assertEqual(cookie.max_age,2592000)
        self.assertNotEqual(cookie.value,one('SELECT digest FROM saved_logins WHERE uid=4')[0])
        self.assertNotIn(cookie.value, c.get('/login').text)
        self.submit(c,'/login',saved=4)
        with c.session_transaction() as state:
            self.assertEqual(state['id'],4)
        self.assertNotEqual(cookie.value,c.get_cookie('nghiphep_user_4').value)
        self.submit(c,'/logout')
        self.assertIsNone(c.get_cookie('nghiphep_user_4'))
        self.assertEqual(c.get('/login').text.count('class="saved-account"'),1)
        c.set_cookie('nghiphep_user_4',cookie.value)
        self.assertEqual(self.submit(c,'/login',saved=4).status_code,400)
        self.submit(c,'/login',saved=5,forget='1')
        self.assertIsNone(c.get_cookie('nghiphep_user_5'))
        self.assertEqual(one('SELECT COUNT(*) FROM saved_logins')[0],0)

    def test_expiry_and_admin_revoke(self):
        c=app.test_client()
        c.get('/login')
        for reason in ['expiry','reset']:
            self.submit(c,'/login',code='A',password='Test@123',remember='1')
            self.submit(c,'/logout',switch='1')
            if reason=='expiry':
                with db():
                    db().execute('UPDATE saved_logins SET expires=1')
            else:
                self.action(self.admin,'edit',uid=4,name='A',team='North',active='on',shift='A',password='010203')
            self.assertEqual(self.submit(c,'/login',saved=4).status_code,400)
            self.assertNotIn('class="saved-account"',c.get('/login').text)

    def test_old_template(self):
        template = self.admin.get('/staff/template.xlsx')
        book=load_workbook(io.BytesIO(template.data))
        book.active.delete_cols(6)
        book.active.append(['Old01','Nguyễn An','Kho','Nhập','Vận hành'])
        data=io.BytesIO()
        book.save(data)
        data.seek(0)
        res=self.submit(self.admin,'/staff/import',shift='A',staff=(data,'v13.xlsx'))
        self.assertEqual(res.status_code,200)
        self.assertEqual(one("SELECT position FROM users WHERE code='Old01'")[0],'')


    def test_vietnam_statutory_calendar(self):
        from app import year_calendar, workdays, parse_day
        dates, plan = year_calendar(2026)
        self.assertEqual((plan['total'], plan['makeup']), (12, 1))
        self.assertNotIn('2026-07-27', dates)
        self.assertIn('2026-11-24', dates)
        self.assertIn('2026-02-16', dates)
        self.assertIn('2026-02-20', dates)
        self.assertIn('2026-09-01', dates)
        self.assertEqual(dates['2026-04-27']['origin'],'2026-04-26')
        self.assertNotIn('2026-08-31', dates)
        dates, plan = year_calendar(2027)
        self.assertEqual((plan['total'], plan['makeup']), (13, 1))
        for d in ('01-01','02-04','02-08','04-16','04-30','05-01','07-27','09-02','09-03','11-24'):
            self.assertIn('2027-'+d, dates)
        self.assertEqual(dates['2027-02-09']['origin'],'2027-02-07')
        self.assertNotIn('2027-02-10',dates)
        self.assertNotIn('2027-05-03',dates)
        self.assertEqual(workdays(parse_day('2027-02-03'),parse_day('2027-02-10')),
                         ['2027-02-03','2027-02-10'])
        for client in [self.a,self.s,self.head,self.admin]:
            result=client.get('/?page=calendar&month=2027-02&view=year').text
            self.assertIn('Ngày Tổ quốc tri ân',result)
            self.assertIn('11483/TB-BNV',result)
            self.assertEqual('id="annual-plan"' in result,client==self.admin)
        self.assertIn('Dự kiến', self.a.get('/?page=calendar&month=2028-01').text)

    def test_vietnam_company_plans_and_repricing(self):
        from app import year_calendar, refresh_vietnam_calendar
        url='/action/annual-plan?month=2027-09'
        for client in (self.a,self.s,self.head):
            self.assertEqual(self.submit(client,url,before=1,adjacent=1).status_code,403)
        self.apply(self.a,'2027-09-01','2027-09-04')
        self.apply(self.b,'2027-02-03','2027-02-10')
        self.action(self.t,'approve',rid=2)
        def days(rid):
            return [r[0] for r in db().execute('SELECT day FROM days WHERE rid=? ORDER BY day',(rid,))]
        self.assertEqual(days(1),['2027-09-01','2027-09-04'])
        self.assertEqual(days(2),['2027-02-03','2027-02-10'])
        self.submit(self.admin,url,before=1,adjacent=1)
        self.assertEqual(days(1),['2027-09-03','2027-09-04'])
        self.assertEqual(days(2),['2027-02-03','2027-02-04'])
        self.assertIn('2027-09-01',year_calendar(2027)[0])
        self.action(self.s,'approve',rid=1,revision=0)
        self.assertEqual(self.state(),'sup')
        version = one('SELECT revision FROM requests WHERE id=1')[0]
        with db():
            refresh_vietnam_calendar()
            refresh_vietnam_calendar()
        self.assertEqual(one('SELECT revision FROM requests WHERE id=1')[0],version)
        self.submit(self.admin,url,before=0,adjacent=3)
        self.assertEqual(days(1),['2027-09-03','2027-09-04'])
        self.submit(self.admin,url,reset=1)
        self.assertEqual(days(1),['2027-09-01','2027-09-04'])
        self.assertEqual(days(2),['2027-02-03','2027-02-10'])

    def test_vietnam_company_overlap(self):
        from app import year_calendar
        self.action(self.admin,'holiday',day='2027-09-03',name='Nghỉ toàn kho')
        self.apply(self.a,'2027-09-01','2027-09-04')
        self.action(self.s,'approve',rid=1)
        self.assertEqual(self.used(2027),2)
        dates,_=year_calendar(2027)
        self.assertEqual(dates['2027-09-03']['manual']['name'],'Nghỉ toàn kho')
        self.assertIn('Nghỉ toàn kho', self.a.get('/?page=calendar&month=2027-09').text)
        self.submit(self.admin,'/action/annual-plan?month=2027-09',before=2,adjacent=1)
        self.assertEqual(self.used(2027),1)
        self.action(self.admin,'holiday',day='2027-09-03',remove='1')
        self.assertEqual(self.used(2027),2)
        self.action(self.admin,'holiday',day='2027-09-02',remove='1')
        self.assertIn('2027-09-02',year_calendar(2027)[0])
        self.assertEqual(self.used(2027),2)
        self.assertEqual(self.a.get('/preview?start=2027-09-01&end=2027-09-04').json['duration'],'17 giờ')
        wb=load_workbook(io.BytesIO(self.a.get('/report.xlsx?month=2027-09').data))
        self.assertEqual(wb['Đơn nghỉ']['I2'].value,17)


if __name__ == '__main__':
    unittest.main()
