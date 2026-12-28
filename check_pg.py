"""Run against a disposable PostgreSQL cluster on loopback only."""
import os
import secrets
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from app import app,setup

def run():
    pg=Path(os.getenv('PG_BIN','C:/Program Files/PostgreSQL/19/bin'))
    pw=secrets.token_hex(24)
    os.environ.update(ADMIN_PASSWORD=pw,ADMIN_EMAIL='chef@example.org')
    with tempfile.TemporaryDirectory(prefix='skipline-pg-') as folder:
        path=Path(folder)/'db'
        key=Path(folder)/'pw'
        key.write_text(pw,encoding='ascii')
        subprocess.run([pg/'initdb.exe','-D',path,'-U','tester','-A','scram-sha-256','--pwfile',key,'-E','UTF8','--locale=C','--no-sync'],check=True)
        ctl=[pg/'pg_ctl.exe','-D',path,'-w']
        subprocess.run(ctl+['-l',Path(folder)/'pg.log','-o','-h 127.0.0.1 -p 55721','start'],check=True)
        try:
            app.config.update(TESTING=True,DB=f'postgresql://tester:{pw}@127.0.0.1:55721/postgres')
            with app.app_context():
                setup()
                setup()
            def post(c,route,**data):
                csrf=c.get('/state').json['csrf']
                return c.post(route,json=data,headers={'X-CSRF':csrf}).status_code
            admin=app.test_client()
            assert post(admin,'/login',email='chef@example.org',password=pw)==200
            slot=admin.get('/state').json['slots'][0]['slot']
            assert post(admin,'/admin/slot',slot=slot,capacity='1')==200
            barrier=Barrier(2,timeout=12)
            def attempt(i):
                c=app.test_client()
                assert post(c,'/register',email=f'{i}@example.org',password=pw,name='Test',contact='0900000000')==200
                barrier.wait()
                return post(c,'/order',slot=slot,items=[dict(id='1',qty=1)])
            with ThreadPoolExecutor(2) as pool:
                codes=sorted(pool.map(attempt,range(2)))
            print(codes)
            assert codes==[200,409] and len(admin.get('/state').json['orders'])==1
        finally:
            subprocess.run(ctl+['stop','-m','fast'],check=True)

if __name__=='__main__':
    run()
