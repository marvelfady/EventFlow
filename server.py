"""Local HTTP and SQLite adapter. Booking rules and pricing run in main.cpp."""
import base64, binascii, hashlib, hmac, json, os, secrets, sqlite3, subprocess, sys, webbrowser, getpass, re
from pathlib import Path
from datetime import datetime, timedelta
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from http.cookies import SimpleCookie
ROOT=Path(__file__).resolve().parent
WEB=ROOT/'web'; DB=Path(os.environ.get('EVENTFLOW_DB',str(ROOT/'eventflow.sqlite')))
PORT=int(os.environ.get('EVENTFLOW_PORT','8765')); sessions={}
IMAGES=['comedy.jpg','theater.jpg','arts.jpg','music.jpg','summer.jpg','arena.jpg','horizon.jpg']
SCHEMA='''
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('admin','customer')));
CREATE TABLE IF NOT EXISTS venues(id INTEGER PRIMARY KEY,name TEXT NOT NULL,location TEXT NOT NULL,standard_rows INTEGER NOT NULL,vip_rows INTEGER NOT NULL,seats_per_row INTEGER NOT NULL,image TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,name TEXT NOT NULL,category TEXT NOT NULL,venue_id INTEGER NOT NULL REFERENCES venues(id),starts TEXT NOT NULL,description TEXT NOT NULL,standard INTEGER NOT NULL,vip INTEGER NOT NULL,discount INTEGER NOT NULL DEFAULT 0,service INTEGER NOT NULL DEFAULT 0,image TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'Published');
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),event_id INTEGER NOT NULL REFERENCES events(id),total INTEGER NOT NULL,status TEXT NOT NULL DEFAULT 'Confirmed',created TEXT NOT NULL,service INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY,booking_id INTEGER NOT NULL REFERENCES bookings(id),event_id INTEGER NOT NULL REFERENCES events(id),seat TEXT NOT NULL,kind TEXT NOT NULL,price INTEGER NOT NULL,code TEXT UNIQUE NOT NULL,active INTEGER NOT NULL DEFAULT 1,admitted INTEGER NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS unique_active_seat ON tickets(event_id,seat) WHERE active=1;
CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),message TEXT NOT NULL,created TEXT NOT NULL, is_read INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS uploaded_images(name TEXT PRIMARY KEY, mime TEXT NOT NULL, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT);
'''
def connect():
 c=sqlite3.connect(DB);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');return c
def seed(c):
 if c.execute("SELECT 1 FROM metadata WHERE key='seeded'").fetchone():return
 c.executemany('INSERT INTO venues VALUES(NULL,?,?,?,?,?,?)', [('Theatro Arkan','Sheikh Zayed, Giza',10,2,10,'horizon.jpg'),('Teatro 90','New Cairo',8,2,10,'arena.jpg'),('Ewart Memorial Hall','AUC Tahrir Square, Cairo',12,3,10,'arts.jpg')])
 # Previously selected TicketsMarche sample catalog; images and seat layouts are illustrative.
 c.executemany('INSERT INTO events(name,category,venue_id,starts,description,standard,vip,image) VALUES(?,?,?,?,?,?,?,?)',[
 ('Masr Betdhak','Comedy',1,'2026-12-16T20:00','An evening of Egyptian stand-up comedy.',45000,75000,'comedy.jpg'),('El Leila El Kebira','Theatre',2,'2026-12-17T20:00','A celebration of Egyptian theatre and storytelling.',55000,95000,'theater.jpg'),('Hunters Dance Crew','Dance',2,'2026-12-18T19:00','An energetic live dance performance.',65000,110000,'summer.jpg'),('Christmas Concert','Music',3,'2026-12-18T20:00','A festive evening of live music.',60000,100000,'music.jpg'),('Trauma Stand Up Comedy Special','Comedy',2,'2026-12-19T21:00','A live stand-up comedy special.',60000,150000,'comedy.jpg')])
 c.execute("INSERT INTO metadata VALUES('seeded','1')")
