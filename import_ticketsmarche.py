"""Add five curated TicketsMarche shows to the existing EventFlow database.
Run from the project folder, with the website stopped. No schema changes.
"""
import argparse
import base64
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
import re
import sqlite3
import sys
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener

ROOT = Path(__file__).resolve().parent
BASE = 'https://www.ticketsmarche.com/event/'
# Prices are in EGP. Standard = lowest listed tier; VIP = actual VIP where
# available, otherwise highest listed tier (a simplified demonstration tier).
CATALOG = [
    dict(key='omar', name='Omar El Gamal Vol.70 - Interactive Comedy Show', category='Comedy', venue='Al Manara Main Hall', starts='2026-12-17T20:00', standard=450, vip=1550, fallback='comedy.jpg', source=BASE+'OmarElGamal_9664', match='Omar El Gamal', description='Interactive stand-up comedy with audience participation.'),
    dict(key='hamilton', name='Hamilton X Teatro 90 - Dec 24', category='Theatre', venue='Teatro 90', starts='2026-12-24T20:00', standard=500, vip=1000, fallback='theater.jpg', source=BASE+'Hamilton_9850', match='Hamilton', description='A Carnivalia Entertainment Theatre production combining musical theatre, hip-hop, R&B and jazz.'),
    dict(key='marwa', name='Marwa Nagy - A Tribute To Umm Kulthum at Teatro 90', category='Music', venue='Teatro 90', starts='2026-12-26T20:00', standard=1000, vip=2500, fallback='music.jpg', source=BASE+'Marwa-Nagy_9813', match='Marwa Nagy', description='Marwa Nagy performs classic songs celebrating the legacy of Umm Kulthum.'),
    dict(key='gomhour', name='Al Gomhour Yoghani', category='Music', venue='Theatro Arkan', starts='2027-01-16T20:00', standard=550, vip=1650, fallback='music.jpg', source=BASE+'AGY_9840', match='Al Gomhour Yoghani', description='An interactive concert where the audience sings along with a live band.'),
    dict(key='oliver', name='Oliver The Musical S4 By Fabrica - 27 Jan', category='Theatre', venue='Theatro Arkan', starts='2027-01-27T20:00', standard=550, vip=1500, fallback='theater.jpg', source=BASE+'Oliver_9627', match='Oliver', description='Season 4 of Fabrica Musical Theatre’s Arabic adaptation of Oliver Twist.'),
]
VENUES = {
    'Al Manara Main Hall': ('El-Moshir Tantawy Axis, Nasr City, Cairo', 12, 3, 10, 'arena.jpg'),
    'Teatro 90': ('Narmer International College Theater, New Cairo', 8, 2, 10, 'arena.jpg'),
    'Theatro Arkan': ('Arkan Plaza, Sheikh Zayed, Giza', 10, 2, 10, 'horizon.jpg'),
}

class Meta(HTMLParser):
    def __init__(self):
        super().__init__(); self.tags = {}
    def handle_starttag(self, tag, attrs):
        if tag == 'meta':
            a = dict(attrs); k = (a.get('property') or a.get('name') or '').lower()
            if k and a.get('content'): self.tags.setdefault(k, a['content'])

def allowed(url):
    p = urlparse(url); h = p.hostname or ''
    return p.scheme == 'https' and not p.username and not p.password and (h == 'ticketsmarche.com' or h.endswith('.ticketsmarche.com') or h == 'd3vzzcunewy153.cloudfront.net')

class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl): raise ValueError('Unexpected redirect host')
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def fetch(url, max_size):
    if not allowed(url): raise ValueError('Unexpected image or page host')
    with build_opener(Redirect()).open(Request(url, headers={'User-Agent':'EventFlow academic catalog importer/1.0', 'Accept':'*/*'}), timeout=8) as r:
        if not allowed(r.geturl()): raise ValueError('Unexpected response host')
        raw = r.read(max_size + 1)
        if len(raw) > max_size: raise ValueError('Response too large')
        return raw

def norm(s):
    return ''.join(c for c in s.casefold() if c.isalnum())

def candidate(e):
    meta = Meta(); meta.feed(fetch(e['source'], 4*1024*1024).decode('utf-8', 'replace'))
    title = meta.tags.get('og:title') or meta.tags.get('twitter:title') or ''
    if norm(e['match']) not in norm(title): raise ValueError('Event-specific page title not verified')
    url = urljoin(e['source'], meta.tags.get('og:image:secure_url') or meta.tags.get('og:image') or meta.tags.get('twitter:image') or '')
    if not allowed(url) or re.search(r'logo|default|placeholder|favicon|organizer', urlparse(url).path, re.I): raise ValueError('No suitable poster metadata')
    if not (meta.tags.get('og:image') or meta.tags.get('og:image:secure_url') or meta.tags.get('twitter:image')): raise ValueError('No poster metadata')
    return url

