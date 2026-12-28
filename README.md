## Integrated local stack (release candidate)

Once the integration branch is checked out, run Docker Desktop and execute:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-integrated.ps1
```

Open http://127.0.0.1:3000. This is a new, isolated development stack; it does not reuse your existing Go or Python volumes. See [integration guide](docs/INTEGRATED_LOCAL.md) for validation, admin setup and limitations. Live-stack verification is required before merge.

# Blue Raven – Real-Time Chat System

A web-based real-time chat system. The Go backend provides PostgreSQL persistence, JWT authentication, room management, and real-time messaging over WebSocket. The wider project may also include Python microservices and a JavaScript frontend.

## Backend technology
- Go
- PostgreSQL
- Gorilla Mux
- Gorilla WebSocket
- pgx
- JWT (HS256)
- bcrypt

## Prerequisites
- Go (use the version declared in `go.mod`)
- PostgreSQL
- Git

## 1. Clone the repository
```bash
git clone https://github.com/Azlan-Farooq/Blue-Raven-A-Real-Time-Chat-System-.git
cd Blue-Raven-A-Real-Time-Chat-System-
```

## 2. Configure environment variables
Create a local `.env` file in the repository root. Never commit this file.

Configure the values required by the application, including the database connection and JWT secret. Example variable names:

```env
APP_PORT=8080
DB_HOST=localhost
DB_PORT=5432
DB_USER=chat_user
DB_PASSWORD=replace_with_your_local_password
DB_NAME=chat_system
DB_SSLMODE=disable
JWT_SECRET=replace_with_a_new_random_secret_at_least_32_characters
```

Check the configuration loader in the source code for the exact variable names supported by your checkout.

**Security notice:** A JWT token was previously committed to this README. Treat that token as compromised. Generate a new JWT signing secret, update your local environment, and restart the backend. Changing the signing secret invalidates tokens signed with the old secret. Do not reuse or publish the exposed token.

## 3. Create and initialize the PostgreSQL database
Create a PostgreSQL database and user matching your local configuration. For example:

```sql
CREATE USER chat_user WITH PASSWORD 'choose_a_local_password';
CREATE DATABASE chat_system OWNER chat_user;
```

Apply the initial schema:

```bash
psql -h localhost -U chat_user -d chat_system -f migrations/001_initial_schema.sql
```

## 4. Download dependencies
```bash
go mod download
```

## 5. Run the backend
From the repository root:

```bash
go run ./cmd/server
```

The example configuration uses port 8080. Confirm the health endpoint using:

```bash
curl http://localhost:8080/health
```

## 6. Documentation and API testing
- [REST API Documentation](docs/API_DOCUMENTATION.md)
- [WebSocket Documentation](docs/WEBSOCKET_DOCUMENTATION.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [Entity Relationship Diagram](docs/er-diagram.md)
- Postman collection: `postman/chat-system.postman_collection.json`

Import the Postman collection into Postman, set its collection variables, register a test user, and log in to obtain a token before calling protected endpoints.

## 7. Security notes
- Keep `.env` out of Git.
- Never commit passwords, JWTs, access tokens, or production credentials.
- Use a newly generated, high-entropy JWT secret.
- Use HTTPS/WSS and explicitly configure trusted browser origins before production deployment.
- The WebSocket endpoint currently accepts the JWT as a query parameter. Query-string tokens may appear in proxy or server logs; avoid sharing real connection URLs and use short-lived tokens.

## 8. Phase 3 frontend

Start with [web/README.md](web/README.md) for the responsive browser UI, demo mode, local gateway setup, and integration limitations.
