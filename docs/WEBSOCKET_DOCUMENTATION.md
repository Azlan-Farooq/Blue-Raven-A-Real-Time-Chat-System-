# Blue Raven – WebSocket Documentation

## 1. Overview

Blue Raven uses WebSocket connections for real-time room messaging. The Go backend uses Gorilla WebSocket and PostgreSQL.

## 2. Connection Endpoint

The WebSocket endpoint is:

```text
ws://localhost:8080/ws?room_id=ROOM_ID&token=JWT_TOKEN
```

Parameters:
- `room_id`: ID of the chat room.
- `token`: valid JWT access token.

The token is currently passed in the query string. Query strings may be recorded by proxies or logs; do not share real connection URLs. For production, consider a safer short-lived ticket or another secure token transport.

## 3. Authentication and Authorization

Before upgrading the HTTP connection, the server:
1. Reads the JWT and room ID.
2. Validates the token using HS256.
3. Extracts the authenticated user ID.
4. Checks that the user belongs to the requested room.
5. Upgrades the request to WebSocket only when authorization succeeds.

The upgrader retains Gorilla WebSocket's default same-origin policy. Configure an explicit trusted-origin policy when deploying a browser frontend on a different origin.

## 4. Sending Messages

Send a text frame containing JSON:

```json
{
  "content": "Hello everyone!"
}
```

The server rejects malformed JSON, empty content, non-text frames, and messages exceeding 4000 bytes.

## 5. Receiving Messages

The server checks that the sender is still a member, stores the message in PostgreSQL, and broadcasts it to connected clients in the same room only after the insert succeeds.

Example event:

```json
{
  "id": 1,
  "room_id": 1,
  "sender_id": 2,
  "content": "Hello everyone!",
  "timestamp": "2026-12-25T12:00:00Z"
}
```

The event contains the message ID, room ID, sender ID, content, and creation timestamp.

## 6. Connection Management

The backend uses:
- A Hub to track clients by room.
- Goroutines for concurrent reading and writing.
- Buffered Go channels for outgoing messages.
- A mutex to protect Hub state.
- Ping/Pong heartbeats.
- Read and write deadlines.
- Five-second timeouts for WebSocket database operations.
- Client cleanup when a connection closes.

## 7. Error Handling

Before the WebSocket upgrade, the server can return:
- 400: Missing or invalid connection parameters.
- 401: Invalid JWT.
- 403: User is not a member of the room.
- 500: Database membership verification failed.

After upgrade, a database failure during message processing prevents that message from being broadcast. A membership recheck failure closes the read loop.

## 8. Testing

Use WebSocket King or another WebSocket client:
1. Start the Go server and PostgreSQL.
2. Register and log in two test users.
3. Create a room and add the second user.
4. Connect both users to the same room using their own JWTs.
5. Send a JSON text message from one client.
6. Confirm both authorized clients receive the saved message.
7. Connect a non-member and confirm the connection is rejected.

## 9. Technology Stack
- Go
- Gorilla WebSocket
- Goroutines and channels
- PostgreSQL
- JWT authentication
