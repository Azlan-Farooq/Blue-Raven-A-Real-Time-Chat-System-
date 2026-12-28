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
	"chat-system/internal/middleware"
	chatws "chat-system/internal/websocket"

	"github.com/gorilla/websocket"
	"github.com/jackc/pgx/v5/pgxpool"
    "github.com/jackc/pgx/v5"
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
    return middleware.ParseToken(h.JWTSecret,tokenString)
}

func (h *WebSocketHandler) allowed(client *chatws.Client,claims *models.Claims,memberID int64) bool {
    if !time.Now().Before(claims.ExpiresAt.Time){return false}
    ctx,cancel:=context.WithTimeout(context.Background(),databaseTimeout);defer cancel()
    var ok bool
    err:=h.DB.QueryRow(ctx,`SELECT EXISTS(SELECT 1 FROM memberships m JOIN users u ON u.id=m.user_id
      WHERE m.id=$1 AND m.room_id=$2 AND m.user_id=$3 AND u.is_active AND u.session_version=$4)`,
      memberID,client.RoomID,client.UserID,claims.SessionVersion).Scan(&ok)
    return err==nil && ok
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

    var memberID int64
    err=h.DB.QueryRow(ctx,`SELECT m.id FROM memberships m JOIN users u ON u.id=m.user_id
        WHERE m.room_id=$1 AND m.user_id=$2 AND u.is_active AND u.session_version=$3`,
        roomID,claims.UserID,claims.SessionVersion).Scan(&memberID)
    if errors.Is(err,pgx.ErrNoRows) {http.Error(w,"Room unavailable",http.StatusForbidden);return}
    if err!=nil {http.Error(w,"Service unavailable",http.StatusServiceUnavailable);return}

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
	go h.writePump(client,claims,memberID)
	h.readPump(client,claims,memberID)
}

// Read messages from connected users.
func (h *WebSocketHandler) readPump(client *chatws.Client, claims *models.Claims, memberID int64) {
	defer func() {
		h.Hub.Unregister(client)
		client.Conn.Close()
	}()

	client.Conn.SetReadLimit(32768)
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
		if input.Content == "" || len(input.Content) > maxMessageSize || strings.ContainsRune(input.Content, 0) {
			continue
		}

        // Check and lock the live user and membership in the same transaction as the message.
        if !time.Now().Before(claims.ExpiresAt.Time){break}
        ctx,cancel:=context.WithTimeout(context.Background(),databaseTimeout)
        tx,err:=h.DB.Begin(ctx)
        if err!=nil{cancel();break}
        var locked int64
        err=tx.QueryRow(ctx,`SELECT m.id FROM memberships m JOIN users u ON u.id=m.user_id
          WHERE m.id=$1 AND m.room_id=$2 AND m.user_id=$3 AND u.is_active AND u.session_version=$4
          FOR SHARE OF m,u`,memberID,client.RoomID,client.UserID,claims.SessionVersion).Scan(&locked)
        if err!=nil{_ = tx.Rollback(ctx);cancel();break}
        var message MessageEvent
        err=tx.QueryRow(ctx,`INSERT INTO messages(room_id,sender_id,content) VALUES($1,$2,$3)
          RETURNING id,room_id,sender_id,content,created_at`,client.RoomID,client.UserID,input.Content).
          Scan(&message.ID,&message.RoomID,&message.SenderID,&message.Content,&message.Timestamp)
        if err==nil{err=tx.Commit(ctx)}else{_ = tx.Rollback(ctx)}
        cancel()
        if err!=nil{break}

		event, err := json.Marshal(message)
		if err != nil {
			continue
		}
		h.Hub.Broadcast(client.RoomID, event)
	}
}

// Send messages and heartbeat pings to connected clients.
func (h *WebSocketHandler) writePump(client *chatws.Client, claims *models.Claims, memberID int64) {
	ticker := time.NewTicker(5 * time.Second)
	defer func() {
		ticker.Stop()
		client.Conn.Close()
	}()

	for {
		select {
		case message, ok := <-client.Send:
            if !h.allowed(client,claims,memberID){return}
			client.Conn.SetWriteDeadline(time.Now().Add(10 * time.Second))
			if !ok {
				client.Conn.WriteMessage(websocket.CloseMessage, []byte{})
				return
			}
			if err := client.Conn.WriteMessage(websocket.TextMessage, message); err != nil {
				return
			}
		case <-ticker.C:
            if !h.allowed(client,claims,memberID){return}
			client.Conn.SetWriteDeadline(time.Now().Add(10 * time.Second))
			if err := client.Conn.WriteMessage(websocket.PingMessage, nil); err != nil {
				return
			}
		}
	}
}