def initialize():
 with connect() as c:
  c.executescript(SCHEMA)
  if not any(r[1]=='is_read' for r in c.execute('PRAGMA table_info(notifications)')):
   c.execute('ALTER TABLE notifications ADD COLUMN is_read INTEGER NOT NULL DEFAULT 0')
  if not any(r[1]=='refund_amount' for r in c.execute('PRAGMA table_info(bookings)')):
   c.execute('ALTER TABLE bookings ADD COLUMN refund_amount INTEGER NOT NULL DEFAULT 0')
  if not any(r[1]=='cancel_reason' for r in c.execute('PRAGMA table_info(bookings)')):
   c.execute("ALTER TABLE bookings ADD COLUMN cancel_reason TEXT NOT NULL DEFAULT ''")
  for table in ('events','bookings'):
   if not any(r[1]=='addons_json' for r in c.execute(f'PRAGMA table_info({table})')):
    c.execute(f"ALTER TABLE {table} ADD COLUMN addons_json TEXT NOT NULL DEFAULT '{{}}'")
  if '--empty' not in sys.argv:seed(c)
  else:c.execute("INSERT OR IGNORE INTO metadata VALUES('seeded','1')")
def password_hash(p,salt=None):
 salt=salt or secrets.token_hex(16);return salt+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),600000).hex()
def valid_password(p):
 if not isinstance(p,str) or not 12<=len(p)<=128:raise ValueError('Use a password of 12–128 characters.')
def text(v,n=150):
 if not isinstance(v,str) or not v.strip() or len(v)>n:raise ValueError('Enter valid text (up to '+str(n)+' characters).')
 return v.strip()
def email_value(v):
 v=text(v,254).lower()
 if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v):raise ValueError('Enter a valid email.')
 return v
def integer(v,lo,hi):
 if isinstance(v,bool):raise ValueError('Invalid number.')
 try:n=int(v)
 except (ValueError,TypeError):raise ValueError('Invalid number.')
 if str(n)!=str(v) or not lo<=n<=hi:raise ValueError(f'Enter a whole number from {lo} to {hi}.')
 return n
def money(v,lo=1):
 from decimal import Decimal,InvalidOperation
 try:
  x=Decimal(str(v))*100
  if not x.is_finite() or x!=x.to_integral_value() or not lo<=x<=100000000:raise ValueError()
  return int(x)
 except (InvalidOperation,ValueError):raise ValueError('Enter a valid EGP amount, with up to two decimal places.')
MAX_IMAGE=5*1024*1024
UPLOAD_RE=r'upload-[0-9a-f]{64}\.(?:jpg|png|webp)'
def image(c,d):
 upload=d.get('image_upload')
 if upload:
  if not isinstance(upload,str) or len(upload)>((MAX_IMAGE+2)//3)*4:raise ValueError('Image must be at most 5 MB.')
  try:raw=base64.b64decode(upload,validate=True)
  except (ValueError,binascii.Error):raise ValueError('Invalid image data.')
  if not raw or len(raw)>MAX_IMAGE:raise ValueError('Image must be at most 5 MB.')
  if raw.startswith(b'\xff\xd8\xff') and raw.endswith(b'\xff\xd9'):ext,mime='jpg','image/jpeg'
  elif raw.startswith(b'\x89PNG\r\n\x1a\n') and raw.endswith(b'IEND\xaeB`\x82'):ext,mime='png','image/png'
  elif len(raw)>=16 and raw[:4]==b'RIFF' and raw[8:12]==b'WEBP' and int.from_bytes(raw[4:8],'little')+8==len(raw):ext,mime='webp','image/webp'
  else:raise ValueError('Choose a JPG, PNG or WebP image.')
  name='upload-'+hashlib.sha256(raw).hexdigest()+'.'+ext
  c.execute('INSERT OR IGNORE INTO uploaded_images VALUES(?,?,?)',(name,mime,raw));return name
 v=d.get('image')
 if v in IMAGES:return v
 if isinstance(v,str) and re.fullmatch(UPLOAD_RE,v) and c.execute('SELECT 1 FROM uploaded_images WHERE name=?',(v,)).fetchone():return v
 return 'arena.jpg'
def notices(c,u):return rows(c,'SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC',(u['id'],)) if u else []
def add_notice(c,uid,message):c.execute('INSERT INTO notifications(user_id,message,created) VALUES(?,?,?)',(uid,message,datetime.now().isoformat(timespec='seconds')))
def notify_admins(c,message):
 for row in c.execute("SELECT id FROM users WHERE role='admin'").fetchall():add_notice(c,row['id'],message)
def ticket_qr(code):
 import qrcode
 qr=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=1,border=4)
 qr.add_data(code);qr.make(fit=True);matrix=qr.get_matrix();n=len(matrix)
 path=''.join(f'M{x} {y}h1v1h-1z' for y,row in enumerate(matrix) for x,dark in enumerate(row) if dark)
 return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" shape-rendering="crispEdges"><rect width="{n}" height="{n}" fill="white"/><path d="{path}" fill="black"/></svg>'.encode('ascii')
