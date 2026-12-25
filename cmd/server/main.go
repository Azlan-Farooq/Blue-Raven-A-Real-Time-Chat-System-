package main

import (
	"log"
	"net/http"
	"os"

	"chat-system/internal/database"
	"chat-system/internal/handlers"
	"chat-system/internal/middleware"

	"github.com/gorilla/mux"
	"github.com/joho/godotenv"
)

func main() {
	if err := godotenv.Load(); err != nil {
		log.Println("No .env file found; using system environment")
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

	authHandler := &handlers.AuthHandler{
		DB:        db,
		JWTSecret: jwtSecret,
	}

	router := mux.NewRouter()

	router.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
		w.Write([]byte("Chat System API is running"))
	}).Methods("GET")

	api := router.PathPrefix("/api").Subrouter()

	api.HandleFunc("/register", authHandler.Register).Methods("POST")
	api.HandleFunc("/login", authHandler.Login).Methods("POST")

	// Protected test endpoint
	api.Handle("/profile", middleware.RequireAuth(
		jwtSecret,
		http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			claims := r.Context().Value(middleware.UserContextKey)

			w.Header().Set("Content-Type", "application/json")
			w.Write([]byte(`{"message":"Authenticated successfully"}`))
			_ = claims
		}),
	)).Methods("GET")

	port := os.Getenv("APP_PORT")
	if port == "" {
		port = "8080"
	}

	log.Printf("Server starting on port %s", port)

	if err := http.ListenAndServe(":"+port, router); err != nil {
		log.Fatal(err)
	}
}
