package main

import (
	"log"
	"net/http"
	"os"
	"time"
	"chat-system/internal/bridge"

	"chat-system/internal/database"
	"chat-system/internal/handlers"
	"chat-system/internal/middleware"
	"chat-system/internal/models"

	chatws "chat-system/internal/websocket"
	"github.com/gorilla/mux"
	"github.com/joho/godotenv"
)

func main() {
	if err := godotenv.Load(); err != nil {
		log.Println("No .env file found")
	}

	jwtSecret := os.Getenv("JWT_SECRET")
	if len(jwtSecret) < 32 {
		log.Fatal("JWT_SECRET must contain at least 32 characters")
	}

	db, err := database.Connect()
	if err != nil {
		log.Fatal(err)
	}
	defer db.Close()

	log.Println("PostgreSQL connected successfully!")
    serviceToken := os.Getenv("GO_SERVICE_TOKEN")
    if len(serviceToken)<32 || serviceToken==jwtSecret { log.Fatal("GO_SERVICE_TOKEN must be independent and at least 32 characters") }
    privateAddr:=os.Getenv("GO_INTERNAL_ADDR")
    if privateAddr=="" {privateAddr="127.0.0.1:8081"}
    private:=&http.Server{Addr:privateAddr,Handler:(&bridge.Server{DB:db,JWTSecret:jwtSecret,ServiceToken:serviceToken,SnapshotEnabled:os.Getenv("GO_SNAPSHOT_ENABLED")=="true"}).Handler(),
        ReadHeaderTimeout:5*time.Second,ReadTimeout:12*time.Second,WriteTimeout:15*time.Second,IdleTimeout:30*time.Second}
    go func(){log.Fatal(private.ListenAndServe())}()


	authHandler := &handlers.AuthHandler{
		DB:        db,
		JWTSecret: jwtSecret,
	}

	roomHandler := &handlers.RoomHandler{
		DB: db,
	}

	hub := chatws.NewHub()

	wsHandler := &handlers.WebSocketHandler{
		DB:        db,
		Hub:       hub,
		JWTSecret: jwtSecret,
	}

	router := mux.NewRouter()

	router.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte("Chat System API is running"))
	}).Methods("GET")

	api := router.PathPrefix("/api").Subrouter()

	// Public authentication endpoints
	api.HandleFunc("/register", authHandler.Register).Methods("POST")
	api.HandleFunc("/login", authHandler.Login).Methods("POST")

	// Protected profile endpoint
	api.Handle("/profile", middleware.RequireAuth(
		jwtSecret, db,
		http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			claims := r.Context().Value(models.UserContextKey)

			w.Header().Set("Content-Type", "application/json")
			w.Write([]byte(`{"message":"Authenticated successfully"}`))
			_ = claims
		}),
	)).Methods("GET")

	// Protected room endpoints
	api.Handle("/rooms", middleware.RequireAuth(
		jwtSecret, db, http.HandlerFunc(roomHandler.CreateRoom),
	)).Methods("POST")

	api.Handle("/rooms", middleware.RequireAuth(
		jwtSecret, db, http.HandlerFunc(roomHandler.ListRooms),
	)).Methods("GET")

	api.Handle("/rooms/{id}", middleware.RequireAuth(
		jwtSecret, db, http.HandlerFunc(roomHandler.UpdateRoom),
	)).Methods("PUT")

	api.Handle("/rooms/{id}", middleware.RequireAuth(
		jwtSecret, db, http.HandlerFunc(roomHandler.DeleteRoom),
	)).Methods("DELETE")

	api.Handle("/rooms/{id}/members", middleware.RequireAuth(
		jwtSecret, db, http.HandlerFunc(roomHandler.AddMember),
	)).Methods("POST")

	api.Handle("/rooms/{id}/members/{userId}", middleware.RequireAuth(
		jwtSecret, db, http.HandlerFunc(roomHandler.RemoveMember),
	)).Methods("DELETE")

	router.HandleFunc("/ws", wsHandler.ServeWS).Methods("GET")

	port := os.Getenv("APP_PORT")
	if port == "" {
		port = "8080"
	}

	log.Printf("Server starting on port %s", port)

	public := &http.Server{Addr: ":"+port, Handler:router, ReadHeaderTimeout:5*time.Second, IdleTimeout:60*time.Second}
	if err := public.ListenAndServe(); err != nil {
		log.Fatal(err)
	}
}
