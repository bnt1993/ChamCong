"""Weekly patterns anchored on Monday. Dated overrides always take priority."""
import json
from datetime import date,timedelta

CODES={'C1':['06:00','14:30'],'C2':['14:30','23:00'],'HC1':['08:00','17:30'],'HC2':['08:00','16:30']}
# Legacy leave records keep their original approved duration.
def minute(clock):
    h,m=map(int,clock.split(':'))
    return h*60+m

def duration(code):
    a,b=CODES[code]
    return minute(b)-minute(a)

def monday(day):
    return day-timedelta(days=day.weekday())

def at_day(patterns,changes,day):
    if day.isoformat() in changes:
        return changes[day.isoformat()]
    for start,seq in patterns:
        if start<=day:
            return seq[((day-start).days//7)%len(seq)]
    return 'HC1'

def load(q,uid):
    patterns=[(date.fromisoformat(a),seq.split(',')) for a,seq in q(
        'SELECT since,seq FROM rotations WHERE uid=? ORDER BY since DESC',(uid,))]
    changes=dict(q('SELECT day,code FROM overrides WHERE uid=?',(uid,)))
    return patterns,changes

def change(db,p,user,role,stamp):
    q=db.execute
    uid=p.get('id','').strip().upper()
    target=q("SELECT * FROM users WHERE id=? AND role IN ('employee','supervisor')",(uid,)).fetchone()
    if not target or not (role=='admin' or (role=='supervisor' and target['role']=='employee' and
        (target['dept'],target['team'])==(user['dept'],user['team']))):
        raise ValueError('Không có quyền phân ca nhân viên này.')
    start=date.fromisoformat(p.get('date',''))
    old=load(q,uid)
    kind=p.get('kind')
    if kind=='cycle' and role=='admin':
        start=monday(start)
        current=p.get('current')
        seq=({'C1':['C1','C2'],'C2':['C2','C1']}.get(current,[current])
             if current else p.get('seq','').split(','))
        if not (1<=len(seq)<=4 and all(k in CODES for k in seq)):
            raise ValueError('Chọn từ 1 đến 4 tuần trong chu kỳ.')
        q('INSERT OR REPLACE INTO rotations VALUES(?,?,?)',(uid,start.isoformat(),','.join(seq)))
    elif kind=='override':
        end=date.fromisoformat(p.get('until') or start.isoformat())
        code=p.get('code','')
        if code not in [*CODES,'auto'] or not 0<=(end-start).days<366:
            raise ValueError('Kiểm tra ca và khoảng ngày (tối đa 366 ngày).')
        for i in range((end-start).days+1):
            day=start+timedelta(days=i)
            if day.weekday()==6:
                continue
            if code=='auto':
                q('DELETE FROM overrides WHERE uid=? AND day=?',(uid,day.isoformat()))
            else:
                q('INSERT OR REPLACE INTO overrides VALUES(?,?,?)',(uid,day.isoformat(),code))
    else:
        raise ValueError('Không có quyền thiết lập chu kỳ.')
    new=load(q,uid)
    # Roll back the whole change if an existing leave would change meaning.
    for row in q("SELECT * FROM leaves WHERE uid=? AND start>=? AND status!='returned'",(uid,start.isoformat())):
        day=date.fromisoformat(row['start'][:10])
        if at_day(*old,day)!=at_day(*new,day):
            raise ValueError('Đã có đơn phép vào '+day.strftime('%d/%m/%Y')+'. Hãy giữ ca cũ cho ngày đó hoặc chọn khoảng khác.')
    q('INSERT INTO leave_history VALUES(?,?,?,?,?)',(None,user['id'],stamp,'schedule',
          json.dumps({k:p.get(k) for k in ('id','kind','seq','current','date','until','code')})))

def roster(q,people,plan):
    result={}
    days=[date.fromisoformat(d['date']) for d in plan]
    for p in people:
        if p['role'] not in ('employee','supervisor'):
            continue
        patterns,changes=load(q,p['id'])
        result[p['id']]=[at_day(patterns,changes,d) for d in days]
        p['cycles']=[{'since':a.isoformat(),'seq':seq} for a,seq in patterns]
        p['manual']=[i for i,d in enumerate(days) if d.isoformat() in changes]
    return result
