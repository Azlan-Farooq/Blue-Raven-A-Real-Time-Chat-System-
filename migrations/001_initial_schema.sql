-- 1. USERS TABLE
CREATE TABLE users (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Prevent duplicate emails/usernames
CREATE UNIQUE INDEX idx_users_email_lower
ON users (LOWER(email));

CREATE UNIQUE INDEX idx_users_username_lower
ON users (LOWER(username));


-- 2. ROOMS TABLE
CREATE TABLE rooms (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    description TEXT DEFAULT '',
    created_by BIGINT NOT NULL REFERENCES users(id)
        ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- 3. MEMBERSHIPS TABLE
CREATE TABLE memberships (
    id BIGSERIAL PRIMARY KEY,
    room_id BIGINT NOT NULL REFERENCES rooms(id)
        ON DELETE CASCADE,
    user_id BIGINT NOT NULL REFERENCES users(id)
        ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL DEFAULT 'member'
        CHECK (role IN ('admin', 'member')),
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (room_id, user_id)
);


-- 4. MESSAGES TABLE
CREATE TABLE messages (
    id BIGSERIAL PRIMARY KEY,
    room_id BIGINT NOT NULL REFERENCES rooms(id)
        ON DELETE CASCADE,
    sender_id BIGINT NOT NULL REFERENCES users(id)
        ON DELETE RESTRICT,
    content TEXT NOT NULL
        CHECK (LENGTH(TRIM(content)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ==========================================
-- INDEXES FOR COMMON QUERIES
-- ==========================================

CREATE INDEX idx_memberships_user
ON memberships(user_id);

CREATE INDEX idx_memberships_room
ON memberships(room_id);

CREATE INDEX idx_messages_room_created
ON messages(room_id, created_at DESC);

CREATE INDEX idx_messages_sender
ON messages(sender_id);


