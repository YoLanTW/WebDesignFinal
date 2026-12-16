# Final Assignment：Booking System

本專案依期末作業要求完成開發階段 1～3：規劃與設計、前後端開發、基本功能測試。部署、SSL 憑證與自訂網域屬於選擇性項目，目前未包含。

## 一、專案目標與完成內容

本系統是一個可預約飯店房間、會議室與攝影棚的服務預約網站，包含一般使用者前台與管理員後台。

### 使用者前台

- 瀏覽服務名稱、類型、說明、價格與可選項目。
- 註冊、登入與登出。
- 登入後填寫姓名、Email、聯絡方式、日期、時間與自訂需求。
- 預約成功後將資料寫入 PostgreSQL。
- 同一服務同一天若有重疊時段，系統會拒絕重複預約。

### 管理員後台

- 僅管理員角色可以進入 `/admin`。
- 依姓名或服務名稱搜尋。
- 依 `confirmed`、`completed`、`cancelled` 篩選。
- 將預約標記為已確認、已完成或已取消。
- 顯示各狀態的統計數量。

## 二、系統架構

| 層級 | 使用技術 | 實作內容 |
| --- | --- | --- |
| 前端 | HTML、Bootstrap、JavaScript | 頁面、表單、基本操作提示與時間檢查 |
| 後端 | Flask | 路由、登入狀態、權限、驗證、資料庫 CRUD |
| 資料庫 | PostgreSQL | 使用者、服務、預約資料 |
| 測試 | Python unittest | 路由、登入、日期驗證、衝突檢查與後台操作 |

## 三、資料庫設計

`schema.sql` 建立三張主要資料表：

- `users`：`user_id`、姓名、Email、聯絡方式、密碼雜湊、角色。
- `services`：服務名稱、服務類型、說明、價格與可用選項。
- `bookings`：服務、使用者、預約日期、開始／結束時間、自訂選項與狀態。

資料關係如下：

```text
users 1 ───────< bookings >─────── 1 services
```

每筆預約只屬於一位使用者與一項服務；同一服務可以有多筆不同時間的預約。

## 四、重要問題與解決方式

### 1. 未登入使用者直接預約

`/book/<service_id>` 使用 `login_required` 裝飾器。沒有登入時，系統會導向 `/login`，不允許直接建立預約。

### 2. 非管理員進入後台

`/admin` 與更新訂單狀態的 POST 路由使用 `admin_required`。只有 session 中 `role=admin` 的帳號可以操作。

### 3. 結束時間早於開始時間

前端 JavaScript 會先檢查時間，避免使用者直接送出錯誤表單；後端 `validate_booking()` 會再次檢查，確保使用 API 或停用 JavaScript 時仍然安全。

### 4. 同房間／同服務時間衝突

建立預約前會檢查：

```text
相同 service_id
相同 booking_date
既有預約不是 cancelled
既有開始時間 < 新預約結束時間
既有結束時間 > 新預約開始時間
```

只要條件成立，就顯示「這個服務在選定日期與時間已有預約」，不會新增資料。已取消的預約不會阻擋新的預約。

### 5. 後台看不到或無法管理資料

後台會從 PostgreSQL 查詢預約，並以搜尋字串與狀態條件篩選；更新狀態時使用 POST，修改完成後重新導向後台列表。

### 6. 部署後服務重複出現

部署初始化可能會重複執行示範服務插入。查詢服務時使用 PostgreSQL 的 `DISTINCT ON (name)`，前台每個服務名稱只顯示一次；`schema.sql` 也使用 `WHERE NOT EXISTS`，避免之後再次新增同名示範服務。既有資料不會被直接刪除，避免影響已建立的預約。

## 五、安全性實作

### 使用者密碼不保存明文

註冊時使用 Werkzeug 的 `generate_password_hash()` 產生密碼雜湊；登入時使用 `check_password_hash()` 驗證。因此資料庫不會直接保存使用者原始密碼。

### Session 與 Cookie 設定

