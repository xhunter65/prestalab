-- PrestaLab E3 — Esquema relacional en Tercera Forma Normal (PostgreSQL 16.16)
-- Sincronizado con backend/models.py y verificado en Amazon RDS prestalab-db (us-east-2)

CREATE TABLE IF NOT EXISTS careers (
    id SERIAL PRIMARY KEY,
    slug VARCHAR(60) UNIQUE NOT NULL,
    name VARCHAR(150) UNIQUE NOT NULL,
    short_name VARCHAR(60) NOT NULL,
    code VARCHAR(16) NOT NULL,
    description TEXT
);

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(150) UNIQUE NOT NULL,
    hashed_password TEXT NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'student' CHECK (role IN ('admin', 'student')),
    status VARCHAR(20) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'blocked')),
    suspension_reason TEXT,
    student_id_number VARCHAR(40),
    phone VARCHAR(40),
    career_id INTEGER REFERENCES careers(id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS equipment (
    id SERIAL PRIMARY KEY,
    name VARCHAR(180) NOT NULL,
    category VARCHAR(100) NOT NULL,
    serial_number VARCHAR(80),
    location VARCHAR(150) NOT NULL,
    total_quantity INTEGER NOT NULL DEFAULT 1 CHECK (total_quantity >= 0),
    available_quantity INTEGER NOT NULL DEFAULT 1 CHECK (available_quantity >= 0 AND available_quantity <= total_quantity),
    status VARCHAR(40) NOT NULL DEFAULT 'Disponible' CHECK (status IN ('Disponible', 'En mantenimiento', 'Agotado')),
    description TEXT NOT NULL,
    specifications TEXT,
    initial_photo_url TEXT,
    career_id INTEGER REFERENCES careers(id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS loans (
    id SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES users(id),
    equipment_id INTEGER NOT NULL REFERENCES equipment(id),
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    status VARCHAR(20) NOT NULL DEFAULT 'PENDIENTE'
        CHECK (status IN ('PENDIENTE', 'APROBADO', 'RECHAZADO', 'DEVUELTO', 'CANCELADO', 'EXPIRADO')),
    request_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    start_date VARCHAR(40) NOT NULL,
    expected_return_date VARCHAR(40) NOT NULL,
    actual_return_date TIMESTAMP,
    request_reason TEXT,
    admin_notes TEXT,
    pickup_code VARCHAR(40) UNIQUE,
    qr_expires_at TIMESTAMP,
    stock_reserved INTEGER NOT NULL DEFAULT 0,
    pickup_verified_at TIMESTAMP,
    checkout_photo_url TEXT,
    checkout_notes TEXT,
    return_photo_url TEXT,
    return_rating INTEGER CHECK (return_rating IS NULL OR (return_rating BETWEEN 1 AND 5)),
    return_comments TEXT
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    event_type VARCHAR(60) NOT NULL,
    title VARCHAR(200) NOT NULL,
    detail TEXT NOT NULL,
    actor_name VARCHAR(150) NOT NULL,
    actor_role VARCHAR(20) NOT NULL,
    loan_id INTEGER,
    equipment_id INTEGER,
    target_user_id INTEGER,
    career_id INTEGER REFERENCES careers(id)
);

CREATE TABLE IF NOT EXISTS system_settings (
    key VARCHAR(80) PRIMARY KEY,
    value VARCHAR(255) NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_users_career_id ON users (career_id);
CREATE INDEX IF NOT EXISTS ix_equipment_career_id ON equipment (career_id);
CREATE INDEX IF NOT EXISTS ix_activity_logs_career_id ON activity_logs (career_id);
CREATE INDEX IF NOT EXISTS ix_activity_logs_timestamp ON activity_logs (timestamp);

-- Consulta de verificacion de cifrado TLSv1.3 en transito:
-- SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid();