def executable():
 paths=[ROOT/'bin/EventFlow.exe',ROOT/'bin/Release/EventFlow.exe',ROOT/'bin/Debug/EventFlow.exe',ROOT/'bin/eventflow']
 found=[p for p in paths if p.is_file()]
 if not found:raise RuntimeError('Build main.cpp first using Build_EventFlow.bat.')
 return max(found,key=lambda p:p.stat().st_mtime)
def core(action,rows,discount,service):
 header=(f'{action}_addons {len(rows)} {discount} {len(service)} '+ ' '.join(map(str,service))) if isinstance(service,list) else f'{action} {len(rows)} {discount} {service}'
 command=header+'\n'+''.join(f'{a} {b} {p} {ok}\n' for a,b,p,ok in rows)
 r=subprocess.run([str(executable())],input=command,text=True,capture_output=True,timeout=10,cwd=ROOT)
 lines=r.stdout.splitlines()
 if not lines or r.returncode or not lines[0].startswith('OK '):raise ValueError(lines[0][6:] if lines and lines[0].startswith('ERROR ') else 'C++ engine could not complete the request.')
 return int(lines[0].split()[1]),[(x.split()[0],int(x.split()[1])) for x in lines[1:1+len(rows)]],next((x[7:] for x in lines if x.startswith('NOTICE ')),None)
def rows(c,q,args=()):return [dict(r) for r in c.execute(q,args)]
ADDONS={'parking':'Parking pass','refreshments':'Food & drinks','merchandise':'Event merchandise'}
def events(c):
 data=rows(c,'SELECT e.*,v.name AS venue,v.location,v.standard_rows,v.vip_rows,v.seats_per_row FROM events e JOIN venues v ON e.venue_id=v.id ORDER BY starts')
 for e in data:e['addons']=json.loads(e.pop('addons_json'))
 return data
def seats(c,e):
 occupied={r[0] for r in c.execute('SELECT seat FROM tickets WHERE event_id=? AND active=1',(e['id'],))}
 return [{'id':f'{prefix}{r}-{s}','kind':kind,'available':f'{prefix}{r}-{s}' not in occupied} for prefix,kind,n in [('V','VIP',e['vip_rows']),('S','Standard',e['standard_rows'])] for r in range(1,n+1) for s in range(1,e['seats_per_row']+1)]