- `FLASK_SECRET_KEY` 用於簽署 Flask session。
- `SESSION_COOKIE_HTTPONLY=True`，避免一般 JavaScript 讀取 session cookie。
- `SESSION_COOKIE_SAMESITE='Lax'`，降低跨網站請求偽造風險。
- 使用 HTTPS 時設定 `HTTPS_ENABLED=1`，啟用 `SESSION_COOKIE_SECURE=True`。

### CSRF 防護

每次 session 產生隨機 CSRF token，所有 POST 表單都必須帶上 token。Flask 在處理 POST 前使用 `hmac.compare_digest()` 比對 token，不正確時回傳 HTTP 400，不執行資料庫寫入。

### 權限控制

- 一般使用者只能註冊、登入與建立自己的預約。
- 管理員才能查看後台及修改訂單狀態。
- 登出時會清除 session。

### SQL Injection 防護

資料庫查詢使用 psycopg2 的參數化寫法，例如 `%s` 搭配參數 tuple，不把使用者輸入直接串接到 SQL 字串中。

### 輸入驗證

- 必填欄位由 HTML `required` 與 Flask 後端共同檢查。
- Email 使用基本格式檢查。
- 密碼至少 8 個字元。
- 日期與時間使用 Python `date.fromisoformat()`、`time.fromisoformat()` 驗證。
- 資料庫也使用 CHECK constraint 防止結束時間早於開始時間。

### 管理員密碼設定

正式 PostgreSQL 模式不會自動使用固定預設密碼。第一次初始化資料庫前，請設定：

```powershell
$env:ADMIN_EMAIL = 'admin@example.com'
$env:ADMIN_PASSWORD = '請使用新的強密碼'
```

Demo mode 才提供 `admin@example.com / admin123` 測試帳號；此帳號只存在記憶體中，不應用於正式環境。

## 六、安裝與執行

### 建立虛擬環境

```powershell
cd 'D:\網頁程設\Final'
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 使用 PostgreSQL 執行

在 pgAdmin 建立資料庫 `final_booking`，設定連線資訊：

```powershell
$env:DEMO_MODE = '0'
$env:PGDATABASE = 'final_booking'
$env:PGUSER = 'postgres'
$env:PGPASSWORD = '你的 PostgreSQL 密碼'
$env:PGHOST = 'localhost'
$env:PGPORT = '5432'
$env:FLASK_SECRET_KEY = '一組長且隨機的字串'
$env:ADMIN_EMAIL = 'admin@example.com'
$env:ADMIN_PASSWORD = '一組新的管理員密碼'
```

啟動：

```powershell
.\.venv\Scripts\python.exe app.py
```

程式啟動時會自動執行 `schema.sql`，建立資料表與示範服務。

- 前台：<http://127.0.0.1:5000>
- 登入：<http://127.0.0.1:5000/login>
- 註冊：<http://127.0.0.1:5000/register>
- 管理後台：<http://127.0.0.1:5000/admin>

### Demo mode

若尚未設定 PostgreSQL，可以使用記憶體展示資料：

```powershell
$env:DEMO_MODE = '1'
.\.venv\Scripts\python.exe app.py
```

Demo mode 帳號：

```text
Email：admin@example.com
密碼：admin123
```

Demo mode 的使用者與預約只存在程式記憶體，重新啟動後會清除。

## 七、測試

```powershell
$env:DEMO_MODE = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

目前測試包含：

- 首頁服務列表是否正常。
- 未登入是否不能預約。
- 註冊、登出與登入流程。
- 結束時間早於開始時間是否被拒絕。
- 同服務同時段重複預約是否被拒絕。
- 管理員查看與取消訂單是否正常。

## 八、專案結構

```text
Final/
├─ app.py                  Flask 路由、驗證、權限與資料庫操作
├─ schema.sql              PostgreSQL 資料表與示範服務
├─ requirements.txt        Python 套件
├─ templates/              前台、登入、註冊與後台 HTML
├─ static/style.css        CSS 樣式
├─ tests/test_app.py       unittest 測試
└─ docs/plan.md            規劃、頁面與資料庫設計
```

## 九、評分標準對應

