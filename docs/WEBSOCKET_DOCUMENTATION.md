# WebSocket API Documentation

## 1. Overview

The Chat System uses WebSockets to provide real-time communication between users in the same chat room.

The Go backend uses Gorilla WebSocket to manage persistent connections and broadcast messages.

## 2. Connection Endpoint

**Method:** GET

**URL:**
```text
ws://localhost:8080/ws?room_id=ROOM_ID&token=JWT_TOKEN
```

### Required Parameters

| Parameter | Description |
|---|---|
| room_id | ID of the chat room |
| token | Valid JWT authentication token |

## 3. Authentication

Users must provide a valid JWT token.

The server:
1. Validates the JWT signature.
2. Extracts the authenticated user ID.
3. Checks whether the user belongs to the requested room.
4. Establishes the WebSocket connection if authorized.

## 4. Sending Messages

Clients send messages in JSON format.

**Example:**

```json
{
  "content": "Hello everyone!"
}
```

Message content must not be empty and must not exceed 4000 bytes.

## 5. Receiving Messages

The server saves each message in PostgreSQL before broadcasting it to connected room members.

**Example response:**

```json
{
  "id": 1,
  "room_id": 1,
  "sender_id": 2,
  "content": "Hello everyone!",
  "timestamp": "2026-12-25T15:30:00Z"
}
```

### Message Fields

| Field | Description |
|---|---|
| id | Unique message ID |
| room_id | Room where message was sent |
| sender_id | ID of message sender |
| content | Message text |
| timestamp | Message creation time |

## 6. Broadcasting

- Messages are broadcast to connected clients in the same room.
- The sender also receives the broadcast.
- Messages are not broadcast to other rooms.
- Messages are stored in PostgreSQL before broadcasting.

## 7. Connection Management

The backend implements:

- Client registration and removal.
- Goroutines for concurrent reading and writing.
- Go channels for outgoing messages.
- Mutex locks for safe access to connected clients.
- Ping/Pong heartbeat mechanism.
- Disconnection handling.

## 8. Error Handling

| HTTP Status | Meaning |
|---|---|
| 400 | Missing or invalid connection parameters |
| 401 | Invalid or expired JWT |
| 403 | User is not a member of the room |
| 500 | Database membership verification failed |

## 9. Testing

The WebSocket endpoint can be tested using WebSocket King.

Example connection:

```text
ws://localhost:8080/ws?room_id=1&token=YOUR_JWT_TOKEN
```

Connect two authorized users to the same room and send a JSON message to verify real-time broadcasting.

## 10. Technology Stack

- Go
- Gorilla WebSocket
- Goroutines
- Channels
- PostgreSQL
- JWT Authentication