def booking(c,u,d,action):
 eid=integer(d.get('event'),1,2**31-1); e=next((e for e in events(c) if e['id']==eid),None)
 if not e or e['status']!='Published':raise ValueError('Event is not available.')
 if datetime.fromisoformat(e['starts'])<=datetime.now():raise ValueError('This event has already started. Choose a future event.')
 chosen=d.get('seats'); available={s['id']:s for s in seats(c,e)}
 if not isinstance(chosen,list) or not 1<=len(chosen)<=10 or any(not isinstance(s,str) or s not in available for s in chosen):raise ValueError('Choose 1–10 valid seats.')
 selected=[available[s] for s in chosen];legacy=e['service'] if d.get('service') is True else 0
 keys=d.get('addons',[])
 if not isinstance(keys,list) or any(not isinstance(k,str) or k not in ADDONS or not e['addons'].get(k) for k in keys) or len(keys)!=len(set(keys)):raise ValueError('Invalid or unavailable add-on. Refresh event details.')
 purchased={k:e['addons'][k] for k in keys}
 if legacy:purchased['service']=legacy
 fees=list(purchased.values());fee=sum(fees)
 inputs=[(s['id'],s['kind'],e['vip'] if s['kind']=='VIP' else e['standard'],int(s['available'])) for s in selected]
 total,items,notice=core(action,inputs,e['discount'],fees)
 if action=='quote':return {'total':total,'items':items,'addons':purchased}
 if ('expected_total' in d and integer(d['expected_total'],1,2**53-1)!=total) or ('expected_addons' in d and d['expected_addons']!=purchased):raise ValueError('Price changed. Return to seat selection to refresh the quote.')
 if d.get('payment')!='success':raise ValueError('Simulated payment declined. No seats were booked.')
 now=datetime.now().isoformat(timespec='seconds');bid=c.execute('INSERT INTO bookings(user_id,event_id,total,created,service,addons_json) VALUES(?,?,?,?,?,?)',(u['id'],eid,total,now,fee,json.dumps(purchased))).lastrowid
 for s,(kind,price) in zip(selected,items):c.execute('INSERT INTO tickets(booking_id,event_id,seat,kind,price,code) VALUES(?,?,?,?,?,?)',(bid,eid,s['id'],kind,price,secrets.token_hex(8).upper()))
 c.execute('INSERT INTO notifications(user_id,message,created) VALUES(?,?,?)',(u['id'],notice,now));notify_admins(c,f'New order #{bid} — {u["name"]} · {e["name"]}. {notice}');return {'booking':bid,'total':total}