- 正確性與準確性：使用 Flask、PostgreSQL、參數化 SQL、日期驗證與衝突檢查完成核心流程。
- 完整性：同時提供前台、登入驗證、管理後台、資料庫 schema、README 與測試。
- 清楚度與呈現：前台與後台分離，README 說明安裝、操作、問題解法與安全設計。
- 創意與原創性：同一套系統支援飯店房間、會議室、攝影棚等多種可預約服務，並提供自訂選項與狀態管理。

## 十、部署方式：Render

本專案可使用 Render 部署 Flask Web Service 與 PostgreSQL。Render 的 Flask 部署會使用 `pip install -r requirements.txt` 安裝套件，並以 Gunicorn 執行 `app:app`；本專案已提供 `init_db.py`，在 Gunicorn 啟動前建立資料表。[Render Flask 部署文件](https://render.com/docs/deploy-flask)

### 1. 將專案上傳到 GitHub

把 `Final` 資料夾建立成 GitHub repository。repository 根目錄應該直接包含：

```text
app.py
init_db.py
requirements.txt
schema.sql
render.yaml
templates/
static/
```

不要上傳 `.venv`、資料庫密碼或 `.env` 檔案。

### 2. 建立 Render 服務

1. 登入 Render，選擇 **New → Blueprint**，連接 GitHub repository。
2. 如果不使用 `render.yaml`，也可以選 **New → Web Service**。
3. Web Service 設定如下：

```text
Language：Python 3
Build Command：pip install -r requirements.txt
Start Command：python init_db.py && gunicorn app:app
```

`gunicorn app:app` 的意思是從 `app.py` 載入 Flask 物件 `app`。不要使用 `flask run` 作為正式部署啟動指令。

### 3. 建立並連接 PostgreSQL

在 Render 選擇 **New → PostgreSQL**，資料庫名稱可使用 `final-booking-db`。將 PostgreSQL 與 Web Service 放在同一個 region，並使用資料庫 Info 頁面的 Internal Database URL；Render 官方建議同區域服務使用 Internal URL 連線。[Render PostgreSQL 連線文件](https://render.com/docs/postgresql-creating-connecting)

在 Web Service 的 Environment 設定以下變數：

```text
DEMO_MODE=0
DATABASE_URL=<Render PostgreSQL Internal Database URL>
FLASK_SECRET_KEY=<長且隨機的密鑰>
ADMIN_EMAIL=<管理員 Email>
ADMIN_PASSWORD=<新的強密碼>
```

不要把 `DATABASE_URL`、`ADMIN_PASSWORD` 或 `FLASK_SECRET_KEY` 寫進程式碼或上傳到 GitHub。Render 的 Environment Variables 可在執行時提供秘密值，且不需要放在 repository 中。[Render Environment Variables 文件](https://render.com/docs/configure-environment-variables)

### 4. 初始化與檢查

部署時會先執行：

```text
python init_db.py
```

它會執行 `schema.sql`、建立資料表與服務資料，再執行：

```text
gunicorn app:app
```

部署完成後，Render 會提供 `https://你的服務名稱.onrender.com` 網址。請檢查：

- 首頁能否看到服務。
- 能否註冊與登入。
- 登入後能否建立預約。
- 同一服務同一時間是否會阻止重複預約。
- 管理員能否進入 `/admin` 更新狀態。
- 瀏覽器網址是否使用 HTTPS。

### 5. 部署後安全設定

- `DEMO_MODE` 必須設為 `0`。
- 不使用 `admin123` 這類展示密碼。
- 不要開啟 Flask debug mode。
- 定期更換 `ADMIN_PASSWORD` 與 `FLASK_SECRET_KEY`。
- PostgreSQL 只允許必要的服務連線，並定期備份資料庫。
- 若設定自訂網域，確認 HTTPS 憑證與重新導向設定正常。

## 十一、目前限制與後續工作

- 尚未加入 Email 驗證、登入失敗次數限制與多因素驗證。
- Render 免費方案的休眠、資源與資料庫限制需依當時方案確認。
