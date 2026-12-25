
# Blue Raven – REST API Documentation

## 1. Overview

Blue Raven is a real-time chat system developed using Go and PostgreSQL.

The REST API handles user authentication, room management, and room membership.

## 2. Base URL

```text
http://localhost:8080
```

## 3. Authentication

Protected endpoints require a JWT token.

Include the following HTTP header:

```text
Authorization: Bearer YOUR_JWT_TOKEN
```

JWT tokens are signed using HS256 and expire after 24 hours.

## 4. API Endpoints

### 4.1 Health Check

- Method: GET
- Endpoint: `/health`
- Authentication: Not required

Success Response:

```text
Chat System API is running
```

### 4.2 User Registration

- Method: POST
- Endpoint: `/api/register`
- Authentication: Not required

Request Body:

```json
{
  "username": "alice",
  "email": "alice@example.com",
  "password": "strongpassword"
}
```

Success Response (201):

```json
{
  "message": "Registration successful",
  "user": {
    "id": 1,
    "username": "alice",
    "email": "alice@example.com",
    "created_at": "2026-12-25T12:00:00Z"
  }
}
```

Validation:
- Username must contain 3–50 characters.
- Email must be valid.
- Password must contain at least 8 characters.
- Passwords are hashed using bcrypt.

Possible errors:
- 400: Invalid input.
- 409: Username or email already exists.
- 500: Registration failed.

### 4.3 User Login

- Method: POST
- Endpoint: `/api/login`
- Authentication: Not required

Request Body:

```json
{
  "username": "alice",
  "password": "strongpassword"
}
```

Alternatively, users can log in using their email.

Success Response (200):

```json
{
  "message": "Login successful",
  "user": {
    "id": 1,
    "username": "alice",
    "email": "alice@example.com",
    "created_at": "2026-12-25T12:00:00Z"
  },
  "token": "JWT_TOKEN"
}
```

Possible errors:
- 400: Invalid request.
- 401: Invalid credentials.
- 500: Login or token generation failed.

### 4.4 Get User Profile

- Method: GET
- Endpoint: `/api/profile`
- Authentication: Required

Success Response:

```json
{
  "message": "Authenticated successfully"
}
```

Possible errors:
- 401: Unauthorized.

Note: This endpoint currently verifies authentication but does not return complete user profile information.

### 4.5 Create Chat Room

- Method: POST
- Endpoint: `/api/rooms`
- Authentication: Required

Request Body:

```json
{
  "name": "Project Team",
  "description": "Team discussion room"
}
```

Success Response (201):

```json
{
  "message": "Room created successfully",
  "room": {
    "id": 1,
    "name": "Project Team",
    "description": "Team discussion room",
    "created_by": 1,
    "member_count": 1,
    "created_at": "2026-12-25T12:00:00Z"
  }
}
```

The room creator is automatically assigned the administrator role.

### 4.6 List User Rooms

- Method: GET
- Endpoint: `/api/rooms`
- Authentication: Required

Success Response:

```json
{
  "rooms": []
}
```

Returns rooms in which the authenticated user is a member.

### 4.7 Update Chat Room

- Method: PUT
- Endpoint: `/api/rooms/{id}`
- Authentication: Required
- Permission: Room administrator

Request Body:

```json
{
  "name": "Updated Team",
  "description": "Updated description"
}
```

Success Response:

```json
{
  "message": "Room updated successfully"
}
```

### 4.8 Delete Chat Room

- Method: DELETE
- Endpoint: `/api/rooms/{id}`
- Authentication: Required
- Permission: Room administrator

Success Response:

```json
{
  "message": "Room deleted successfully"
}
```

### 4.9 Add Room Member

- Method: POST
- Endpoint: `/api/rooms/{id}/members`
- Authentication: Required
- Permission: Room administrator

Request Body:

```json
{
  "user_id": 2
}
```

Success Response:

```json
{
  "message": "Member added successfully"
}
```

### 4.10 Remove Room Member

- Method: DELETE
- Endpoint: `/api/rooms/{id}/members/{userId}`
- Authentication: Required
- Permission: Room administrator

Success Response:

```json
{
  "message": "Member removed successfully"
}
```

## 5. HTTP Status Codes

| Status | Description |
|---|---|
| 200 | Request successful |
| 201 | Resource created |
| 400 | Bad request |
| 401 | Unauthorized |
| 403 | Forbidden |
| 404 | Resource not found |
| 409 | Conflict |
| 500 | Internal server error |

## 6. Security

- JWT authentication protects private endpoints.
- Passwords are hashed using bcrypt.
- Room membership is verified before accessing protected room functionality.
- Administrator permissions protect room management operations.
- Database credentials and JWT secrets must be stored in environment variables.

## 7. Technologies

- Go
- PostgreSQL
- JWT
- bcrypt
- Gorilla WebSocket
- pgx PostgreSQL driver
