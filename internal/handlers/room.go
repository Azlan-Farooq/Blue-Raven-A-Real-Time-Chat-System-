package handlers

import (
	"encoding/json"
	"errors"
	"net/http"
	"strconv"
	"strings"

	"chat-system/internal/models"

	"github.com/gorilla/mux"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgxpool"
)

type RoomHandler struct {
	DB *pgxpool.Pool
}

type RoomRequest struct {
	Name        string `json:"name"`
	Description string `json:"description"`
}

type MemberRequest struct {
	UserID int64 `json:"user_id"`
}

func getUserID(r *http.Request) (int64, bool) {
	claims, ok := r.Context().Value(models.UserContextKey).(*models.Claims)
	if !ok || claims == nil || claims.UserID <= 0 {
		return 0, false
	}
	return claims.UserID, true
}

func parseRoomID(r *http.Request) (int64, error) {
	return strconv.ParseInt(mux.Vars(r)["id"], 10, 64)
}

// CREATE ROOM
func (h *RoomHandler) CreateRoom(w http.ResponseWriter, r *http.Request) {
	userID, ok := getUserID(r)
	if !ok {
		writeJSON(w, http.StatusUnauthorized, map[string]string{
			"error": "Invalid user session",
		})
		return
	}

	var input RoomRequest

	if err := json.NewDecoder(r.Body).Decode(&input); err != nil {
		writeJSON(w, http.StatusBadRequest, map[string]string{
			"error": "Invalid JSON",
		})
		return
	}

	input.Name = strings.TrimSpace(input.Name)

	if input.Name == "" || len(input.Name) > 100 {
		writeJSON(w, http.StatusBadRequest, map[string]string{
			"error": "Room name must be between 1 and 100 characters",
		})
		return
	}

	if len(input.Description) > 2000 {
		writeJSON(w, http.StatusBadRequest, map[string]string{
			"error": "Description is too long",
		})
		return
	}

	tx, err := h.DB.Begin(r.Context())
	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{
			"error": "Could not start transaction",
		})
		return
	}
	defer tx.Rollback(r.Context())

	var room models.Room

	err = tx.QueryRow(
		r.Context(),
		`INSERT INTO rooms (name, description, created_by)
		 VALUES ($1, $2, $3)
		 RETURNING id, name, description, created_by, created_at`,
		input.Name, input.Description, userID,
	).Scan(
		&room.ID, &room.Name, &room.Description,
		&room.CreatedBy, &room.CreatedAt,
	)

	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{
			"error": "Room creation failed",
		})
		return
	}

	_, err = tx.Exec(
		r.Context(),
		`INSERT INTO memberships (room_id, user_id, role)
		 VALUES ($1, $2, 'admin')`,
		room.ID, userID,
	)

	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{
			"error": "Could not assign room administrator",
		})
		return
	}

	if err := tx.Commit(r.Context()); err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{
			"error": "Could not save room",
		})
		return
	}

	room.MemberCount = 1

	writeJSON(w, http.StatusCreated, map[string]interface{}{
		"message": "Room created successfully",
		"room":    room,
	})
}

// LIST MY ROOMS
func (h *RoomHandler) ListRooms(w http.ResponseWriter, r *http.Request) {
	userID, ok := getUserID(r)
	if !ok {
		writeJSON(w, http.StatusUnauthorized, map[string]string{
			"error": "Invalid user session",
		})
		return
	}

	rows, err := h.DB.Query(
		r.Context(),
		`SELECT r.id, r.name, r.description, r.created_by,
		        r.created_at, COUNT(m.user_id) AS member_count
		 FROM rooms r
		 JOIN memberships mine ON mine.room_id = r.id
		 LEFT JOIN memberships m ON m.room_id = r.id
		 WHERE mine.user_id = $1
		 GROUP BY r.id
		 ORDER BY r.created_at DESC`,
		userID,
	)

	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{
			"error": "Could not retrieve rooms",
		})
		return
	}
	defer rows.Close()

	rooms := []models.Room{}

	for rows.Next() {
		var room models.Room

		err := rows.Scan(
			&room.ID, &room.Name, &room.Description,
			&room.CreatedBy, &room.CreatedAt, &room.MemberCount,
		)

		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{
				"error": "Could not read rooms",
			})
			return
		}

		rooms = append(rooms, room)
	}

	if err := rows.Err(); err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{
			"error": "Could not read rooms",
		})
		return
	}

	writeJSON(w, http.StatusOK, map[string]interface{}{
		"rooms": rooms,
	})
}

// UPDATE ROOM
func (h *RoomHandler) UpdateRoom(w http.ResponseWriter, r *http.Request) {
	userID, ok := getUserID(r)
	if !ok {
		writeJSON(w, http.StatusUnauthorized, map[string]string{
			"error": "Invalid user session",
		})
		return
	}

	roomID, err := parseRoomID(r)
	if err != nil || roomID <= 0 {
		writeJSON(w, http.StatusBadRequest, map[string]string{
			"error": "Invalid room ID",
		})
		return
	}

	var input RoomRequest

	if err := json.NewDecoder(r.Body).Decode(&input); err != nil {
		writeJSON(w, http.StatusBadRequest, map[string]string{
			"error": "Invalid JSON",
		})
		return
	}

	input.Name = strings.TrimSpace(input.Name)

	if input.Name == "" || len(input.Name) > 100 ||
		len(input.Description) > 2000 {
		writeJSON(w, http.StatusBadRequest, map[string]string{
			"error": "Invalid room name or description",
		})
		return
	}

	tag, err := h.DB.Exec(
		r.Context(),
		`UPDATE rooms
		 SET name = $1, description = $2, updated_at = NOW()
		 WHERE id = $3
		   AND EXISTS (
		       SELECT 1 FROM memberships
		       WHERE room_id = $3 AND user_id = $4 AND role = 'admin'
		   )`,
		input.Name, input.Description, roomID, userID,
	)

	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{
			"error": "Room update failed",
		})
		return
	}

	if tag.RowsAffected() == 0 {
		writeJSON(w, http.StatusForbidden, map[string]string{
			"error": "Room not found or administrator permission required",
		})
		return
	}

	writeJSON(w, http.StatusOK, map[string]string{
		"message": "Room updated successfully",
	})
}

