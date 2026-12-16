"""Final assignment: a small Flask booking system with PostgreSQL support."""

import os
import hmac
import re
import secrets
from datetime import date, time
from functools import wraps
from pathlib import Path
from urllib.parse import urlparse

import psycopg2
from psycopg2 import extras
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("HTTPS_ENABLED", "0") == "1",
)

DEMO_SERVICES = [
    {"service_id": 1, "name": "城市雙人房", "service_type": "hotel", "description": "適合兩人的舒適住宿空間。", "price": 3500, "options": "早餐、延遲退房"},
    {"service_id": 2, "name": "會議室 A", "service_type": "meeting_room", "description": "可容納 12 人，適合簡報與小型會議。", "price": 1800, "options": "投影機、白板、茶水"},
    {"service_id": 3, "name": "共享攝影棚", "service_type": "studio", "description": "提供基本燈具與背景，適合拍攝或工作坊。", "price": 2500, "options": "燈具、背景紙、桌椅"},
]
DEMO_BOOKINGS = []
DEMO_USERS = {
    "admin@example.com": {
        "user_id": 1,
        "name": "系統管理員",
        "email": "admin@example.com",
        "contact": "",
        "password_hash": generate_password_hash("admin123"),
        "role": "admin",
    }
}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user" not in session:
            flash("請先登入才能預約。", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("user", {}).get("role") != "admin":
            flash("只有管理員可以進入此頁面。", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def demo_mode():
    return os.getenv("DEMO_MODE", "0").lower() in {"1", "true", "yes"}


@app.context_processor
def security_context():
    """Provide one session-bound token to every form."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return {"csrf_token": session["csrf_token"]}


@app.before_request
def verify_csrf_token():
    """Reject forged POST requests before any database write is attempted."""
    if request.method == "POST":
        expected = session.get("csrf_token", "")
        received = request.form.get("csrf_token", "")
        if not expected or not received or not hmac.compare_digest(expected, received):
            return "CSRF token invalid", 400


def connect():
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return psycopg2.connect(database_url)
    return psycopg2.connect(
        dbname=os.getenv("PGDATABASE", "final_booking"),
        user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD", "postgres"),
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5432"),
    )


def init_db():
    """Create tables and sample services in PostgreSQL."""
    schema = (BASE_DIR / "schema.sql").read_text(encoding="utf-8")
    with connect() as db:
        with db.cursor() as cursor:
            cursor.execute(schema)
            admin_password = os.getenv("ADMIN_PASSWORD")
            if admin_password:
                cursor.execute(
                    """INSERT INTO users (name, email, contact, password_hash, role)
                       VALUES (%s, %s, %s, %s, 'admin')
                       ON CONFLICT (email) DO NOTHING""",
                    (
                        "系統管理員",
                        os.getenv("ADMIN_EMAIL", "admin@example.com").lower(),
                        "",
                        generate_password_hash(admin_password),
                    ),
                )


def find_user(email):
    if demo_mode():
        return DEMO_USERS.get(email.lower())
    with connect() as db:
        with db.cursor(cursor_factory=extras.RealDictCursor) as cursor:
            cursor.execute("SELECT user_id, name, email, contact, password_hash, role FROM users WHERE email = %s", (email.lower(),))
            return cursor.fetchone()


def session_user(user):
    return {"user_id": user["user_id"], "name": user["name"], "email": user["email"], "contact": user.get("contact", ""), "role": user["role"]}


def safe_next_url(target):
    """Only allow local paths after login; reject external redirect targets."""
    target = target or ""
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not target.startswith("/"):
        return url_for("index")
    return target


def get_services():
    if demo_mode():
        return DEMO_SERVICES
    with connect() as db:
        with db.cursor(cursor_factory=extras.RealDictCursor) as cursor:
            cursor.execute("""
                SELECT DISTINCT ON (name)
                       service_id, name, service_type, description, price, options
                FROM services
                ORDER BY name, service_id
            """)
            return list(cursor.fetchall())


def get_bookings(search="", status=""):
    if demo_mode():
        rows = DEMO_BOOKINGS[:]
        if search:
            search = search.lower()
            rows = [row for row in rows if search in row["guest_name"].lower() or search in row["service_name"].lower()]
        if status:
            rows = [row for row in rows if row["status"] == status]
        return rows

    query = """
        SELECT b.booking_id, b.booking_date, b.start_time, b.end_time,
               b.options, b.status, u.name AS guest_name, u.email,
               u.contact, s.name AS service_name, s.service_type, s.price
        FROM bookings b
        JOIN users u ON u.user_id = b.user_id
        JOIN services s ON s.service_id = b.service_id
        WHERE (%s = '' OR u.name ILIKE %s OR s.name ILIKE %s)
          AND (%s = '' OR b.status = %s)
        ORDER BY b.booking_date DESC, b.start_time DESC
    """
    like = f"%{search}%"
    with connect() as db:
        with db.cursor(cursor_factory=extras.RealDictCursor) as cursor:
            cursor.execute(query, (search, like, like, status, status))
            return list(cursor.fetchall())


def validate_booking(form):
    """Validate required fields and make sure the end time is later."""
    errors = []
    for field, label in (("name", "姓名"), ("email", "Email"), ("contact", "聯絡方式"), ("service_id", "服務"), ("booking_date", "日期"), ("start_time", "開始時間"), ("end_time", "結束時間")):
        if not form.get(field, "").strip():
            errors.append(f"請填寫{label}。")
    try:
        date.fromisoformat(form.get("booking_date", ""))
        start = time.fromisoformat(form.get("start_time", ""))
        end = time.fromisoformat(form.get("end_time", ""))
        if end <= start:
            errors.append("結束時間必須晚於開始時間。")
    except ValueError:
        errors.append("日期或時間格式不正確。")
    return errors


def create_booking(form):
    service_id = int(form["service_id"])
    if demo_mode():
        conflict = any(
            item["service_id"] == service_id
            and item["booking_date"] == form["booking_date"]
            and item["status"] != "cancelled"
            and item["start_time"] < form["end_time"]
            and item["end_time"] > form["start_time"]
            for item in DEMO_BOOKINGS
        )
        if conflict:
            raise ValueError("這個服務在選定日期與時間已有預約，請改選其他時段。")
        service = next(item for item in DEMO_SERVICES if item["service_id"] == service_id)
        booking_id = len(DEMO_BOOKINGS) + 1
        DEMO_BOOKINGS.insert(0, {
            "booking_id": booking_id,
            "service_id": service_id,
            "booking_date": form["booking_date"],
            "start_time": form["start_time"],
            "end_time": form["end_time"],
            "options": form.get("options", ""),
            "status": "confirmed",
            "guest_name": form["name"],
            "email": form["email"],
            "contact": form["contact"],
            "service_name": service["name"],
            "service_type": service["service_type"],
            "price": service["price"],
        })
        return booking_id

    with connect() as db:
        with db.cursor() as cursor:
            cursor.execute(
                """SELECT 1 FROM bookings
                   WHERE service_id = %s AND booking_date = %s
                     AND status <> 'cancelled'
                     AND start_time < %s AND end_time > %s
                   LIMIT 1""",
                (service_id, form["booking_date"], form["end_time"], form["start_time"]),
            )
            if cursor.fetchone():
                raise ValueError("這個服務在選定日期與時間已有預約，請改選其他時段。")
            user_id = session["user"]["user_id"]
            cursor.execute("UPDATE users SET name = %s, contact = %s WHERE user_id = %s", (form["name"], form["contact"], user_id))
            cursor.execute(
                """INSERT INTO bookings (service_id, user_id, booking_date, start_time, end_time, options)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING booking_id""",
                (service_id, user_id, form["booking_date"], form["start_time"], form["end_time"], form.get("options", "")),
            )
            return cursor.fetchone()[0]


def update_status(booking_id, status):
    if status not in {"confirmed", "completed", "cancelled"}:
        raise ValueError("不支援的訂單狀態。")
    if demo_mode():
        for booking in DEMO_BOOKINGS:
            if booking["booking_id"] == booking_id:
                booking["status"] = status
                return
        raise ValueError("找不到訂單。")
    with connect() as db:
        with db.cursor() as cursor:
            cursor.execute("UPDATE bookings SET status = %s WHERE booking_id = %s", (status, booking_id))
            if cursor.rowcount == 0:
                raise ValueError("找不到訂單。")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        contact = request.form.get("contact", "").strip()
        password = request.form.get("password", "")
        if not name or not contact or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(password) < 8:
            return render_template("register.html", error="請填寫完整資料、有效 Email，且密碼至少 8 個字元。")
        try:
            if find_user(email):
                return render_template("register.html", error="這個 Email 已經註冊。")
            user = {"user_id": 0, "name": name, "email": email, "contact": contact, "password_hash": generate_password_hash(password), "role": "user"}
            if demo_mode():
                user["user_id"] = max((item["user_id"] for item in DEMO_USERS.values()), default=0) + 1
                DEMO_USERS[email] = user
            else:
                with connect() as db:
                    with db.cursor() as cursor:
                        cursor.execute("INSERT INTO users (name, email, contact, password_hash, role) VALUES (%s, %s, %s, %s, 'user') RETURNING user_id", (name, email, contact, user["password_hash"]))
                        user["user_id"] = cursor.fetchone()[0]
            session["user"] = session_user(user)
            flash("註冊成功，歡迎使用。", "success")
            return redirect(url_for("index"))
        except psycopg2.Error:
            return render_template("register.html", error="註冊失敗，請稍後再試。")
    return render_template("register.html", error=None)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        try:
            user = find_user(email)
        except psycopg2.Error:
            user = None
        if user and user.get("password_hash") and check_password_hash(user["password_hash"], password):
            session["user"] = session_user(user)
            next_url = safe_next_url(request.args.get("next"))
            return redirect(next_url)
        return render_template("login.html", error="Email 或密碼錯誤。")
    return render_template("login.html", error=None)


@app.get("/logout")
def logout():
    session.clear()
    flash("你已登出。", "success")
    return redirect(url_for("index"))


@app.route("/")
def index():
    try:
        services = get_services()
        error = None
    except psycopg2.Error:
        services, error = [], "無法連線 PostgreSQL，請檢查資料庫設定。"
    return render_template("index.html", services=services, error=error)


@app.route("/book/<int:service_id>", methods=["GET", "POST"])
@login_required
def book(service_id):
    try:
        service = next(item for item in get_services() if int(item["service_id"]) == service_id)
    except (StopIteration, psycopg2.Error):
        return "Service not found", 404
    error_list = []
    if request.method == "POST":
        error_list = validate_booking(request.form)
        if not error_list:
            try:
                booking_id = create_booking(request.form)
                flash(f"預約成功，訂單編號：{booking_id}", "success")
                return redirect(url_for("index"))
            except (ValueError, psycopg2.Error) as error:
                error_list.append(str(error))
    return render_template("booking.html", service=service, errors=error_list)


@app.route("/admin")
@admin_required
def admin():
    search = request.args.get("search", "").strip()
    status = request.args.get("status", "").strip()
    try:
        bookings = get_bookings(search, status)
        error = None
    except psycopg2.Error:
        bookings, error = [], "無法連線 PostgreSQL，請檢查資料庫設定。"
    stats = {
        "total": len(bookings),
        "confirmed": sum(item["status"] == "confirmed" for item in bookings),
        "completed": sum(item["status"] == "completed" for item in bookings),
        "cancelled": sum(item["status"] == "cancelled" for item in bookings),
    }
    return render_template("admin.html", bookings=bookings, search=search, status=status, error=error, stats=stats)


@app.post("/admin/bookings/<int:booking_id>/status")
@admin_required
def change_booking_status(booking_id):
    try:
        update_status(booking_id, request.form.get("status", ""))
        flash("訂單狀態已更新。", "success")
    except (ValueError, psycopg2.Error) as error:
        flash(str(error), "danger")
    return redirect(url_for("admin"))


if __name__ == "__main__":
    if os.getenv("INIT_DB", "1") == "1" and not demo_mode():
        try:
            init_db()
            print("PostgreSQL schema is ready.")
        except psycopg2.Error as error:
            print(f"Database initialization failed: {error}")
    app.run(debug=True)
