package handlers

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"strconv"
	"strings"
	"time"

	"chat-system/internal/models"
	chatws "chat-system/internal/websocket"

	"github.com/golang-jwt/jwt/v5"
	"github.com/gorilla/websocket"
	"github.com/jackc/pgx/v5/pgxpool"
)

const (
	maxMessageSize = 4000
	sendBufferSize = 64
	databaseTimeout = 5 * time.Second
)

type WebSocketHandler struct {
	DB        *pgxpool.Pool
	Hub       *chatws.Hub
	JWTSecret string
}

type IncomingMessage struct {
	Content string `json:"content"`
}

type MessageEvent struct {
	ID        int64     `json:"id"`
	RoomID    int64     `json:"room_id"`
	SenderID  int64     `json:"sender_id"`
	Content   string    `json:"content"`
	Timestamp time.Time `json:"timestamp"`
}

var upgrader = websocket.Upgrader{
	ReadBufferSize:  1024,
	WriteBufferSize: 1024,
	// Gorilla's default same-origin policy is retained.
}

// Authenticate the user using JWT.
func (h *WebSocketHandler) authenticate(tokenString string) (*models.Claims, error) {
	claims := &models.Claims{}
	token, err := jwt.ParseWithClaims(
		tokenString,
		claims,
		func(token *jwt.Token) (interface{}, error) {
			if _, ok := token.Method.(*jwt.SigningMethodHMAC); !ok {
				return nil, jwt.ErrSignatureInvalid
			}
			return []byte(h.JWTSecret), nil
		},
		jwt.WithValidMethods([]string{"HS256"}),
	)
	if err != nil || token == nil || !token.Valid {
		return nil, errors.New("invalid token")
	}
	if claims.UserID <= 0 {
		return nil, errors.New("invalid user ID")
	}
	return claims, nil
}

// Establish WebSocket connection.
func (h *WebSocketHandler) ServeWS(w http.ResponseWriter, r *http.Request) {
	tokenString := r.URL.Query().Get("token")
	roomID, err := strconv.ParseInt(r.URL.Query().Get("room_id"), 10, 64)
	if tokenString == "" || err != nil || roomID <= 0 {
		http.Error(w, "Valid token and room_id required", http.StatusBadRequest)
		return
	}

	claims, err := h.authenticate(tokenString)
	if err != nil {
		http.Error(w, "Unauthorized", http.StatusUnauthorized)
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), databaseTimeout)
	defer cancel()

	var isMember bool
	err = h.DB.QueryRow(
		ctx,
		`SELECT EXISTS (
			SELECT 1 FROM memberships
			WHERE room_id = $1 AND user_id = $2
		)`,
		roomID, claims.UserID,
	).Scan(&isMember)
	if err != nil {
		http.Error(w, "Could not verify room membership", http.StatusInternalServerError)
		return
	}
	if !isMember {
		http.Error(w, "You are not a member of this room", http.StatusForbidden)
		return
	}

	conn, err := upgrader.Upgrade(w, r, nil)
	if err != nil {
		return
	}

	client := &chatws.Client{
		Conn:   conn,
		Send:   make(chan []byte, sendBufferSize),
		RoomID: roomID,
		UserID: claims.UserID,
		Hub:    h.Hub,
	}
	h.Hub.Register(client)
	go h.writePump(client)
	h.readPump(client)
}

// Read messages from connected users.
func (h *WebSocketHandler) readPump(client *chatws.Client) {
	defer func() {
		h.Hub.Unregister(client)
		client.Conn.Close()
	}()

	client.Conn.SetReadLimit(maxMessageSize)
	client.Conn.SetReadDeadline(time.Now().Add(60 * time.Second))
	client.Conn.SetPongHandler(func(string) error {
		client.Conn.SetReadDeadline(time.Now().Add(60 * time.Second))
		return nil
	})

	for {
		messageType, data, err := client.Conn.ReadMessage()
		if err != nil {
			break
		}
		if messageType != websocket.TextMessage {
			continue
		}

		var input IncomingMessage
		if err := json.Unmarshal(data, &input); err != nil {
			continue
		}
		input.Content = strings.TrimSpace(input.Content)
		if input.Content == "" || len(input.Content) > maxMessageSize {
			continue
		}

		// Bound each database operation so a stalled database cannot block
		// this WebSocket reader indefinitely.
		ctx, cancel := context.WithTimeout(context.Background(), databaseTimeout)
		var isMember bool
		err = h.DB.QueryRow(
			ctx,
			`SELECT EXISTS (
				SELECT 1 FROM memberships
				WHERE room_id = $1 AND user_id = $2
			)`,
			client.RoomID, client.UserID,
		).Scan(&isMember)
		cancel()
		if err != nil || !isMember {
			break
		}

		var message MessageEvent
		ctx, cancel = context.WithTimeout(context.Background(), databaseTimeout)
		err = h.DB.QueryRow(
			ctx,
			`INSERT INTO messages (room_id, sender_id, content)
			 VALUES ($1, $2, $3)
			 RETURNING id, room_id, sender_id, content, created_at`,
			client.RoomID, client.UserID, input.Content,
		).Scan(
			&message.ID,
			&message.RoomID,
			&message.SenderID,
			&message.Content,
			&message.Timestamp,
		)
		cancel()
		if err != nil {
			continue
		}

		event, err := json.Marshal(message)
		if err != nil {
			continue
		}
		h.Hub.Broadcast(client.RoomID, event)
	}
}

// Send messages and heartbeat pings to connected clients.
func (h *WebSocketHandler) writePump(client *chatws.Client) {
	ticker := time.NewTicker(50 * time.Second)
	defer func() {
		ticker.Stop()
		client.Conn.Close()
	}()

	for {
		select {
		case message, ok := <-client.Send:
			client.Conn.SetWriteDeadline(time.Now().Add(10 * time.Second))
			if !ok {
				client.Conn.WriteMessage(websocket.CloseMessage, []byte{})
				return
			}
			if err := client.Conn.WriteMessage(websocket.TextMessage, message); err != nil {
				return
			}
		case <-ticker.C:
			client.Conn.SetWriteDeadline(time.Now().Add(10 * time.Second))
			if err := client.Conn.WriteMessage(websocket.PingMessage, nil); err != nil {
				return
			}
		}
	}
}
