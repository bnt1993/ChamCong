import unittest,tempfile,threading,json,http.client
from pathlib import Path
import app

class Test(unittest.TestCase):
 def test_workflow(self):
    tmp=tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    app.DB=Path(tmp.name)/'test.db'
    app.init()
    server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    self.addCleanup(server.server_close)
    self.addCleanup(server.shutdown)
    cookies={}
    def call(who,a,deny=False,**p):
        c=http.client.HTTPConnection(*server.server_address)
        c.request('POST','/'+a,json.dumps(p),{'X-App':'BNT','Cookie':cookies.get(who,'')})
        res=c.getresponse()
        if res.getheader('Set-Cookie'):cookies[who]=res.getheader('Set-Cookie').split(';')[0]
        d=json.loads(res.read())
        c.close()
        self.assertEqual('error' in d,deny,(who,a,d))
        return d
    pw='Sample!2345'
    call('a','setup',pw=pw)
    call('a','login',id='admin',pw=pw)
    for i,r,d,t in [('e','employee','D','1'),('s','supervisor','D','1'),('h','head','D','2'),('x','supervisor','D','2'),('y','head','F','1'),('z','employee','D','1')]:
        call('a','create',id=i,name=i,role=r,dept=d,team=t,pw=pw)
        call(i,'login',id=i,pw=pw)
    shift=dict(date='2025-01-01',start='08:00',finish='17:00')
    plan=call('e','state',month='2025-01')['plan']
    self.assertEqual(sum(d['minutes'] for d in plan),27*480)
    self.assertEqual(plan[3]['minutes'],480)
    self.assertEqual(plan[4]['minutes'],0)
    call('e','submit',True,date='2025-01-05',start='08:00',finish='17:00')
    call('e','submit',True,date='2025-01-04',start='12:00',finish='13:00')
    call('s','holiday',True,date='2025-01-01')
    call('e','submit',**shift)
    self.assertEqual(len(call('s','state',month='2026-02')['alerts']),1)
    for other in 'hxyz':
        self.assertFalse(call(other,'state')['alerts'])
    call('e','submit',True,**shift)
    call('e','create',True)
    for i in 'xyz':
        self.assertFalse(call(i,'state',month='2025-01')['shifts'])
    for i in 'exyha':
        call(i,'approve',True,num='1')
    call('s','approve',num='1')
    self.assertEqual(len(call('h','state')['alerts']),1)
    self.assertFalse(call('s','state')['alerts'])
    call('s','approve',True,num='1')
    call('y','approve',True,num='1')
    call('h','reject',num='1',reason='Sai giờ')
    self.assertEqual(len(call('e','state')['alerts']),1)
    self.assertFalse(call('h','state')['alerts'])
    call('z','submit',True,num='1',**shift)
    call('e','submit',num='1',**shift)
    call('h','approve',True,num='1')
    call('s','approve',num='1')
    call('h','approve',num='1')
    self.assertEqual(call('e','state',month='2025-01')['shifts'][0]['status'],'done')
    call('e','submit',True,num='1',**shift)
    self.assertEqual(call('e','state',month='2025-01')['shifts'][0]['minutes'],480)
    call('e','submit',date='2025-01-04',start='11:00',finish='14:00')
    self.assertEqual(call('e','state',month='2025-01')['shifts'][0]['minutes'],120)
    call('a','holiday',date='2025-01-01',until='2025-01-05')
    self.assertFalse(call('s','state')['alerts'])
    call('s','approve',True,num='2')
    self.assertFalse(call('e','state',month='2025-01')['shifts'])
    self.assertEqual(sum(x['minutes'] for x in call('z','state',month='2025-01')['plan']),23*480)
    call('e','submit',True,date='2025-01-03',start='08:00',finish='09:00')
    call('a','remove_day',date='2025-01-01')
    self.assertEqual(call('e','state',month='2025-01')['shifts'][0]['status'],'done')
    call('a','toggle',id='e')
    self.assertNotIn('me',call('e','state'))
    call('e','login',True,id='e',pw=pw)
if __name__=='__main__':unittest.main()
