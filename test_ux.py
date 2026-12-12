"""Local isolated tests. Run after C++ is built and QR dependency installed."""
import datetime, http.cookiejar, json, tempfile, threading, unittest, urllib.request, urllib.error
from pathlib import Path
import server

class UXTest(unittest.TestCase):
 def test_ux(self):
  olddb,oldport=server.DB,server.PORT
  with tempfile.TemporaryDirectory() as temp:
   server.DB=Path(temp)/'existing.sqlite';server.initialize()
   with server.connect() as c:
    c.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'admin')",('Admin','admin@example.test',server.password_hash('test-admin-password')))
    c.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'customer')",('Customer','customer@example.test',server.password_hash('test-customer-password')))
    c.execute("INSERT INTO notifications(user_id,message,created) VALUES(2,'Previous notice','2026-01-01T12:00:00')")
   server.initialize()
   httpd=server.HTTPServer(('127.0.0.1',0),server.Handler);server.PORT=httpd.server_port;base=f'http://127.0.0.1:{server.PORT}';threading.Thread(target=httpd.serve_forever,daemon=True).start()
   def client():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
   def request(cl,path='/api/state',data=None,status=200,raw=False):
    req=urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers={'Origin':base,'Content-Type':'application/json'})
    try:r=cl.open(req)
    except urllib.error.HTTPError as e:r=e
    with r:
     self.assertEqual(r.code,status)
     if raw:return r.headers.get_content_type(),r.read()
     return json.load(r)
   def act(cl,action,status=200,**kw):return request(cl,'/api/action',dict(action=action,**kw),status)
   try:
    admin,cust,other,guest=[client() for _ in range(4)]
    act(admin,'login',email='admin@example.test',password='test-admin-password')
    act(cust,'login',email='customer@example.test',password='test-customer-password')
    self.assertEqual(request(cust)['notifications'][0]['message'],'Previous notice')
    act(other,'register',name='Other',email='other@example.test',password='test-other-password')
    act(cust,'profile',400,name='Bad',email='customer@example.test',current_password='wrong-password-123')
    act(cust,'profile',400,name='Customer',email='other@example.test',current_password='test-customer-password')
    act(cust,'profile',name='Updated Customer',email='updated@example.test',current_password='test-customer-password',new_password='new-customer-password',confirm_password='new-customer-password')
    self.assertEqual(request(cust)['user']['name'],'Updated Customer')
    act(guest,'login',400,email='updated@example.test',password='test-customer-password')
    act(cust,'login',email='updated@example.test',password='new-customer-password')
    act(admin,'event',name='Future test event',category='Music',venue_id=1,starts=(datetime.datetime.now()+datetime.timedelta(days=30)).isoformat(timespec='minutes'),description='Test',standard='50',vip='100',image='music.jpg')
    eid=next(e['id'] for e in request(admin)['events'] if e['name']=='Future test event')
    payload={'event':eid,'seats':['S1-1'],'service':False}
    quote=act(cust,'quote',**payload);self.assertEqual(quote['total'],5000)
    act(cust,'book',400,**payload,payment='success',expected_total=1)
    act(cust,'book',400,**payload,payment='failure',expected_total=5000)
    self.assertEqual(request(admin)['notifications'],[])
    b=act(cust,'book',**payload,payment='success',expected_total=5000)
    order=request(cust)['bookings'][0];code=order['tickets'][0]['code'];self.assertEqual(order['customer'],'Updated Customer');self.assertEqual(order['image'],'music.jpg')
    path='/api/ticket-qr?code='+code
    self.assertEqual(request(guest,path,status=401)['error'],'Sign in first.')
    request(other,path,status=404)
    mime,svg=request(cust,path,raw=True);self.assertEqual(mime,'image/svg+xml');self.assertIn(b'<path',svg)
    self.assertEqual(request(admin,path,raw=True)[1],svg)
    notice=request(admin)['notifications'][0];self.assertIn('New order #'+str(b['booking']),notice['message']);self.assertEqual(notice['is_read'],0)
    act(other,'read_notifications',ids=[notice['id']]);self.assertEqual(request(admin)['notifications'][0]['is_read'],0)
    act(admin,'read_notifications',ids=[notice['id']]);self.assertEqual(request(admin)['notifications'][0]['is_read'],1)
    act(cust,'cancel',id=b['booking']);request(cust,path,status=404);self.assertIn('cancelled',request(admin)['notifications'][0]['message'])
    act(cust,'book',**payload,payment='success');newcode=request(cust)['bookings'][0]['tickets'][0]['code'];act(admin,'checkin',code=newcode);act(admin,'checkin',400,code=newcode)
    self.assertEqual(request(cust)['bookings'][0]['tickets'][0]['admitted'],1)
    self.assertEqual(len(request(cust)['bookings']),2)
   finally:httpd.shutdown();httpd.server_close();server.DB=olddb;server.PORT=oldport
if __name__=='__main__':unittest.main(verbosity=2)
