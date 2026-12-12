"""Isolated cancellation and refund tests using the existing C++ engine."""
import datetime, http.cookiejar, json, tempfile, threading, unittest, urllib.request, urllib.error, sqlite3
from pathlib import Path
import server

class EventManagementTest(unittest.TestCase):
 def test_lifecycle(self):
  olddb,oldport=server.DB,server.PORT
  with tempfile.TemporaryDirectory() as temp:
   server.DB=Path(temp)/'old.sqlite'
   # Simulate an existing installation without the two refund columns.
   with server.connect() as c:
    c.executescript(server.SCHEMA)
    c.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'admin')",('Admin','admin@example.test',server.password_hash('test-admin-password')))
   server.initialize();server.initialize()
   httpd=server.HTTPServer(('127.0.0.1',0),server.Handler);server.PORT=httpd.server_port;base=f'http://127.0.0.1:{server.PORT}';threading.Thread(target=httpd.serve_forever,daemon=True).start()
   def client():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
   def req(cl,path='/api/state',data=None,status=200):
    r=urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers={'Origin':base,'Content-Type':'application/json'})
    try:res=cl.open(r)
    except urllib.error.HTTPError as e:res=e
    with res:self.assertEqual(res.code,status);return json.load(res)
   def act(cl,action,status=200,**kw):return req(cl,'/api/action',dict(action=action,**kw),status)
   try:
    admin,a,b,other,guest=[client() for _ in range(5)]
    act(admin,'login',email='admin@example.test',password='test-admin-password')
    for cl,name in [(a,'Alice'),(b,'Bob'),(other,'Other')]:act(cl,'register',name=name,email=name.lower()+'@example.test',password='test-customer-password')
    def create(name,venue=1):
     act(admin,'event',name=name,category='Music',venue_id=venue,starts=(datetime.datetime.now()+datetime.timedelta(days=30)).isoformat(timespec='minutes'),description='Test event',standard='50',vip='100',image='music.jpg')
     return next(e['id'] for e in req(admin)['events'] if e['name']==name)
    eid=create('Cancelled show');otherid=create('Other show');empty=create('Empty show')
    def book(cl,event,seat):return act(cl,'book',event=event,seats=[seat],service=False,payment='success')['booking']
    a1=book(a,eid,'S1-1');a2=book(a,eid,'V1-1');b1=book(b,eid,'S1-2');book(other,otherid,'S1-1')
    prior=book(other,eid,'S1-3');act(other,'cancel',id=prior)
    old_other=req(other);old_a=req(a);old_b=req(b);code=old_a['bookings'][0]['tickets'][0]['code']
    act(a,'cancel_event',403,id=eid);act(guest,'delete_event',401,id=empty)
    act(admin,'delete_event',400,id=eid);act(admin,'archive_event',400,id=eid);act(admin,'delete_venue',400,id=1)
    result=act(admin,'cancel_event',id=eid);self.assertEqual((result['orders'],result['customers'],result['refund_amount']),(3,2,20000))
    for cl,old,amount in [(a,old_a,15000),(b,old_b,5000)]:
     data=req(cl);self.assertEqual(len(data['notifications']),len(old['notifications'])+1);self.assertIn('Event cancelled: Cancelled show',data['notifications'][0]['message']);self.assertEqual(data['notifications'][0]['is_read'],0)
     self.assertEqual(sum(x['refund_amount'] for x in data['bookings']),amount)
     for order in data['bookings']:
      self.assertEqual(order['status'],'Cancelled');self.assertTrue(all(not t['active'] for t in order['tickets']));self.assertEqual(order['refund_amount'],order['total'])
     self.assertNotIn(eid,[e['id'] for e in data['events']])
    self.assertEqual(req(other)['notifications'],old_other['notifications']);self.assertEqual(req(other)['bookings'],old_other['bookings'])
    req(a,'/api/ticket-qr?code='+code,status=404);act(admin,'checkin',400,code=code);act(a,'book',400,event=eid,seats=['S1-1'],payment='success')
    act(admin,'cancel_event',400,id=eid);self.assertEqual(len(req(a)['notifications']),len(old_a['notifications'])+1)
    act(admin,'archive_event',id=eid);act(admin,'delete_event',400,id=eid);act(admin,'delete_event',id=empty)
    self.assertNotIn(empty,[e['id'] for e in req(admin)['events']]);self.assertEqual(next(e['status'] for e in req(admin)['events'] if e['id']==eid),'Archived')
    act(admin,'venue',name='Unused venue',location='Test',standard_rows=1,vip_rows=0,seats_per_row=3,image='arena.jpg');vid=next(v['id'] for v in req(admin)['venues'] if v['name']=='Unused venue');act(admin,'delete_venue',id=vid)
    admitted_code=next(t['code'] for x in req(other)['bookings'] if x['event_id']==otherid for t in x['tickets']);act(admin,'checkin',code=admitted_code);act(admin,'cancel_event',400,id=otherid)
    self.assertEqual(next(x['status'] for x in req(other)['bookings'] if x['event_id']==otherid),'Confirmed')
    with server.connect() as c:self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])
   finally:httpd.shutdown();httpd.server_close();server.DB=olddb;server.PORT=oldport
if __name__=='__main__':unittest.main(verbosity=2)
