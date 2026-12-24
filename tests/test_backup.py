import io,json,os,shutil,sqlite3,subprocess,sys,time,urllib.request,urllib.error,zipfile
# SPDX-License-Identifier: GPL-3.0-or-later
import socket, tempfile, time
from pathlib import Path
SERVER = str(Path(__file__).resolve().parent.parent / "app" / "server.py")
def wait_for(port, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), 0.3).close()
            return
        except OSError:
            time.sleep(0.1)
    raise SystemExit("server did not start")
def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
R=tempfile.mkdtemp(prefix='jb-backup-')
def start(name,port):
    d=f'{R}/{name}'; os.makedirs(d,exist_ok=True)
    env=dict(os.environ,JOBBENCH_DATA=d,JOBBENCH_PORT=str(port),JOBBENCH_ICLOUD_CONFIG=d+'/none.json')
    p=subprocess.Popen([sys.executable,'-B',SERVER],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); wait_for(port)
    return p,d,f'http://127.0.0.1:{port}'
def call(B,p,body=None,raw=None,ctype='application/json'):
    data=raw if raw is not None else (None if body is None else json.dumps(body).encode())
    r=urllib.request.Request(B+p,data,{'X-Jobbench':'1','Content-Type':ctype})
    try:
        with urllib.request.urlopen(r) as x:return x.status,x.read()
    except urllib.error.HTTPError as e:return e.code,e.read()
n=0
def check(name,c):
    global n; print(('ok  ' if c else 'FAIL'),name); assert c; n+=1
A,da,ba=start('a',free_port()); Bp,db_,bb=start('b',free_port())
try:
    call(ba,'/api/jobs',{"title":"Battery swap","client":"Sam Patel","contact":"sam@x.uk","pay_pence":6500,"status":"Done"})
    call(ba,'/api/jobs',{"title":"SSD","client":"Alex Morgan","pay_pence":8000})
    pdf=b'%PDF-1.4\nhello\n%%EOF\n'
    check('upload pdf',call(ba,'/api/files?owner=job&id=1&name=quote.pdf',raw=pdf,ctype='application/pdf')[0]==201)
    os.makedirs(da+'/guides',exist_ok=True); open(da+'/guides/7.html','w').write('<h1>Guide</h1>')
    s,zb=call(ba,'/api/backup'); z=zipfile.ZipFile(io.BytesIO(zb))
    check('backup is a zip with db, pdf and guide',s==200 and set(z.namelist())=={'jobs.db','files/1.pdf','guides/7.html'})
    # something already on B that the restore must replace
    call(bb,'/api/jobs',{"title":"Old thing on B","client":"Someone Else"})
    s,b=call(bb,'/api/restore',raw=zb,ctype='application/zip'); out=json.loads(b)
    check('restore ok',s==200 and out=={'jobs':2,'files':1})
    jobs=json.loads(call(bb,'/api/jobs')[1])
    check('B now has A\'s jobs only',sorted(j['title'] for j in jobs)==['Battery swap','SSD'])
    check('clients came across',sorted(k['name'] for k in json.loads(call(bb,'/api/clients')[1]))==['Alex Morgan','Sam Patel'])
    check('pdf came across byte for byte',call(bb,'/files/1')[1]==pdf)
    check('guide came across',b'Guide' in call(bb,'/guides/7.html')[1])
    check('previous data kept as before-restore.db',os.path.exists(db_+'/before-restore.db') and sqlite3.connect(db_+'/before-restore.db').execute("select count(*) from jobs where title='Old thing on B'").fetchone()[0]==1)
    # restoring again removes files not in backup
    open(db_+'/files/99.pdf','wb').write(pdf); call(bb,'/api/restore',raw=zb,ctype='application/zip')
    check('stray files removed',not os.path.exists(db_+'/files/99.pdf'))
    before=call(bb,'/api/jobs')[1]
    # bad inputs leave everything alone
    def bad(name,raw):
        s,b=call(bb,'/api/restore',raw=raw,ctype='application/zip')
        check(name,s==400 and call(bb,'/api/jobs')[1]==before)
    bad('not a zip',b'hello')
    bad('empty body ',b'x')
    def mk(files):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as zz:
            for k,v in files.items(): zz.writestr(k,v)
        return buf.getvalue()
    good_db=z.read('jobs.db')
    bad('path traversal refused',mk({'jobs.db':good_db,'../evil.txt':'x'}))
    bad('absolute path refused',mk({'jobs.db':good_db,'/tmp/evil':'x'}))
    bad('unknown file refused',mk({'jobs.db':good_db,'files/abc.exe':'x'}))
    bad('no database refused',mk({'files/1.pdf':pdf}))
    bad('damaged database refused',mk({'jobs.db':b'not a database at all'}))
    bad('database without jobs table refused',mk({'jobs.db':(lambda: (lambda p:(sqlite3.connect(p).execute('create table x(a)').connection.commit(),open(p,'rb').read())[1])(R+'/x.db'))()}))
    check('evil file never written',not os.path.exists(R+'/evil.txt') and not os.path.exists(os.path.join(os.path.dirname(R),'evil.txt')))
    # older-version backup (no clients table) is upgraded
    p=R+'/old.db'; c=sqlite3.connect(p)
    c.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL DEFAULT '',client TEXT NOT NULL DEFAULT '',pay_pence INTEGER NOT NULL DEFAULT 0,parts TEXT NOT NULL DEFAULT '[]')")
    c.execute("INSERT INTO jobs(title,client,pay_pence) VALUES('Legacy','Old Client',1000)"); c.commit(); c.close()
    s,b=call(bb,'/api/restore',raw=mk({'jobs.db':open(p,'rb').read()}),ctype='application/zip')
    jobs=json.loads(call(bb,'/api/jobs')[1])
    check('old backup restores and is upgraded',s==200 and jobs[0]['title']=='Legacy' and jobs[0]['kind']=='client' and [k['name'] for k in json.loads(call(bb,'/api/clients')[1])]==['Old Client'])
    check('upgraded app still saves jobs',call(bb,'/api/jobs',{"title":"New","client":"Old Client"})[0]==201)
    # restore needs the header
    r=urllib.request.Request(bb+'/api/restore',zb)
    try: urllib.request.urlopen(r); blocked=False
    except urllib.error.HTTPError as e: blocked=e.code==403
    check('restore without header blocked',blocked)
    print(n,'checks passed')
finally:
    A.terminate(); Bp.terminate(); shutil.rmtree(R,ignore_errors=True)
