CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(160) NOT NULL UNIQUE,
    contact VARCHAR(100) NOT NULL,
    password_hash TEXT,
    role VARCHAR(20) NOT NULL DEFAULT 'user'
);

ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS role VARCHAR(20) NOT NULL DEFAULT 'user';
CREATE UNIQUE INDEX IF NOT EXISTS users_email_unique ON users(email);

CREATE TABLE IF NOT EXISTS services (
    service_id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    service_type VARCHAR(40) NOT NULL,
    description TEXT NOT NULL,
    price NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    options TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id SERIAL PRIMARY KEY,
    service_id INTEGER NOT NULL REFERENCES services(service_id),
    user_id INTEGER NOT NULL REFERENCES users(user_id),
    booking_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    options TEXT NOT NULL DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'confirmed',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (end_time > start_time),
    CHECK (status IN ('confirmed', 'completed', 'cancelled'))
);

INSERT INTO services (name, service_type, description, price, options)
SELECT seed.name, seed.service_type, seed.description, seed.price, seed.options
FROM (VALUES
    ('城市雙人房', 'hotel', '適合兩人的舒適住宿空間。', 3500::numeric, '早餐、延遲退房'),
    ('會議室 A', 'meeting_room', '可容納 12 人，適合簡報與小型會議。', 1800::numeric, '投影機、白板、茶水'),
    ('共享攝影棚', 'studio', '提供基本燈具與背景，適合拍攝或工作坊。', 2500::numeric, '燈具、背景紙、桌椅')
) AS seed(name, service_type, description, price, options)
WHERE NOT EXISTS (SELECT 1 FROM services existing WHERE existing.name = seed.name);
