import io
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

from app import app, init, db, one, balance, attempts, EMP, SUP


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
        self.head = app.test_client()
        self.head.get('/login')
        resp = self.submit(self.head, '/login', name='Head', code='H', setup=app.config['SETUP'],
                           password='test-pass-123')
        self.assertEqual(resp.status_code, 302)
        for code, role, team in [('S', SUP, 'North'), ('T', SUP, 'South'),
                                 ('A', EMP, 'North'), ('B', EMP, 'South')]:
            self.action(self.head, 'new', code=code, role=role, team=team, name='Name-' + code,
                        password='test-pass-123', quota=4, shift='A')
        self.s, self.t, self.a, self.b = [self.login(c) for c in 'STAB']

    def login(self, code):
        client = app.test_client()
        client.get('/login')
        self.assertEqual(self.submit(client, '/login', code=code, password='test-pass-123').status_code, 302)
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

    def left(self):
        return balance(one("SELECT * FROM users WHERE code='A'"), 2030)

    def test_workflow_and_scope(self):
        self.apply(self.a)
        self.assertEqual(self.state(), 'sup')
        self.assertEqual(self.left(), (4, 2))
        self.assertEqual(self.action(self.t, 'approve', rid=1).status_code, 404)
        self.assertEqual(self.action(self.head, 'approve', rid=1).status_code, 403)
        self.assertEqual(self.action(self.a, 'approve', rid=1).status_code, 403)
        self.action(self.s, 'approve', rid=1)
        self.assertEqual(self.state(), 'hod')
        self.assertEqual(self.left(), (4, 2))
        self.assertEqual(self.action(self.s, 'approve', rid=1).status_code, 403)
        self.action(self.head, 'approve', rid=1)
        self.assertEqual(self.left(), (2, 0))
        self.assertEqual(self.state(), 'approved')
        self.action(self.head, 'approve', rid=1)
        self.action(self.a, 'cancel', rid=1)
        self.assertEqual(self.state(), 'approved')
        self.assertEqual(one('SELECT count(*) FROM events')[0], 3)
        self.apply(self.s)
        self.assertEqual(self.state(2), 'hod')
        self.assertEqual(self.action(self.s, 'approve', rid=2).status_code, 403)
        self.action(self.head, 'approve', rid=2)
        self.assertEqual(self.state(2), 'approved')

    def test_cancel_reject_overlap_quota(self):
        self.apply(self.a)
        self.apply(self.a, kind='SL')
        self.apply(self.a, '2030-04-03', '2030-04-05')
        self.assertEqual(one('SELECT count(*) FROM requests')[0], 1)
        self.action(self.s, 'reject', rid=1, note='')
        self.assertEqual(self.state(), 'sup')
        self.action(self.s, 'reject', rid=1, note='Missing note')
        self.assertEqual(self.state(), 'rejected')
        self.apply(self.a)
        self.action(self.s, 'approve', rid=2)
        self.action(self.a, 'cancel', rid=2)
        self.assertEqual(self.state(2), 'cancelled')
        self.assertEqual(self.left(), (4, 0))
        self.apply(self.a, kind='SL')
        self.action(self.s, 'approve', rid=3)
        self.action(self.head, 'reject', rid=3, note='Busy')
        self.assertEqual(self.state(3), 'rejected')
        self.assertEqual(self.left(), (4, 0))

    def test_shift_and_report(self):
        self.action(self.head, 'limits', A=1, B=2, C=3, D=4)
        self.action(self.head, 'holiday', day='2030-04-01')
        self.apply(self.a, '2030-03-30', '2030-04-02')
        self.assertEqual(self.left(), (4, 2))  # Sun 31 + Mon 1 excluded
        preview = self.b.get('/preview?start=2030-04-02&end=2030-04-02').json
        self.assertEqual(preview['busy'], ['02/04/2030 (2/1)'])
        self.apply(self.b, kind='SL')
        self.assertEqual(self.state(2), 'sup')
        self.assertNotIn('Name-B', self.s.get('/?month=2030-04').text)
        for client, n in [(self.head, 2), (self.a, 1), (self.s, 1), (self.t, 1)]:
            wb = load_workbook(io.BytesIO(client.get('/report.xlsx?month=2030-04').data))
            self.assertEqual(len(wb.sheetnames), 3)
            self.assertEqual(wb.worksheets[1].max_row, n+1)
            self.assertEqual(wb.worksheets[1]['I2'].value, 1)
            self.assertEqual(wb.worksheets[2].max_row, n+1)
            if client == self.s:
                self.assertEqual(wb.worksheets[1]['B2'].value, 'A')

    def test_manage_and_access(self):
        self.assertEqual(self.a.get('/?page=review').status_code, 403)
        self.assertEqual(self.s.get('/?page=team').status_code, 403)
        self.assertEqual(self.action(self.s, 'limits', A=3).status_code, 403)
        self.assertEqual(self.a.post('/action/apply').status_code, 400)
        self.assertEqual(self.apply(self.head).status_code, 403)
        uid = one("SELECT id FROM users WHERE code='A'")[0]
        self.action(self.head, 'edit', uid=uid, name='Name-A', team='North', shift='D', quota=6)
        self.assertEqual(self.a.get('/').status_code, 302)
        self.assertEqual(app.test_client().get('/report.xlsx').status_code, 302)
        self.assertEqual(one('SELECT shift FROM users WHERE id=?', uid)[0], 'D')


if __name__ == '__main__':
    unittest.main()
