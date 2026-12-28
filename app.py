import os, secrets, sqlite3, json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, request, session, redirect, render_template, g, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
root = Path(__file__).parent
url = os.getenv("DATABASE_URL")
if os.getenv('RENDER') and not (url and os.getenv('SECRET_KEY')):
    raise RuntimeError('Set DATABASE_URL and SECRET_KEY')
app.config.update(DB=url or str(root/'local.db'), SECRET_KEY=os.getenv('SECRET_KEY') or secrets.token_hex(32),
                  SESSION_COOKIE_SECURE=bool(os.getenv('RENDER')), SESSION_COOKIE_SAMESITE='Lax',
                  MAX_CONTENT_LENGTH=65536)

def now():
    return datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None)

def cutoff():
    return (now()+timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M')

def db():
    if 'conn' not in g:
        target = app.config['DB']
        g.pg = target.startswith(('postgresql://','postgres://'))
        if g.pg:
            g.conn = psycopg2.connect(target, cursor_factory=RealDictCursor)
        else:
            g.conn = sqlite3.connect(target)
            g.conn.row_factory = sqlite3.Row
            g.conn.execute('PRAGMA foreign_keys=ON')
    return g.conn

@app.teardown_appcontext
def close(error):
    if 'conn' in g:
        g.conn.close()

def query(sql,*params,lock=False):
    cur = db().cursor()
    if g.pg:
        sql = sql.replace('?', '%s') + (' FOR UPDATE' if lock else '')
    cur.execute(sql,params)
    return [dict(r) for r in cur.fetchall()] if cur.description else []

def one(*args,**kwargs):
    rows = query(*args,**kwargs)
    return rows[0] if rows else None

def setup():
    with db():
        for sql in (root/'schema.sql').read_text(encoding='utf8').split(';'):
            if sql.strip():
                query(sql)
        for day in range(3):
            start = (now()+timedelta(days=day)).replace(hour=11,minute=30)
            for i in range(12):
                slot = (start+timedelta(minutes=i*10)).strftime('%Y-%m-%d %H:%M')
                query('INSERT INTO slots VALUES (?,6) ON CONFLICT DO NOTHING',slot)
        password = os.getenv('ADMIN_PASSWORD') or (None if g.pg else 'SkipLine-demo')
        email = os.getenv('ADMIN_EMAIL','admin@skipline.local').strip().lower()
        if password:
            if len(password)<10:
                raise ValueError('ADMIN_PASSWORD too short')
            query("""INSERT INTO users VALUES (?,'店長','-',?,'admin')
                     ON CONFLICT(email) DO UPDATE SET password_hash=excluded.password_hash
                     WHERE users.role='admin'""",email,generate_password_hash(password))
            if one('SELECT role FROM users WHERE email=?',email)['role']!='admin':
                raise ValueError('Choose a separate admin email')
        elif g.pg and not one("SELECT email FROM users WHERE role='admin'"):
            raise ValueError('Set ADMIN_PASSWORD')

@app.before_request
def guard():
    if request.endpoint=='static':
        return
    session.setdefault('csrf',secrets.token_hex(24))
    if request.method=='POST':
        if request.headers.get('X-CSRF')!=session['csrf']:
            abort(403)
        if not isinstance(request.get_json(),dict):
            abort(400)
        db()
        if not g.pg:
            query('BEGIN IMMEDIATE')
    g.user = one('SELECT email,name,role FROM users WHERE email=?',session.get('user'))
    g.admin = bool(g.user and g.user['role']=='admin')

@app.after_request
def finish(response):
    response.headers['Cache-Control']='no-store'
    response.headers['X-Frame-Options']='DENY'
    if request.method=='POST' and response.status_code==200 and 'conn' in g:
        g.conn.commit()
    return response

@app.get('/')
@app.get('/login')
@app.get('/checkout')
def checkout():
    if request.path=='/checkout' and not g.user:
        return redirect('/login')
    return render_template('index.html')

@app.get('/state')
def state():
    orders = []
    if g.user:
        sql = 'SELECT o.*,u.name,u.contact FROM orders o JOIN users u ON o.email=u.email '
        orders = query(sql+'ORDER BY slot,created') if g.admin else query(sql+'WHERE o.email=? ORDER BY created DESC',g.user['email'])
        for order in orders:
            order['items']=json.loads(order['items'])
    return dict(csrf=session['csrf'],user=g.user,orders=orders,cutoff=cutoff(),
        menu=query('SELECT * FROM menu ORDER BY id'),
        slots=query("""SELECT s.*, (SELECT count(*) FROM orders o WHERE o.slot=s.slot AND status!='已取消') AS used
                       FROM slots s WHERE slot>? ORDER BY slot""",cutoff()))

def field(key,size=100):
    value=request.json.get(key,'')
    if not isinstance(value,str) or len(value)>size:
        abort(400)
    return value.strip()

@app.post('/login')
@app.post('/register')
@app.post('/logout')
def auth():
    if request.path=='/logout':
        session.clear()
        return {}
    email=field('email').lower()
    password=field('password',128)
    if request.path=='/register':
        if not field('name',30) or not field('contact',30) or '@' not in email or len(password)<8:
            return '請填寫完整資料，密碼至少 8 碼',400
        if not one("INSERT INTO users VALUES (?,?,?,?,'customer') ON CONFLICT DO NOTHING RETURNING email",
                   email,field('name'),field('contact'),generate_password_hash(password)):
            return '此信箱已註冊',409
    else:
        user=one('SELECT * FROM users WHERE email=?',email)
        if not user or not check_password_hash(user['password_hash'],password):
            return '帳號或密碼錯誤',401
    session.clear()
    session['user']=email
    return {}

@app.post('/order')
def order():
    if not g.user:
        abort(401)
    email=g.user['email']
    oid=field('id')
    if oid:
        old=one('SELECT * FROM orders WHERE id=? AND email=?',oid,email,lock=True)
        if not old or old['status']!='待確認' or old['slot']<=cutoff():
            return '訂單已鎖定',409
        if request.json.get('cancel'):
            query("UPDATE orders SET status='已取消' WHERE id=?",oid)
            return {}
    slot=field('slot')
    row=one('SELECT * FROM slots WHERE slot=?',slot,lock=True)
    used=one("SELECT count(*) AS n FROM orders WHERE slot=? AND status!='已取消' AND id<>?",slot,oid)
    if not row or slot<=cutoff() or used['n']>=row['capacity']:
        return '時段已滿或已截止，請改選其他時段',409
    items=request.json.get('items')
    if not isinstance(items,list) or not 1<=len(items)<=30:
        abort(400)
    lines=[]
    for item in items:
        if not isinstance(item,dict) or not isinstance(item.get('id'),str):
            abort(400)
        food=one('SELECT id,name,price FROM menu WHERE id=? AND sold=0',item['id'])
        qty=item.get('qty')
        option=item.get('option','')
        if not food or type(qty)!=int or not 1<=qty<=20 or not isinstance(option,str) or len(option)>60:
            return '餐點已售完或數量有誤',409
        lines.append(dict(food,qty=qty,option=option))
    total=sum(x['price']*x['qty'] for x in lines)
    if request.json.get('expected',total)!=total:
        return '價格已變動，請再次確認金額',409
    values=(slot,json.dumps(lines,ensure_ascii=False),total,field('note',160))
    if oid:
        query('UPDATE orders SET slot=?,items=?,total=?,note=? WHERE id=?',*values,oid)
    else:
        oid=secrets.token_hex(5).upper()
        query("INSERT INTO orders VALUES (?,?,?,?,?,?,'待確認',?)",oid,email,*values,now().isoformat())
    return dict(id=oid)

@app.post('/admin/<action>')
def admin(action):
    if not g.admin:
        abort(403)
    oid=field('id')
    if action=='status':
        row=one('SELECT status FROM orders WHERE id=?',oid,lock=True)
        steps={'待確認':['製作中','已取消'],'製作中':['可取餐'],'可取餐':['已完成']}
        if not row or field('status') not in steps.get(row['status'],[]):
            return '訂單狀態已變更',409
        query('UPDATE orders SET status=? WHERE id=?',field('status'),oid)
    elif action=='slot':
        slot=field('slot').replace('T',' ')
        try:
            dt=datetime.strptime(slot,'%Y-%m-%d %H:%M')
            cap=int(field('capacity'))
        except ValueError:
            abort(400)
        if dt.minute%10 or slot<=cutoff() or not 0<=cap<=100 or dt.strftime('%Y-%m-%d %H:%M')!=slot:
            return '請選擇未截止的整十分鐘時段',400
        query('INSERT INTO slots VALUES (?,?) ON CONFLICT DO NOTHING',slot,cap)
        one('SELECT * FROM slots WHERE slot=?',slot,lock=True)
        if one("SELECT count(*) AS n FROM orders WHERE slot=? AND status!='已取消'",slot)['n']>cap:
            return '上限不可低於目前訂單數',409
        query('UPDATE slots SET capacity=? WHERE slot=?',cap,slot)
    elif action=='delete-menu':
        if not oid or not one('DELETE FROM menu WHERE id=? RETURNING id',oid):
            return '找不到此品項，請重新整理菜單',404
    elif action=='menu':
        if not field('name',35) or not field('category',15) or not field('price',5).isdecimal() or int(field('price'))<1 or field('photo') not in list('123456'):
            abort(400)
        values=(field('category'),field('name'),field('description'),int(field('price')),
                int(field('photo')),int(bool(request.json.get('sold'))))
        if not oid:
            query('INSERT INTO menu VALUES (?,?,?,?,?,?,?)',secrets.token_hex(6),*values)
        elif not one("""UPDATE menu SET category=?,name=?,description=?,price=?,photo=?,sold=?
                        WHERE id=? RETURNING id""",*values,oid):
            return '品項已刪除，無法更新',409
    else:
        abort(404)
    return {}

if __name__=='__main__':
    with app.app_context():
        setup()
    app.run(port=5050)