def history(c,u):
 q='SELECT b.*,e.name,e.starts,e.image,v.name AS venue,u.name AS customer FROM bookings b JOIN events e ON e.id=b.event_id JOIN venues v ON v.id=e.venue_id JOIN users u ON u.id=b.user_id'
 data=rows(c,q+(' WHERE b.user_id=?' if u['role']=='customer' else '')+' ORDER BY b.id DESC',(u['id'],) if u['role']=='customer' else ())
 for b in data:
  b['tickets']=rows(c,'SELECT * FROM tickets WHERE booking_id=?',(b['id'],));b['addons']=json.loads(b.pop('addons_json'))
  if not b['addons'] and b['service']:b['addons']={'service':b['service']}
 return data
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(WEB),**kw)
 def end_headers(self):
  self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' blob:; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");super().end_headers()
 def reply(self,d,status=200,cookie=None):
  b=json.dumps(d,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)))
  if cookie is not None:self.send_header('Set-Cookie',cookie)
  self.end_headers();self.wfile.write(b)
 def token(self):
  cookie=SimpleCookie(self.headers.get('Cookie',''));return cookie['session'].value if 'session' in cookie else ''
 def user(self,c):
  session=sessions.get(self.token());return c.execute('SELECT id,name,email,role FROM users WHERE id=?',(session[0],)).fetchone() if session and session[1]>datetime.now() else None
 def do_GET(self):
  url=urlparse(self.path)
  if re.fullmatch('/images/'+UPLOAD_RE,url.path):
   with connect() as c:r=c.execute('SELECT mime,data FROM uploaded_images WHERE name=?',(url.path.split('/')[-1],)).fetchone()
   if not r:return self.send_error(404)
   self.send_response(200);self.send_header('Content-Type',r['mime']);self.send_header('Content-Length',str(len(r['data'])));self.end_headers();self.wfile.write(r['data']);return
  if not url.path.startswith('/api/'):
   if url.path not in ('/','/index.html','/style.css','/app.js') and not re.fullmatch(r'/images/[a-z]+\.jpg',url.path):return self.send_error(404)
   return super().do_GET()
  try:
   with connect() as c:
    u=self.user(c)
    if url.path=='/api/state':return self.reply({'user':dict(u) if u else None,'events':[e for e in events(c) if e['status']=='Published' or (u and u['role']=='admin')],'venues':rows(c,'SELECT * FROM venues ORDER BY name'),'bookings':history(c,u) if u else [],'notifications':notices(c,u)})
    if url.path=='/api/notifications':
     if not u:return self.reply({'error':'Sign in first.'},401)
     return self.reply({'user_id':u['id'],'notifications':notices(c,u)})
    if url.path=='/api/ticket-qr':
     if not u:return self.reply({'error':'Sign in first.'},401)
     code=parse_qs(url.query).get('code',[''])[0]
     t=c.execute("SELECT t.code,b.user_id FROM tickets t JOIN bookings b ON b.id=t.booking_id WHERE t.code=? AND t.active=1 AND b.status='Confirmed'",(code,)).fetchone()
     if not t or (u['role']!='admin' and t['user_id']!=u['id']):return self.reply({'error':'Ticket not found.'},404)
     try:svg=ticket_qr(t['code'])
     except ImportError:return self.reply({'error':'Install the QR dependency: python -m pip install -r requirements-ux.txt'},503)
     self.send_response(200);self.send_header('Content-Type','image/svg+xml');self.send_header('Content-Length',str(len(svg)));self.end_headers();self.wfile.write(svg);return
    if url.path=='/api/seats':
     eid=int(parse_qs(url.query)['event'][0]);e=next((e for e in events(c) if e['id']==eid and (e['status']=='Published' or u and u['role']=='admin')),None)
     if not e:raise ValueError('Event not found.')
     return self.reply({'seats':seats(c,e),'event':e})
    self.reply({'error':'Not found'},404)
  except (ValueError,KeyError,IndexError) as e:self.reply({'error':str(e)},400)
 def do_POST(self):
  if self.path!='/api/action':return self.reply({'error':'Not found'},404)
  if self.headers.get('Origin') not in (f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}'):return self.reply({'error':'Invalid origin'},403)
  try:
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<=7*1024*1024 or self.headers.get_content_type()!='application/json':raise ValueError('Invalid request.')
   d=json.loads(self.rfile.read(n));a=d['action'];cookie=None
   with connect() as c:
    c.execute('BEGIN IMMEDIATE');u=self.user(c)
    if a in ('register','login'):
     em=email_value(d.get('email'));p=d.get('password');valid_password(p)
     if a=='register':
      c.execute('INSERT INTO users(name,email,password,role) VALUES(?,?,?,\'customer\')',(text(d.get('name')),em,password_hash(p)))
     u=c.execute('SELECT * FROM users WHERE email=?',(em,)).fetchone()
     if not u or not hmac.compare_digest(u['password'],password_hash(p,u['password'].split(':')[0])):raise ValueError('Invalid email or password.')
     sessions.pop(self.token(),None);tok=secrets.token_urlsafe(32);sessions[tok]=(u['id'],datetime.now()+timedelta(hours=8));cookie=f'session={tok}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800';result={'ok':True}
    elif a=='logout':sessions.pop(self.token(),None);cookie='session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0';result={'ok':True}
    elif not u:return self.reply({'error':'Sign in first.'},401)
    elif a=='profile' and u['role']=='customer':
     current=d.get('current_password');valid_password(current)
     stored=c.execute('SELECT password FROM users WHERE id=?',(u['id'],)).fetchone()[0]
     if not hmac.compare_digest(stored,password_hash(current,stored.split(':')[0])):raise ValueError('Current password is incorrect.')
     name=text(d.get('name'));em=email_value(d.get('email'));new=d.get('new_password','')
     if new:
      valid_password(new)
      if new!=d.get('confirm_password'):raise ValueError('New passwords do not match.')
     c.execute('UPDATE users SET name=?,email=?,password=? WHERE id=?',(name,em,password_hash(new) if new else stored,u['id']))
     if new or em!=u['email']:
      for tok,session in list(sessions.items()):
       if session[0]==u['id'] and tok!=self.token():sessions.pop(tok,None)
     result={'ok':True}
    elif a=='read_notifications':
     ids=d.get('ids')
     if not isinstance(ids,list) or len(ids)>1000:raise ValueError('Invalid notification list.')
     c.executemany('UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?',[(integer(i,1,2**31-1),u['id']) for i in ids]);result={'ok':True}
    elif a in ('quote','book') and u['role']=='customer':result=booking(c,u,d,a)
    elif a=='cancel' and u['role']=='customer':
     bid=integer(d.get('id'),1,2**31-1);b=c.execute('SELECT b.*,e.starts FROM bookings b JOIN events e ON e.id=b.event_id WHERE b.id=? AND user_id=?',(bid,u['id'])).fetchone()
     if not b or b['status']!='Confirmed' or datetime.fromisoformat(b['starts'])<=datetime.now() or c.execute('SELECT 1 FROM tickets WHERE booking_id=? AND admitted=1',(bid,)).fetchone():raise ValueError('This booking cannot be cancelled.')
     c.execute("UPDATE bookings SET status='Cancelled' WHERE id=?",(bid,));c.execute('UPDATE tickets SET active=0 WHERE booking_id=?',(bid,));add_notice(c,u['id'],f'Booking #{bid} cancelled.');notify_admins(c,f'Order #{bid} cancelled by {u["name"]}.');result={'ok':True}
    elif u['role']!='admin':return self.reply({'error':'Administrator access required.'},403)
    elif a=='venue':
     values=(text(d.get('name')),text(d.get('location')),integer(d.get('standard_rows'),1,20),integer(d.get('vip_rows'),0,10),integer(d.get('seats_per_row'),1,20),image(c,d))
     c.execute('INSERT INTO venues(name,location,standard_rows,vip_rows,seats_per_row,image) VALUES(?,?,?,?,?,?)',values);result={'ok':True}
    elif a in ('delete_event','archive_event','cancel_event'):
     eid=integer(d.get('id'),1,2**31-1)
     e=c.execute('SELECT * FROM events WHERE id=?',(eid,)).fetchone()
     if not e:raise ValueError('Event not found.')
     orders=c.execute('SELECT * FROM bookings WHERE event_id=? ORDER BY id',(eid,)).fetchall()
     confirmed=[b for b in orders if b['status']=='Confirmed']
     if a=='delete_event':
      if orders or c.execute('SELECT 1 FROM tickets WHERE event_id=?',(eid,)).fetchone():raise ValueError('This event has booking history. Cancel or archive it instead.')
      c.execute('DELETE FROM events WHERE id=?',(eid,));result={'ok':True,'deleted':True}
     elif a=='archive_event':
      if confirmed:raise ValueError('Cancel confirmed bookings before archiving this event.')
      c.execute("UPDATE events SET status='Archived' WHERE id=?",(eid,));result={'ok':True}
     else:
      if e['status']!='Published':raise ValueError('Only published events can be cancelled.')
      if c.execute('SELECT 1 FROM tickets WHERE event_id=? AND admitted=1',(eid,)).fetchone():raise ValueError('This event has recorded admissions and cannot be cancelled automatically.')
      affected={}
      for b in confirmed:
       c.execute("UPDATE bookings SET status='Cancelled',refund_amount=total,cancel_reason='Event cancelled by administrator' WHERE id=?",(b['id'],))
       c.execute('UPDATE tickets SET active=0 WHERE booking_id=?',(b['id'],))
       affected.setdefault(b['user_id'],[]).append(b)
      c.execute("UPDATE events SET status='Cancelled' WHERE id=?",(eid,))
      for uid,bs in affected.items():
       total=sum(b['total'] for b in bs);refs=', '.join('#'+str(b['id']) for b in bs)
       add_notice(c,uid,f'Event cancelled: {e["name"]}. Order(s) {refs} have been cancelled. A full simulated refund of EGP {total//100:,}.{total%100:02d} has been recorded. We apologise for the inconvenience.')
      result={'ok':True,'orders':len(confirmed),'customers':len(affected),'refund_amount':sum(b['total'] for b in confirmed)}
    elif a=='delete_venue':
     vid=integer(d.get('id'),1,2**31-1)
     if not c.execute('SELECT 1 FROM venues WHERE id=?',(vid,)).fetchone():raise ValueError('Venue not found.')
     if c.execute('SELECT 1 FROM events WHERE venue_id=?',(vid,)).fetchone():raise ValueError('This venue is associated with events and cannot be deleted.')
     c.execute('DELETE FROM venues WHERE id=?',(vid,));result={'ok':True}
    elif a=='event':
     start=datetime.fromisoformat(d.get('starts',''));venue=integer(d.get('venue_id'),1,2**31-1)
     if not c.execute('SELECT 1 FROM venues WHERE id=?',(venue,)).fetchone():raise ValueError('Choose a venue.')
     if start<=datetime.now():raise ValueError('Choose a future date.')
     vals=(text(d.get('name')),text(d.get('category'),40),venue,start.isoformat(timespec='minutes'),text(d.get('description'),1500),money(d.get('standard')),money(d.get('vip')),integer(d.get('discount',0),0,50),money(d.get('service',0),0),image(c,d))
     addon_fields={k:money(d['addon_'+k],0) for k in ADDONS if 'addon_'+k in d}
     if any(v>10000000 for v in addon_fields.values()) or vals[8]>10000000:raise ValueError('Each add-on fee must be at most EGP 100,000.')
     eid=d.get('id')
     if eid:
      eid=integer(eid,1,2**31-1);old=c.execute('SELECT * FROM events WHERE id=?',(eid,)).fetchone()
      if not old:raise ValueError('Event not found.')
      if old['status']!='Published':raise ValueError('Only published events can be edited.')
      if c.execute('SELECT 1 FROM bookings WHERE event_id=?',(eid,)).fetchone() and (old['venue_id']!=venue or old['starts']!=vals[3]):raise ValueError('Cannot change venue or date after bookings.')
      configured=json.loads(old['addons_json']);configured.update(addon_fields);configured={k:v for k,v in configured.items() if v}
      c.execute('UPDATE events SET name=?,category=?,venue_id=?,starts=?,description=?,standard=?,vip=?,discount=?,service=?,image=?,addons_json=? WHERE id=?',(*vals,json.dumps(configured),eid))
     else:c.execute('INSERT INTO events(name,category,venue_id,starts,description,standard,vip,discount,service,image,addons_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(*vals,json.dumps({k:v for k,v in addon_fields.items() if v})))
     result={'ok':True}
    elif a=='event_photo':
     eid=integer(d.get('id'),1,2**31-1)
     if not c.execute('SELECT 1 FROM events WHERE id=?',(eid,)).fetchone():raise ValueError('Event not found.')
     c.execute('UPDATE events SET image=? WHERE id=?',(image(c,d),eid));result={'ok':True}
    elif a=='venue_photo':
     vid=integer(d.get('id'),1,2**31-1)
     if not c.execute('SELECT 1 FROM venues WHERE id=?',(vid,)).fetchone():raise ValueError('Venue not found.')
     c.execute('UPDATE venues SET image=? WHERE id=?',(image(c,d),vid));result={'ok':True}
    elif a=='checkin':
     code=text(d.get('code'),32).upper();t=c.execute("SELECT t.* FROM tickets t JOIN events e ON e.id=t.event_id JOIN bookings b ON b.id=t.booking_id WHERE t.code=? AND t.active=1 AND e.status='Published' AND b.status='Confirmed'",(code,)).fetchone()
     if not t or t['admitted']:raise ValueError('Ticket invalid or already admitted.')
     c.execute('UPDATE tickets SET admitted=1 WHERE id=?',(t['id'],));uid=c.execute('SELECT user_id FROM bookings WHERE id=?',(t['booking_id'],)).fetchone()[0];add_notice(c,uid,f"Ticket for seat {t['seat']} checked in successfully.");result={'ok':True}
    else:raise ValueError('Unknown action.')
   self.reply(result,cookie=cookie)
  except sqlite3.IntegrityError:self.reply({'error':'Duplicate email, unavailable seat or invalid record.'},400)
  except (ValueError,KeyError,TypeError,AttributeError) as e:self.reply({'error':str(e)},400)
  except Exception as e:print('Request failed:',type(e).__name__,file=sys.stderr);self.reply({'error':'Request could not be completed.'},500)
def provision_admin():
 with connect() as c:
  if c.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():return
  print('First run: create your local administrator (not public registration).')
  while True:
   try:
    n=text(input('Full name: '));e=email_value(input('Email: '));p=getpass.getpass('Password (12+ characters): ');valid_password(p)
    if p!=getpass.getpass('Confirm password: '):raise ValueError('Passwords do not match.')
    c.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'admin')",(n,e,password_hash(p)));return
   except (ValueError,sqlite3.IntegrityError) as exc:print(exc)
if __name__=='__main__':
 executable();initialize();provision_admin()
 with HTTPServer(('127.0.0.1',PORT),Handler) as http:
  url=f'http://127.0.0.1:{PORT}';print('EventFlow running at '+url+' — keep this window open.',flush=True)
  if '--no-browser' not in sys.argv:webbrowser.open(url)
  try:http.serve_forever()
  except KeyboardInterrupt:pass
