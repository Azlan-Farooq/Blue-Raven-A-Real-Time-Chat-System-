# Blue Raven – REST API Documentation

## 1. Overview

Blue Raven is a real-time chat system. Its Go backend provides user authentication, room management, and membership management using PostgreSQL.

## 2. Base URL

```text
http://localhost:8080
```

## 3. Authentication

Protected endpoints require a JWT access token in this header:

```text
Authorization: Bearer YOUR_JWT_TOKEN
```

Tokens are signed using HS256. Use the token returned by the login endpoint; never commit a real token or signing secret.

## 4. API Endpoints

### 4.1 Health Check
- Method: GET
- Endpoint: `/health`
- Authentication: Not required

### 4.2 User Registration
- Method: POST
- Endpoint: `/api/register`
- Authentication: Not required

Request:
```json
{
  "username": "alice",
  "email": "alice@example.com",
  "password": "strongpassword"
}
```

Passwords are hashed with bcrypt before storage.

Expected errors include 400 for invalid input, 409 for an existing username/email, and 500 for an internal failure.

### 4.3 User Login
- Method: POST
- Endpoint: `/api/login`
- Authentication: Not required

Request:
```json
{
  "username": "alice",
  "password": "strongpassword"
}
```

Use the credentials of a registered user. On success, the response includes a JWT token. Login may also accept an email if supported by the current handler.

Expected errors include 400 for invalid input, 401 for invalid credentials, and 500 for an internal failure.

### 4.4 Get User Profile
- Method: GET
- Endpoint: `/api/profile`
- Authentication: Required

This endpoint verifies the authenticated session. Refer to the handler implementation for the exact response body.

### 4.5 Create Chat Room
- Method: POST
- Endpoint: `/api/rooms`
- Authentication: Required

Request:
```json
{
  "name": "Project Team",
  "description": "Team discussion room"
}
```

The creator is automatically added as the room administrator. Success returns 201 Created and the created room.

### 4.6 List User Rooms
- Method: GET
- Endpoint: `/api/rooms`
- Authentication: Required

Returns rooms in which the authenticated user is a member.

### 4.7 Update Chat Room
- Method: PUT
- Endpoint: `/api/rooms/{id}`
- Authentication: Required
- Permission: Room administrator

Request:
```json
{
  "name": "Updated Project Team",
  "description": "Updated description"
}
```

Success returns 200 OK. Invalid input returns 400. A missing room or insufficient administrator permission currently returns 403.

### 4.8 Delete Chat Room
- Method: DELETE
- Endpoint: `/api/rooms/{id}`
- Authentication: Required
- Permission: Room administrator

Success returns 200 OK. A missing room or insufficient administrator permission currently returns 403.

### 4.9 Add Room Member
- Method: POST
- Endpoint: `/api/rooms/{id}/members`
- Authentication: Required
- Permission: Room administrator

Request:
```json
{
  "user_id": 2
}
```

Success returns 201 Created.

Possible errors:
- 400: Invalid room ID or user ID.
- 403: The requester is not a room administrator.
- 404: The target user or room does not exist.
- 409: The user is already a member.
- 500: Database or permission-check failure.

### 4.10 Remove Room Member
- Method: DELETE
- Endpoint: `/api/rooms/{id}/members/{userId}`
- Authentication: Required
- Permission: Room administrator

Success returns 200 OK. Invalid IDs return 400. If the member cannot be removed or administrator permission is missing, the current handler returns 403.

## 5. Common HTTP Status Codes

| Status | Meaning |
|---|---|
| 200 | Request successful |
| 201 | Resource created |
| 400 | Bad request |
| 401 | Authentication required or invalid |
| 403 | Permission denied |
| 404 | Requested user or resource not found |
| 409 | Conflict, such as duplicate membership |
| 500 | Internal server error |

## 6. Security
- JWT authentication protects private endpoints.
- Passwords are hashed using bcrypt.
- Room membership and administrator permissions are checked by the backend.
- Database credentials and JWT secrets belong in local environment variables, never in Git.
- Use HTTPS in production.

## 7. Technologies
- Go
- PostgreSQL
- JWT
- bcrypt
- Gorilla WebSocket
- pgx PostgreSQL driver
