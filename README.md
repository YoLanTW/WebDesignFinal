# SkipLine 分流時段預點餐系統

讓學生與上班族預約廚房的接單名額。每張訂單占用一格名額，可以含多份餐點。顧客到校園餐廳 1F 出示單號並現場付款。地點、菜單與價格均為展示設定。

[桌機菜單](menu1200.jpg) · [手機菜單](menu390.jpg) · [我的訂單](order.jpg) · [店務管理](kitchen.jpg)

## 1　企劃及設計

詳見 [Practice 5 企劃](Practice5_Project_Plan.md)。參考 [Yummy](https://bootstrapmade.com/yummy-bootstrap-restaurant-website-template/) 的分類瀏覽與預約表單概念，以原生 HTML、CSS Grid、JavaScript 自行實作。照片隨專案提供，無需連線載入。

```text
顧客  [導覽與購物袋] → [最快取餐] → [分類菜單，桌機三欄／手機單欄]
                         ↓
      [我的訂單] ← [登入與確認時段] ← [份數與客製需求]
店長  [接單清單＋搜尋篩選] | [菜單編輯] | [取餐時段與上限]

users.email  1 ─── N orders N ─── 1 slots.slot
                     └─ items 保存 menu 的品名、ID、單價、客製與份數快照
```

## 2　開發與使用

Windows PowerShell 首次安裝可執行以下指令。已有 .venv 時只需執行最後一行。

```powershell
Set-Location 'D:\網頁程設\20261223'
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

開啟 http://127.0.0.1:5050 。未設定 DATABASE_URL 時使用 SQLite local.db。僅限本機展示的店長帳號為 admin@skipline.local，密碼為 SkipLine-demo。顧客請自行註冊。未設定 SECRET_KEY 時重新啟動需要重新登入。

正式 PostgreSQL 請在 pgAdmin 建立獨立的 skipline 空資料庫。在同一個 PowerShell 視窗設定下列變數，再啟動。不要沿用其他作業的資料庫。連線字串中的特殊字元須做 URL 編碼。

```powershell
$env:DATABASE_URL = Read-Host 'PostgreSQL URL' -MaskInput
$env:ADMIN_EMAIL = 'admin@skipline.local'
$env:ADMIN_PASSWORD = Read-Host '至少 10 字元的店長密碼' -MaskInput
$env:SECRET_KEY = py -3 -c "import secrets; print(secrets.token_hex(32))"
.\.venv\Scripts\python.exe app.py
```

-MaskInput 需要 PowerShell 7.1 以上。連線格式為 postgresql://USER:PASSWORD@localhost:5432/skipline。app.py 啟動會執行 setup，也能用 init_db.py 單獨初始化。schema.sql 建表並填入六道餐點。每次初始化補齊台灣當日起三天、11:30 至 13:30 的時段，預設每 10 分鐘六單，不覆寫既有名額。持續營運請用後台加開時段或每天執行 init_db.py。

## 3　測試與課堂展示

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe check_pg.py
```

第一行執行四組 Flask HTTP 測試，請使用預設展示環境。第二行用 PostgreSQL 19 的 initdb 與 pg_ctl 在本機 55721 建立暫存叢集，其他版本請先設定 PG_BIN。重複初始化兩次，兩個測試帳號搶一個名額，實測一筆 HTTP 200、一筆 409，後台只有一單。結束後關閉暫存叢集。

展示建議使用一般與無痕視窗各開一個帳號。

1. 店長將一個時段設為一單。顧客挑選菜單、輸入客製需求、登入並預約。觀察該時段是否不再開放。
2. 顧客在「我的訂單」修改份數或換時段，確認總價和名額更新。取消會釋出名額。
3. 店長用姓名、電話或單號搜尋並按時段、狀態篩選。依序將待確認改為製作中、可取餐、已完成。顧客頁面閒置時每 10 秒輪詢。取餐前 10 分鐘或開始製作後，顧客不能再改單。
4. 在菜單管理編輯價格或勾選已售完。已成立訂單保留原單價，重新送出修改時會按目前價格計算。

Playwright 已檢查 390px 與 1200px 無水平溢出，並走過註冊、送單與管理員接單。

## 4　部署（選做）

提供 render.yaml。建立獨立 Render Web Service 與 PostgreSQL，設定 DATABASE_URL 為同區資料庫內部連線字串、SECRET_KEY 為固定隨機值、ADMIN_PASSWORD 為專用密碼，ADMIN_EMAIL 可選。建置用 `pip install -r requirements.txt`，啟動用 `python init_db.py && gunicorn app:app`。請先核對費用再建立資源。部署後以 HTTPS 重跑上述流程。此版本尚未公開部署，展示可用上方截圖。

## 5　程式與安全說明

- app.py 的 guard 檢查工作階段與 CSRF 標記，admin 檢查角色，顧客修改訂單時以單號和本人信箱共同查詢。密碼經 Werkzeug 雜湊，SQL 使用參數，Render 上啟用 Secure Cookie。
- order 先鎖定目標時段再計算有效單數，改單排除自己，拒絕超額或已截止的要求。伺服器從菜單重算金額。SQLite 展示版使用 BEGIN IMMEDIATE 序列化寫入。
- templates/index.html 提供版面，static/app.js 處理購物袋與後台互動，static/style.css 控制響應式布局。購物袋只存在目前分頁，重新整理會清空。尚未串接金流、簡訊或信箱驗證。
- 若看不到時段，先檢查台灣時間、剩餘容量與日期。若雲端連線失敗，確認 DATABASE_URL 指向雲端資料庫，勿填 localhost。請勿提交密碼、連線字串或本機資料庫。

### Unsplash 餐點示意圖來源

[0.jpg](https://images.unsplash.com/photo-1512621776951-a57141f2eefd) · [1.jpg](https://images.unsplash.com/photo-1525351484163-7529414344d8) · [2.jpg](https://images.unsplash.com/photo-1484723091739-30a097e8f929) · [3.jpg](https://images.unsplash.com/photo-1512058564366-18510be2db19) · [4.jpg](https://images.unsplash.com/photo-1546069901-ba9599a7e63c) · [5.jpg](https://images.unsplash.com/photo-1461023058943-07fcbe16d735) · [6.jpg](https://images.unsplash.com/photo-1556679343-c7306c1976bc)
