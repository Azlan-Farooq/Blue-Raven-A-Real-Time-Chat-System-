
# Blue Raven – Database Schema Documentation

## 1. Overview

Blue Raven uses PostgreSQL as its relational database.

The database contains four main tables:

1. users
2. rooms
3. memberships
4. messages

These tables manage user accounts, chat rooms, room memberships, and messages.

## 2. Users Table

Stores registered user information.

| Column | Type | Description |
|---|---|---|
| id | BIGSERIAL | Primary key |
| username | VARCHAR(50) | Unique username |
| email | VARCHAR(255) | Unique email |
| password_hash | TEXT | Hashed password |
| is_active | BOOLEAN | Account status |
| created_at | TIMESTAMPTZ | Account creation time |
| updated_at | TIMESTAMPTZ | Last update time |

Constraints:
- Primary key on id.
- Unique username.
- Unique email.
- Password hash cannot be NULL.

## 3. Rooms Table

Stores chat room information.

| Column | Type | Description |
|---|---|---|
| id | BIGSERIAL | Primary key |
| name | VARCHAR(100) | Room name |
| description | TEXT | Room description |
| created_by | BIGINT | Foreign key referencing users |
| created_at | TIMESTAMPTZ | Creation time |
| updated_at | TIMESTAMPTZ | Last update time |

Each room has one creator.

A user can create multiple rooms.

## 4. Memberships Table

Connects users with chat rooms.

| Column | Type | Description |
|---|---|---|
| id | BIGSERIAL | Primary key |
| room_id | BIGINT | Foreign key referencing rooms |
| user_id | BIGINT | Foreign key referencing users |
| role | VARCHAR(20) | Admin or member |
| joined_at | TIMESTAMPTZ | Membership creation time |

The memberships table establishes a many-to-many relationship between users and rooms.

Constraints:
- Each membership belongs to an existing user.
- Each membership belongs to an existing room.
- A user cannot join the same room twice.
- Role must be admin or member.

## 5. Messages Table

Stores messages sent by users.

| Column | Type | Description |
|---|---|---|
| id | BIGSERIAL | Primary key |
| room_id | BIGINT | Foreign key referencing rooms |
| sender_id | BIGINT | Foreign key referencing users |
| content | TEXT | Message content |
| created_at | TIMESTAMPTZ | Message creation time |

Each message belongs to one room and has one sender.

## 6. Database Relationships

### Users and Rooms

One user can create multiple rooms.

Each room has one creator.

### Users and Memberships

One user can have multiple room memberships.

Each membership belongs to one user.

### Rooms and Memberships

One room can contain multiple members.

Each membership belongs to one room.

### Rooms and Messages

One room can contain multiple messages.

Each message belongs to one room.

### Users and Messages

One user can send multiple messages.

Each message has one sender.

## 7. Foreign Key Relationships

| Table | Column | References |
|---|---|---|
| rooms | created_by | users(id) |
| memberships | room_id | rooms(id) |
| memberships | user_id | users(id) |
| messages | room_id | rooms(id) |
| messages | sender_id | users(id) |

## 8. Database Indexes

The database uses indexes to improve query performance:

- idx_users_email_lower
- idx_users_username_lower
- idx_memberships_user
- idx_memberships_room
- idx_messages_room_created
- idx_messages_sender

## 9. Data Integrity

The database uses:

- Primary keys.
- Foreign keys.
- Unique constraints.
- NOT NULL constraints.
- Role validation.
- Cascading deletion where appropriate.

## 10. Database Technology

PostgreSQL is accessed through the pgx Go driver.

Database connection information is provided through environment variables.

Never commit actual database credentials or passwords to GitHub.
