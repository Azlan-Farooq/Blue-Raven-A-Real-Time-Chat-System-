// Implement Registeration and Login
package handlers

import (
	"encoding/json"
	"errors"
	"net/http"
	"net/mail"
	"strings"
	"time"

	"chat-system/internal/models"

	"github.com/golang-jwt/jwt/v5"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgxpool"
	"golang.org/x/crypto/bcrypt"
)

type AuthHandler struct {
	DB        *pgxpool.Pool
	JWTSecret string
}

type AuthRequest struct {
	Username string `json:"username"`
	Email    string `json:"email"`
	Password string `json:"password"`
}

type AuthResponse struct {
	Message string      `json:"message"`
	User    models.User `json:"user"`
	Token   string      `json:"token,omitempty"`
}

type Claims struct {
	UserID   int64  `json:"user_id"`
	Username string `json:"username"`
	jwt.RegisteredClaims
}

func writeJSON(w http.ResponseWriter, status int, data interface{}) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(data)
}

// REGISTER
func (h *AuthHandler) Register(w http.ResponseWriter, r *http.Request) {
	var input AuthRequest

	if err := json.NewDecoder(r.Body).Decode(&input); err != nil {
		writeJSON(w, http.StatusBadRequest,
			map[string]string{"error": "Invalid JSON"})
		return
	}

	input.Username = strings.TrimSpace(input.Username)
	input.Email = strings.TrimSpace(input.Email)

	if len(input.Username) < 3 || len(input.Username) > 50 {
		writeJSON(w, http.StatusBadRequest,
			map[string]string{"error": "Username must be 3-50 characters"})
		return
	}

	if _, err := mail.ParseAddress(input.Email); err != nil {
		writeJSON(w, http.StatusBadRequest,
			map[string]string{"error": "Invalid email address"})
		return
	}

	if len(input.Password) < 8 {
		writeJSON(w, http.StatusBadRequest,
			map[string]string{"error": "Password must be at least 8 characters"})
		return
	}

	passwordHash, err := bcrypt.GenerateFromPassword(
		[]byte(input.Password),
		bcrypt.DefaultCost,
	)

	if err != nil {
		writeJSON(w, http.StatusInternalServerError,
			map[string]string{"error": "Password processing failed"})
		return
	}

	var user models.User

	err = h.DB.QueryRow(
		r.Context(),
		`INSERT INTO users (username, email, password_hash)
		 VALUES ($1, $2, $3)
		 RETURNING id, username, email, created_at`,
		input.Username,
		input.Email,
		string(passwordHash),
	).Scan(
		&user.ID,
		&user.Username,
		&user.Email,
		&user.CreatedAt,
	)

	if err != nil {
		var pgErr *pgconn.PgError

		if errors.As(err, &pgErr) && pgErr.Code == "23505" {
			writeJSON(w, http.StatusConflict,
				map[string]string{"error": "Username or email already exists"})
			return
		}

		writeJSON(w, http.StatusInternalServerError,
			map[string]string{"error": "Registration failed"})
		return
	}

	writeJSON(w, http.StatusCreated, AuthResponse{
		Message: "Registration successful",
		User:    user,
	})
}

// LOGIN
func (h *AuthHandler) Login(w http.ResponseWriter, r *http.Request) {
	var input AuthRequest

	if err := json.NewDecoder(r.Body).Decode(&input); err != nil {
		writeJSON(w, http.StatusBadRequest,
			map[string]string{"error": "Invalid JSON"})
		return
	}

	login := strings.TrimSpace(input.Username)
	if login == "" {
		login = strings.TrimSpace(input.Email)
	}

	if login == "" || input.Password == "" {
		writeJSON(w, http.StatusBadRequest,
			map[string]string{"error": "Username/email and password required"})
		return
	}

	var user models.User
	var passwordHash string
	var sessionVersion int64

	err := h.DB.QueryRow(
		r.Context(),
		`SELECT id, username, email, password_hash, created_at, session_version
		 FROM users
		 WHERE is_active AND (LOWER(username) = LOWER($1) OR LOWER(email) = LOWER($1))`,
		login,
	).Scan(
		&user.ID,
		&user.Username,
		&user.Email,
		&passwordHash,
		&user.CreatedAt,
		&sessionVersion,
	)

	if err != nil {
		if errors.Is(err, pgx.ErrNoRows) {
			writeJSON(w, http.StatusUnauthorized,
				map[string]string{"error": "Invalid credentials"})
			return
		}

		writeJSON(w, http.StatusInternalServerError,
			map[string]string{"error": "Login failed"})
		return
	}

	if err := bcrypt.CompareHashAndPassword(
		[]byte(passwordHash),
		[]byte(input.Password),
	); err != nil {
		writeJSON(w, http.StatusUnauthorized,
			map[string]string{"error": "Invalid credentials"})
		return
	}

	claims := models.Claims{
		UserID:   user.ID,
		Username: user.Username,
		SessionVersion: sessionVersion,
		RegisteredClaims: jwt.RegisteredClaims{
			ExpiresAt: jwt.NewNumericDate(time.Now().Add(24 * time.Hour)),
			IssuedAt:  jwt.NewNumericDate(time.Now()),
			Subject:   "user-authentication",
		},
	}

	token := jwt.NewWithClaims(jwt.SigningMethodHS256, claims)

	tokenString, err := token.SignedString([]byte(h.JWTSecret))
	if err != nil {
		writeJSON(w, http.StatusInternalServerError,
			map[string]string{"error": "Token generation failed"})
		return
	}

    // Linearize successful login with account status and the durable event.
    tx, err := h.DB.Begin(r.Context())
    if err != nil { writeJSON(w, 503, map[string]string{"error":"Login unavailable"}); return }
    defer tx.Rollback(r.Context())
    var current int64
    err=tx.QueryRow(r.Context(), "SELECT session_version FROM users WHERE id=$1 AND is_active FOR UPDATE",user.ID).Scan(&current)
    if errors.Is(err,pgx.ErrNoRows) || (err==nil && current!=sessionVersion) {
        writeJSON(w,401,map[string]string{"error":"Invalid credentials"}); return
    }
    if err!=nil { writeJSON(w,503,map[string]string{"error":"Login unavailable"}); return }
    _,err=tx.Exec(r.Context(), `INSERT INTO integration_outbox(event_type,aggregate_kind,aggregate_id,data)
        VALUES('user.login','user',$1,jsonb_build_object('user_id',$1::bigint,'occurred_at',clock_timestamp()))`,user.ID)
    if err!=nil || tx.Commit(r.Context())!=nil { writeJSON(w,503,map[string]string{"error":"Login unavailable"}); return }

	writeJSON(w, http.StatusOK, AuthResponse{
		Message: "Login successful",
		User:    user,
		Token:   tokenString,
	})
}
