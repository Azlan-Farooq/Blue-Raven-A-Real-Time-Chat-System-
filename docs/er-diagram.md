
# Blue Raven – Entity Relationship Diagram

The following diagram represents the relationships between the four main database tables.

```mermaid
erDiagram

    USERS ||--o{ ROOMS : creates

    USERS ||--o{ MEMBERSHIPS : joins

    ROOMS ||--o{ MEMBERSHIPS : contains

    USERS ||--o{ MESSAGES : sends

    ROOMS ||--o{ MESSAGES : contains

    USERS {
        BIGINT id PK
        VARCHAR username
        VARCHAR email
        TEXT password_hash
        BOOLEAN is_active
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    ROOMS {
        BIGINT id PK
        VARCHAR name
        TEXT description
        BIGINT created_by FK
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    MEMBERSHIPS {
        BIGINT id PK
        BIGINT room_id FK
        BIGINT user_id FK
        VARCHAR role
        TIMESTAMPTZ joined_at
    }

    MESSAGES {
        BIGINT id PK
        BIGINT room_id FK
        BIGINT sender_id FK
        TEXT content
        TIMESTAMPTZ created_at
    }
```

## Relationship Explanation

1. USERS to ROOMS: One user can create multiple rooms.
2. USERS to MEMBERSHIPS: One user can join multiple rooms.
3. ROOMS to MEMBERSHIPS: One room can have multiple members.
4. USERS to MESSAGES: One user can send multiple messages.
5. ROOMS to MESSAGES: One room can contain multiple messages.

The MEMBERSHIPS table implements the many-to-many relationship between USERS and ROOMS.
