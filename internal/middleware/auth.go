package middleware

import (
    "context"
    "errors"
    "net/http"
    "strings"

    "chat-system/internal/models"
    "github.com/golang-jwt/jwt/v5"
    "github.com/jackc/pgx/v5/pgxpool"
)

func ParseToken(secret, raw string) (*models.Claims, error) {
    claims := &models.Claims{}
    token, err := jwt.ParseWithClaims(raw, claims, func(token *jwt.Token) (interface{}, error) {
        return []byte(secret), nil
    }, jwt.WithValidMethods([]string{"HS256"}), jwt.WithExpirationRequired(), jwt.WithIssuedAt())
    if err != nil || token == nil || !token.Valid || claims.UserID <= 0 || claims.SessionVersion <= 0 {
        return nil, errors.New("invalid session")
    }
    return claims, nil
}

func Bearer(r *http.Request, secret string) (*models.Claims, error) {
    parts := strings.Fields(r.Header.Get("Authorization"))
    if len(parts) != 2 || !strings.EqualFold(parts[0], "Bearer") || len(parts[1])>8192 {
        return nil, errors.New("invalid authorization")
    }
    return ParseToken(secret, parts[1])
}

func RequireAuth(secret string, db *pgxpool.Pool, next http.Handler) http.Handler {
    return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
        claims, err := Bearer(r,secret)
        if err != nil {
            http.Error(w,"Invalid or expired token",http.StatusUnauthorized)
            return
        }
        var active bool
        err=db.QueryRow(r.Context(), "SELECT EXISTS(SELECT 1 FROM users WHERE id=$1 AND is_active AND session_version=$2)",claims.UserID,claims.SessionVersion).Scan(&active)
        if err != nil { http.Error(w,"Service unavailable",http.StatusServiceUnavailable); return }
        if !active { http.Error(w,"Invalid or expired token",http.StatusUnauthorized); return }
        next.ServeHTTP(w,r.WithContext(context.WithValue(r.Context(),models.UserContextKey,claims)))
    })
}
