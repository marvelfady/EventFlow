"""Run after building EventFlow: python -m unittest -v test_notifications_photos."""
import base64, datetime, tempfile, unittest, threading, urllib.request, urllib.error, http.cookiejar, json, sqlite3
from pathlib import Path
import server
# Small valid PNG image.
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/X2sAAAAASUVORK5CYII=')
class UpdateTest(unittest.TestCase):
 def test_update(self):
  olddb,oldport=server.DB,server.PORT
  with tempfile.TemporaryDirectory() as temp:
   server.DB=Path(temp)/'existing.sqlite'
   with sqlite3.connect(server.DB) as c:
    c.executescript(server.SCHEMA.replace(', is_read INTEGER NOT NULL DEFAULT 0',''))
    c.execute("INSERT INTO users VALUES(1,'Admin','admin@example.test',?,'admin')",(server.password_hash('admin-password-123'),))
    c.execute("INSERT INTO users VALUES(2,'Customer','customer@example.test',?,'customer')",(server.password_hash('customer-password-123'),))
    c.execute("INSERT INTO users VALUES(3,'Other','other@example.test',?,'customer')",(server.password_hash('other-password-123'),))
    c.execute("INSERT INTO notifications VALUES(1,2,'Existing notification','2026-01-01T12:00:00')")
   server.initialize();server.initialize()
   httpd=server.HTTPServer(('127.0.0.1',0),server.Handler);server.PORT=httpd.server_port;base=f'http://127.0.0.1:{server.PORT}'
   thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
   try:
    def client():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def req(cl,path='/api/state',data=None,status=200):
     q=urllib.request.Request(base+path,data=json.dumps(data).encode() if data else None,headers={'Origin':base,'Content-Type':'application/json'})
     try:r=cl.open(q)
     except urllib.error.HTTPError as e:r=e
     with r:self.assertEqual(r.code,status);return json.load(r)
    def act(cl,action,status=200,**kw):return req(cl,'/api/action',dict(action=action,**kw),status)
    admin,customer,other=client(),client(),client()
    for cl,em in [(admin,'admin'),(customer,'customer'),(other,'other')]:act(cl,'login',email=em+'@example.test',password=em+'-password-123')
    self.assertEqual(req(customer,'/api/notifications')['notifications'][0]['is_read'],0)
    act(other,'read_notifications',ids=[1]);self.assertEqual(req(customer)['notifications'][0]['is_read'],0)
    act(customer,'read_notifications',ids=[1]);self.assertEqual(req(customer)['notifications'][0]['is_read'],1)
    upload=base64.b64encode(PNG).decode()
    act(customer,'event_photo',403,id=1,image_upload=upload)
    act(admin,'event_photo',400,id=1,image_upload=base64.b64encode(b'<svg/>').decode())
    act(admin,'event_photo',id=1,image_upload=upload)
    image=next(e['image'] for e in req(customer)['events'] if e['id']==1)
    self.assertTrue(image.startswith('upload-'))
    with customer.open(base+'/images/'+image) as r:self.assertEqual(r.headers.get_content_type(),'image/png');self.assertEqual(r.read(),PNG)
    act(admin,'venue_photo',id=1,image_upload=upload)
    self.assertEqual(next(v['image'] for v in req(admin)['venues'] if v['id']==1),image)
    act(admin,'venue',name='New venue',location='Cairo',standard_rows=2,vip_rows=1,seats_per_row=5,image_upload=upload)
    act(admin,'event',name='New event',category='Music',venue_id=1,starts=(datetime.datetime.now()+datetime.timedelta(days=30)).isoformat(timespec='minutes'),description='Test event',standard='50',vip='100',image_upload=upload)
    eid=next(e['id'] for e in req(admin)['events'] if e['name']=='New event')
    self.assertEqual(next(e['image'] for e in req(admin)['events'] if e['id']==eid),image)
    act(customer,'book',event=eid,seats=['S1-1'],payment='success');b=req(customer)['bookings'][0];self.assertEqual(req(customer)['notifications'][0]['is_read'],0)
    act(admin,'checkin',code=b['tickets'][0]['code']);self.assertIn('checked in',req(customer)['notifications'][0]['message'])
    act(customer,'book',event=eid,seats=['S1-2'],payment='success');act(customer,'cancel',id=req(customer)['bookings'][0]['id']);self.assertIn('cancelled',req(customer)['notifications'][0]['message'])
    self.assertEqual(req(other)['notifications'],[])
   finally:httpd.shutdown();httpd.server_close();server.DB=olddb;server.PORT=oldport
if __name__=='__main__':unittest.main()
