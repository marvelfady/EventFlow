"""Integration smoke test using a temporary database and actual compiled C++ engine."""
import tempfile, unittest, threading, urllib.request, urllib.error, http.cookiejar, json, datetime
from pathlib import Path
import server
class Integration(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();server.DB=Path(cls.tmp.name)/'test.sqlite';server.initialize()
  with server.connect() as c:c.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'admin')",('Admin','admin@example.test',server.password_hash('test-admin-password')))
  cls.http=server.HTTPServer(('127.0.0.1',0),server.Handler);server.PORT=cls.http.server_port;cls.base=f'http://127.0.0.1:{server.PORT}'
  cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
 @classmethod
 def tearDownClass(cls):
  cls.http.shutdown();cls.http.server_close();cls.tmp.cleanup()
 def client(self):return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
 def req(self,client,path='/api/state',data=None,expected=200):
  req=urllib.request.Request(self.base+path,data=json.dumps(data).encode() if data else None,headers={'Origin':self.base,'Content-Type':'application/json'})
  try:r=client.open(req)
  except urllib.error.HTTPError as e:r=e
  with r:self.assertEqual(r.status if hasattr(r,'status') else r.code,expected);return json.load(r)
 def act(self,client,action,expected=200,**data):return self.req(client,'/api/action',dict(action=action,**data),expected)
 def test_core(self):
  total,items,msg=server.core('book',[('V1-1','VIP',100000,1),('S1-1','Standard',50000,1)],10,1000)
  self.assertEqual(total,137000);self.assertEqual(items,[('VIP',91000),('Standard',46000)]);self.assertIn('confirmed',msg)
  with self.assertRaises(ValueError):server.core('quote',[('S1-1','Standard',50000,0)],0,0)
  with self.assertRaises(ValueError):server.core('quote',[('S1-1','Standard',50000,1)]*2,0,0)
 def test_workflow(self):
  admin=self.client();customer=self.client();guest=self.client();d=self.req(guest);self.assertEqual((len(d['events']),len(d['venues'])),(5,3))
  self.act(admin,'login',email='admin@example.test',password='test-admin-password');self.assertEqual(self.req(admin)['user']['role'],'admin')
  self.act(admin,'event',name='Test event',category='Music',venue_id=1,starts=(datetime.datetime.now()+datetime.timedelta(days=30)).isoformat(timespec='minutes'),description='Test',standard='500',vip='1000',discount=10,service='10',image='music.jpg')
  eid=next(e['id'] for e in self.req(admin)['events'] if e['name']=='Test event')
  self.act(customer,'register',name='Customer',email='customer@example.test',password='test-customer-password');self.assertEqual(self.req(customer)['user']['role'],'customer')
  self.act(customer,'venue',403,name='Forbidden')
  payload=dict(event=eid,seats=['V1-1','S1-1'],service=True)
  self.assertEqual(self.act(customer,'quote',**payload)['total'],137000)
  self.act(customer,'book',400,**payload,payment='failure');self.assertFalse(self.req(customer)['bookings'])
  b=self.act(customer,'book',**payload,payment='success');self.assertEqual(b['total'],137000)
  self.act(customer,'book',400,**payload,payment='success');self.assertEqual(len(self.req(customer)['notifications']),1)
  self.act(customer,'cancel',id=b['booking']);self.assertTrue(next(s['available'] for s in self.req(customer,f'/api/seats?event={eid}')['seats'] if s['id']=='V1-1'))
  self.act(customer,'book',**payload,payment='success');code=self.req(customer)['bookings'][0]['tickets'][0]['code'];self.act(admin,'checkin',code=code);self.act(admin,'checkin',400,code=code)
  self.assertEqual(len(self.req(admin)['bookings']),2);self.assertEqual(self.req(guest)['bookings'],[])
if __name__=='__main__':unittest.main(verbosity=2)
