CREATE TABLE IF NOT EXISTS users (
 email TEXT PRIMARY KEY, name TEXT NOT NULL, contact TEXT NOT NULL, password_hash TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('admin','customer'))
);
CREATE TABLE IF NOT EXISTS menu (
 id TEXT PRIMARY KEY, category TEXT NOT NULL, name TEXT NOT NULL, description TEXT NOT NULL,
 price INTEGER NOT NULL CHECK(price>0), photo INTEGER NOT NULL, sold INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS slots (
 slot TEXT PRIMARY KEY, capacity INTEGER NOT NULL CHECK(capacity>=0)
);
CREATE TABLE IF NOT EXISTS orders (
 id TEXT PRIMARY KEY, email TEXT NOT NULL REFERENCES users(email), slot TEXT NOT NULL REFERENCES slots(slot),
 items TEXT NOT NULL, total INTEGER NOT NULL CHECK(total>0), note TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('待確認','製作中','可取餐','已完成','已取消')), created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS by_slot ON orders(slot,status);
CREATE INDEX IF NOT EXISTS by_user ON orders(email,created);
CREATE TABLE IF NOT EXISTS seed_history (name TEXT PRIMARY KEY);
WITH defaults(id,category,name,description,price,photo) AS (VALUES
('1','早午餐','酪梨水波蛋吐司','酸種麵包、熟成酪梨、半熟蛋',120,1),
('2','早午餐','莓果法式吐司','季節莓果、鮮奶油、楓糖',105,2),
('3','飯食','蒜香黃金炒飯','鍋炒米飯、雞蛋、時蔬',110,3),
('4','飯食','彩蔬能量碗','糙米、生菜、特製油醋',135,4),
('5','飲品','燕麥冰拿鐵','雙份濃縮、燕麥奶',75,5),
('6','飲品','檸檬冰茶','鮮榨檸檬、阿薩姆紅茶',55,6)
)
INSERT INTO menu(id,category,name,description,price,photo)
SELECT * FROM defaults WHERE NOT EXISTS (SELECT 1 FROM seed_history WHERE name='menu')
ON CONFLICT(id) DO NOTHING;
INSERT INTO seed_history VALUES ('menu') ON CONFLICT DO NOTHING;