def prepare_photos(folder, online, max_size):
    photos = {}; candidates = {}
    for e in CATALOG:
        for suffix in ('.jpg','.jpeg','.png','.webp'):
            p = folder/(e['key']+suffix)
            if p.is_file():
                if p.stat().st_size > max_size: print('Photo too large:', p); break
                photos[e['key']] = (p.read_bytes(), str(p)); break
        if e['key'] not in photos and online:
            try: candidates[e['key']] = candidate(e)
            except Exception as exc: print(f"{e['key']}: poster unavailable ({exc})")
    for key, url in candidates.items():
        if list(candidates.values()).count(url)>1:
            print(f'{key}: shared image skipped'); continue
        try: photos[key] = (fetch(url,max_size),url)
        except Exception as exc: print(f'{key}: download failed ({exc})')
    # Reject identical automatically retrieved images (often a generic logo).
    duplicate_keys = [key for key,(data,source) in photos.items() if source.startswith('https://') and sum(other[0]==data for other in photos.values())>1]
    for key in duplicate_keys:
        print(f'{key}: repeated image skipped'); del photos[key]
    return photos

def import_catalog(c, server, photos):
    # Fail closed on a mismatched schema instead of creating a different database.
    for table, required in {'events':{'id','name','venue_id','starts','image','addons_json','status'}, 'venues':{'id','name','standard_rows','vip_rows','seats_per_row','image'}, 'metadata':{'key','value'}, 'uploaded_images':{'name','mime','data'}}.items():
        if not required <= {r[1] for r in c.execute(f'PRAGMA table_info({table})')}:
            raise RuntimeError('Incompatible database; use the latest EventFlow Add-ons version.')
    for e in CATALOG:
        existing_venues = [r for r in c.execute('SELECT id,name FROM venues') if norm(r[1])==norm(e['venue'])]
        if len(existing_venues)>1: raise RuntimeError('Ambiguous venue: '+e['venue'])
        if existing_venues: vid=existing_venues[0][0]
        else: vid=c.execute('INSERT INTO venues(name,location,standard_rows,vip_rows,seats_per_row,image) VALUES(?,?,?,?,?,?)',(e['venue'],*VENUES[e['venue']])).lastrowid
        marker='tm-import-v1:'+e['key']
        existing = [r for r in c.execute('SELECT id,name,starts,image,status FROM events WHERE venue_id=?',(vid,)) if norm(r[1])==norm(e['name']) and r[2][:16]==e['starts']]
        if len(existing)>1: raise RuntimeError('Ambiguous event: '+e['name'])
        prior=c.execute('SELECT value FROM metadata WHERE key=?',(marker,)).fetchone()
        if existing and not (prior and prior[0]==str(existing[0][0]) and existing[0][3]==e['fallback'] and existing[0][4]=='Published' and e['key'] in photos):
            print('Skipped existing:', e['name']); continue
        if prior and not existing:
            print('Skipped previously imported event (may have been deleted or edited):', e['name']); continue
        if datetime.fromisoformat(e['starts']) <= datetime.now() and not existing:
            print('Skipped past event:', e['name']); continue
        image=e['fallback']
        if e['key'] in photos:
            try:
                raw,source=photos[e['key']]; image=server.image(c,{'image_upload':base64.b64encode(raw).decode('ascii')})
                print('Image stored (review artwork):',e['key'],source)
            except ValueError as exc: print('Invalid poster; using fallback:',e['key'],exc)
        if existing:
            if image!=e['fallback']:
                c.execute('UPDATE events SET image=? WHERE id=?',(image,existing[0][0])); print('Poster updated:',e['name'])
            continue
        eid=c.execute('INSERT INTO events(name,category,venue_id,starts,description,standard,vip,image,status,addons_json) VALUES(?,?,?,?,?,?,?,?,?,?)',(e['name'],e['category'],vid,e['starts'],e['description'],e['standard']*100,e['vip']*100,image,'Published','{}')).lastrowid
        c.execute('INSERT INTO metadata(key,value) VALUES(?,?)',(marker,str(eid)))
        print('Added:',e['name'], '—', 'poster candidate' if image!=e['fallback'] else 'illustrative fallback')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--apply',action='store_true',help='Actually import; otherwise preview only')
    p.add_argument('--fetch-posters',action='store_true',help='Try public event-page social-image metadata; review images afterward')
    args=p.parse_args()
    for e in CATALOG: print(e['starts'], e['name'], '|',e['venue'], '| EGP',e['standard'], '/',e['vip'])
    if not args.apply: print('Preview only. Use --apply to import.');return
    db=ROOT/'eventflow.sqlite'
    if not db.is_file() or not (ROOT/'server.py').is_file(): raise RuntimeError('Place this script in the actual EventFlow project beside server.py and eventflow.sqlite.')
    import server
    photos=prepare_photos(ROOT/'tm_posters',args.fetch_posters,server.MAX_IMAGE)
    c=sqlite3.connect(db.as_uri()+'?mode=rw',uri=True,timeout=5)
    try:
        c.execute('PRAGMA foreign_keys=ON')
        backup=ROOT/('eventflow-before-tm-import-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.sqlite')
        with sqlite3.connect(backup) as dest: c.backup(dest)
        print('Backup:',backup)
        with c:
            c.execute('BEGIN IMMEDIATE')
            import_catalog(c,server,photos)
            if c.execute('PRAGMA foreign_key_check').fetchone(): raise RuntimeError('Foreign key check failed; import rolled back.')
        print('Import completed. Restart EventFlow and review the new photos.')
    finally: c.close()

if __name__=='__main__':
    try: main()
    except Exception as exc: print('Import stopped:',exc,file=sys.stderr); sys.exit(1)