// DELETE ROOM
func (h *RoomHandler) DeleteRoom(w http.ResponseWriter, r *http.Request) {
	userID, ok := getUserID(r)
	if !ok {
		writeJSON(w, http.StatusUnauthorized, map[string]string{
			"error": "Invalid user session",
		})
		return
	}

	roomID, err := parseRoomID(r)
	if err != nil || roomID <= 0 {
		writeJSON(w, http.StatusBadRequest, map[string]string{
			"error": "Invalid room ID",
		})
		return
	}

	tag, err := h.DB.Exec(
		r.Context(),
		`DELETE FROM rooms
		 WHERE id = $1
		   AND EXISTS (
		       SELECT 1 FROM memberships
		       WHERE room_id = $1 AND user_id = $2 AND role = 'admin'
		   )`,
		roomID, userID,
	)

	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{
			"error": "Room deletion failed",
		})
		return
	}

	if tag.RowsAffected() == 0 {
		writeJSON(w, http.StatusForbidden, map[string]string{
			"error": "Room not found or administrator permission required",
		})
		return
	}

	writeJSON(w, http.StatusOK, map[string]string{
		"message": "Room deleted successfully",
	})
}

// ADD MEMBER
func (h *RoomHandler) AddMember(w http.ResponseWriter, r *http.Request) {
	userID, ok := getUserID(r)
	if !ok {
		writeJSON(w, http.StatusUnauthorized, map[string]string{
			"error": "Invalid user session",
		})
		return
	}

	roomID, err := parseRoomID(r)
	if err != nil || roomID <= 0 {
		writeJSON(w, http.StatusBadRequest, map[string]string{
			"error": "Invalid room ID",
		})
		return
	}

	var input MemberRequest

	if err := json.NewDecoder(r.Body).Decode(&input); err != nil ||
		input.UserID <= 0 {
		writeJSON(w, http.StatusBadRequest, map[string]string{
			"error": "A valid user_id is required",
		})
		return
	}

	var isAdmin bool

	err = h.DB.QueryRow(
		r.Context(),
		`SELECT EXISTS (
			SELECT 1 FROM memberships
			WHERE room_id = $1 AND user_id = $2 AND role = 'admin'
		)`,
		roomID, userID,
	).Scan(&isAdmin)

	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{
			"error": "Could not verify permissions",
		})
		return
	}

	if !isAdmin {
		writeJSON(w, http.StatusForbidden, map[string]string{
			"error": "Only room administrators can add members",
		})
		return
	}

	tag, err := h.DB.Exec(
		r.Context(),
		`INSERT INTO memberships (room_id, user_id, role)
		 SELECT $1, id, 'member' FROM users WHERE id = $2`,
		roomID, input.UserID,
	)

	if err != nil {
		var pgErr *pgconn.PgError

		if errors.As(err, &pgErr) {
			if pgErr.Code == "23505" {
				writeJSON(w, http.StatusConflict, map[string]string{
					"error": "User is already a room member",
				})
				return
			}
			if pgErr.Code == "23503" {
				writeJSON(w, http.StatusNotFound, map[string]string{
					"error": "Room or user not found",
				})
				return
			}
		}

		writeJSON(w, http.StatusInternalServerError, map[string]string{
			"error": "Could not add member",
		})
		return
	}

	writeJSON(w, http.StatusCreated, map[string]string{
		"message": "Member added successfully",
	})

	if tag.RowsAffected() == 0 {
		writeJSON(w, http.StatusNotFound, map[string]string{
			"error": "User not found",
		})
		return
	}
}

// REMOVE MEMBER
func (h *RoomHandler) RemoveMember(w http.ResponseWriter, r *http.Request) {
	userID, ok := getUserID(r)
	if !ok {
		writeJSON(w, http.StatusUnauthorized, map[string]string{
			"error": "Invalid user session",
		})
		return
	}

	roomID, err := parseRoomID(r)
	if err != nil || roomID <= 0 {
		writeJSON(w, http.StatusBadRequest, map[string]string{
			"error": "Invalid room ID",
		})
		return
	}

	targetID, err := strconv.ParseInt(mux.Vars(r)["userId"], 10, 64)
	if err != nil || targetID <= 0 {
		writeJSON(w, http.StatusBadRequest, map[string]string{
			"error": "Invalid user ID",
		})
		return
	}

	tag, err := h.DB.Exec(
		r.Context(),
		`DELETE FROM memberships
		 WHERE room_id = $1
		   AND user_id = $2
		   AND role = 'member'
		   AND EXISTS (
		       SELECT 1 FROM memberships admin
		       WHERE admin.room_id = $1
		         AND admin.user_id = $3
		         AND admin.role = 'admin'
		   )`,
		roomID, targetID, userID,
	)

	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{
			"error": "Member removal failed",
		})
		return
	}

	if tag.RowsAffected() == 0 {
		writeJSON(w, http.StatusForbidden, map[string]string{
			"error": "Member not found, or administrator permission required",
		})
		return
	}

	writeJSON(w, http.StatusOK, map[string]string{
		"message": "Member removed successfully",
	})
}

// Ensure unused imports or errors are caught during compilation.
var _ = pgx.ErrNoRows
