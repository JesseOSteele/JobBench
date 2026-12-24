import json,os,sqlite3,subprocess,sys,time,shutil,urllib.request,urllib.error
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
D=tempfile.mkdtemp(prefix='jb-clients-'); PORT=free_port()
# An old database from before client records existed
c=sqlite3.connect(D+'/jobs.db')
c.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL DEFAULT 'client',client TEXT NOT NULL DEFAULT '',contact TEXT NOT NULL DEFAULT '',address TEXT NOT NULL DEFAULT '',device TEXT NOT NULL DEFAULT '',ifixit_title TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'To do',due TEXT NOT NULL DEFAULT '',notes TEXT NOT NULL DEFAULT '',pay_mode TEXT NOT NULL DEFAULT '',pay_pence INTEGER NOT NULL DEFAULT 0,parts_pence INTEGER NOT NULL DEFAULT 0,seconds INTEGER NOT NULL DEFAULT 0,paid INTEGER NOT NULL DEFAULT 0,rate_pence INTEGER NOT NULL DEFAULT 0,timer_start INTEGER,reminded INTEGER NOT NULL DEFAULT 0,updated INTEGER,parts TEXT NOT NULL DEFAULT '[]')")
c.execute("INSERT INTO jobs(title,client,contact,address,pay_pence,status) VALUES('Old job','Sam Patel','sam@x.uk','1 High St',5000,'Done')")
c.execute("INSERT INTO jobs(title,client,contact,pay_pence) VALUES('Old job 2','sam patel','',2000)")
c.commit(); c.close()
env=dict(os.environ,JOBBENCH_DATA=D,JOBBENCH_PORT=str(PORT),JOBBENCH_ICLOUD_CONFIG=D+'/none.json')
srv=subprocess.Popen([sys.executable,'-B',SERVER],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE);wait_for(PORT)
B='http://127.0.0.1:%d'%PORT
def call(p,body=None):
    r=urllib.request.Request(B+p,None if body is None else json.dumps(body).encode(),{'X-Jobbench':'1'})
    try:
        with urllib.request.urlopen(r) as x:return x.status,x.read().decode()
    except urllib.error.HTTPError as e:return e.code,e.read().decode()
n=0
def check(name,cond):
    global n
    print(('ok  ' if cond else 'FAIL'),name); assert cond; n+=1
try:
    cl=json.loads(call('/api/clients')[1])
    check('old jobs migrated into one client (case-insensitive)',len(cl)==1 and cl[0]['name']=='Sam Patel' and cl[0]['jobs']==2)
    check('migration kept contact and address',cl[0]['contact']=='sam@x.uk' and cl[0]['address']=='1 High St')
    check('owed counts done unpaid only',cl[0]['owed_pence']==5000)
    j=json.loads(call('/api/jobs')[1])
    check('jobs resolve client details',all(x['contact']=='sam@x.uk' for x in j))
    # new job with new client creates a record; existing name reuses it
    check('create job new client',call('/api/jobs',{"title":"SSD","client":"Alex Morgan","contact":"0777","address":"2 Low Rd","pay_pence":8000})[0]==201)
    check('create job existing client',call('/api/jobs',{"title":"Again","client":"ALEX MORGAN"})[0]==201)
    cl=json.loads(call('/api/clients')[1]); alex=[k for k in cl if k['name']=='Alex Morgan'][0]
    check('no duplicate client',len(cl)==2 and alex['jobs']==2)
    check('second job inherits contact',[x for x in json.loads(call('/api/jobs')[1]) if x['title']=='Again'][0]['contact']=='0777')
    # edit client propagates
    check('rename rejects blank',call('/api/clients/%d'%alex['id'],{"name":""})[0]==400)
    check('rename rejects duplicate',call('/api/clients/%d'%alex['id'],{"name":"sam patel"})[0]==400)
    check('edit client',call('/api/clients/%d'%alex['id'],{"name":"Alex M","contact":"alex@y.uk","address":"9 New Rd","notes":"n"})[0]==200)
    t=[x for x in json.loads(call('/api/jobs')[1]) if x['title']=='SSD'][0]
    check('edit propagates to jobs',t['client']=='Alex M' and t['contact']=='alex@y.uk' and t['address']=='9 New Rd')
    # export
    s,b=call('/api/clients/%d/export'%alex['id']); e=json.loads(b)
    check('export has client and jobs',s==200 and e['client']['name']=='Alex M' and len(e['jobs'])==2)
    check('export unknown 404',call('/api/clients/999/export')[0]==404)
    # erase details
    sam=[k for k in json.loads(call('/api/clients')[1]) if k['name']=='Sam Patel'][0]
    check('bad erase mode',call('/api/clients/%d/erase'%sam['id'],{"mode":"x"})[0]==400)
    check('erase details',call('/api/clients/%d/erase'%sam['id'],{"mode":"details"})[0]==200)
    j=[x for x in json.loads(call('/api/jobs')[1]) if x['title'].startswith('Old job')]
    check('details gone, jobs and money kept',len(j)==2 and all(x['client']=='Former client %d'%sam['id'] and x['contact']=='' and x['address']=='' for x in j) and sum(x['pay_pence'] for x in j)==7000)
    check('export after erase has no personal details','sam@x.uk' not in call('/api/clients/%d/export'%sam['id'])[1])
    # erase all
    check('erase all',call('/api/clients/%d/erase'%alex['id'],{"mode":"all"})[0]==200)
    check('client and jobs removed',len(json.loads(call('/api/clients')[1]))==1 and not [x for x in json.loads(call('/api/jobs')[1]) if x['title'] in('SSD','Again')])
    check('erase needs header',urllib.request.urlopen(urllib.request.Request(B+'/api/clients')).status==200)
    r=urllib.request.Request(B+'/api/clients/1/erase',json.dumps({"mode":"all"}).encode())
    try: urllib.request.urlopen(r); blocked=False
    except urllib.error.HTTPError as ex: blocked=ex.code==403
    check('post without header blocked',blocked)
    # personal job clears client link
    check('personal job no client',call('/api/jobs',{"title":"P","kind":"personal","client":""})[0]==201)
    # restart keeps everything (backfill idempotent)
    srv.terminate(); srv.wait(); srv=subprocess.Popen([sys.executable,'-B',SERVER],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE);wait_for(PORT)
    check('restart idempotent',len(json.loads(call('/api/clients')[1]))==1)
    print(n,'checks passed')
finally:
    srv.terminate(); shutil.rmtree(D,ignore_errors=True); err=srv.stderr.read().decode()
    if err.strip(): print('SERVER STDERR:\n'+err)
