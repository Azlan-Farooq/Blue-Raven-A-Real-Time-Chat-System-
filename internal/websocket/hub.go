package websocket

import (
	"sync"

	"github.com/gorilla/websocket"
)

type Client struct {
	Conn   *websocket.Conn
	Send   chan []byte
	RoomID int64
	UserID int64
	Hub    *Hub
}

type Hub struct {
	mu      sync.Mutex
	clients map[int64]map[*Client]bool
}

func NewHub() *Hub {
	return &Hub{
		clients: make(map[int64]map[*Client]bool),
	}
}

// Register a client in a room.
func (h *Hub) Register(client *Client) {
	h.mu.Lock()
	defer h.mu.Unlock()

	if h.clients[client.RoomID] == nil {
		h.clients[client.RoomID] = make(map[*Client]bool)
	}

	h.clients[client.RoomID][client] = true
}

// Remove a client when disconnected.
func (h *Hub) Unregister(client *Client) {
	h.mu.Lock()
	defer h.mu.Unlock()

	room := h.clients[client.RoomID]

	if room != nil {
		if _, exists := room[client]; exists {
			delete(room, client)
			close(client.Send)
		}

		if len(room) == 0 {
			delete(h.clients, client.RoomID)
		}
	}
}

// Send a message to every connected client in a room.
func (h *Hub) Broadcast(roomID int64, message []byte) {
	h.mu.Lock()
	defer h.mu.Unlock()

	for client := range h.clients[roomID] {
		select {
		case client.Send <- message:
		default:
			// Disconnect clients whose send buffers are full.
			delete(h.clients[roomID], client)
			close(client.Send)
		}
	}

	if len(h.clients[roomID]) == 0 {
		delete(h.clients, roomID)
	}
}

// Number of active connections in a room.
func (h *Hub) ClientCount(roomID int64) int {
	h.mu.Lock()
	defer h.mu.Unlock()

	return len(h.clients[roomID])
}
