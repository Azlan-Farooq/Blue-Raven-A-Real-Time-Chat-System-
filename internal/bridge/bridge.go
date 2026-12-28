// Package bridge implements the private, service-authenticated Phase 2 contract.
package bridge

import (
    "context"
    "crypto/subtle"
    "crypto/sha256"
    "encoding/base64"
    "encoding/json"
    "errors"
    "io"
    "net/http"
    "regexp"
    "strconv"
    "strings"
    "time"

    "chat-system/internal/middleware"
    "chat-system/internal/models"
    "github.com/gorilla/mux"
    "github.com/jackc/pgx/v5"
    "github.com/jackc/pgx/v5/pgxpool"
)

type Server struct {
    DB *pgxpool.Pool
    JWTSecret, ServiceToken string
    SnapshotEnabled bool
}

type queryer interface {
    QueryRow(context.Context,string,...any) pgx.Row
}

type actor struct {
    ID, Version int64
    Admin bool
    Expires time.Time
}

func jsonResponse(w http.ResponseWriter, code int, value any) {
    w.Header().Set("Content-Type","application/json")
    w.Header().Set("Cache-Control","no-store")
    w.WriteHeader(code)
    _=json.NewEncoder(w).Encode(value)
}

func fail(w http.ResponseWriter, code int) {
    jsonResponse(w,code,map[string]string{"error":http.StatusText(code)})
}

func decode(w http.ResponseWriter,r *http.Request,v any) bool {
    d:=json.NewDecoder(http.MaxBytesReader(w,r.Body,65536))
    d.DisallowUnknownFields()
    if d.Decode(v)!=nil || d.Decode(new(any))!=io.EOF { fail(w,400); return false }
    return true
}

func (s *Server) Handler() http.Handler {
    r:=mux.NewRouter()
    r.HandleFunc("/internal/v1/ready",s.ready).Methods("GET")
    r.HandleFunc("/internal/v1/authorize",s.authorize).Methods("POST")
    r.HandleFunc("/internal/v1/admin/users",s.users).Methods("GET")
    r.HandleFunc("/internal/v1/admin/users/{id}",s.update).Methods("PATCH")
    r.HandleFunc("/internal/v1/notifications/recipients",s.recipients).Methods("GET")
    r.HandleFunc("/internal/v1/notifications/eligibility",s.eligibility).Methods("POST")
    r.HandleFunc("/internal/v1/events/lease",s.lease).Methods("POST")
    r.HandleFunc("/internal/v1/events/ack",s.ack).Methods("POST")
    r.HandleFunc("/internal/v1/snapshot/messages",s.snapshot).Methods("GET")
    return http.HandlerFunc(func(w http.ResponseWriter,req *http.Request){
        given:=sha256.Sum256([]byte(req.Header.Get("X-Service-Token")))
        want:=sha256.Sum256([]byte(s.ServiceToken))
        if len(s.ServiceToken)<32 || subtle.ConstantTimeCompare(given[:],want[:])!=1 {fail(w,401);return}
        ctx,cancel:=context.WithTimeout(req.Context(),8*time.Second);defer cancel()
        r.ServeHTTP(w,req.WithContext(ctx))
    })
}

func (s *Server) ready(w http.ResponseWriter,r *http.Request) {
    var ready bool
    err:=s.DB.QueryRow(r.Context(),`SELECT to_regclass('integration_outbox') IS NOT NULL
        AND to_regclass('integration_admin_audit') IS NOT NULL AND to_regclass('integration_audience') IS NOT NULL`).Scan(&ready)
    if err!=nil || !ready {fail(w,503);return}
    jsonResponse(w,200,map[string]bool{"ready":true})
}

func (s *Server) claims(w http.ResponseWriter,r *http.Request) *models.Claims {
    c,err:=middleware.Bearer(r,s.JWTSecret)
    if err!=nil {fail(w,401);return nil}
    return c
}

func loadActor(ctx context.Context,q queryer,c *models.Claims,lock bool)(actor,error) {
    a:=actor{ID:c.UserID,Expires:c.ExpiresAt.Time}
    stmt:="SELECT authz_version,system_admin FROM users WHERE id=$1 AND is_active AND session_version=$2"
    if lock {stmt+=" FOR UPDATE"}
    err:=q.QueryRow(ctx,stmt,c.UserID,c.SessionVersion).Scan(&a.Version,&a.Admin)
    return a,err
}

func actorError(w http.ResponseWriter,err error){
    if errors.Is(err,pgx.ErrNoRows){fail(w,401)}else{fail(w,503)}
}

func (s *Server) authorize(w http.ResponseWriter,r *http.Request){
    var in struct{Action string `json:"action"`;RoomID *int64 `json:"room_id"`}
    if !decode(w,r,&in){return}
    c:=s.claims(w,r);if c==nil{return}
    tx,err:=s.DB.BeginTx(r.Context(),pgx.TxOptions{IsoLevel:pgx.RepeatableRead,AccessMode:pgx.ReadOnly})
    if err!=nil{fail(w,503);return};defer tx.Rollback(r.Context())
    a,err:=loadActor(r.Context(),tx,c,false);if err!=nil{actorError(w,err);return}
    role:="member"
    if a.Admin{role="system_admin"}
    switch in.Action{
    case "room.history.read","room.search","room.export":
        if in.RoomID==nil || *in.RoomID<=0{fail(w,400);return}
        var roomRole string
        err=tx.QueryRow(r.Context(),"SELECT role FROM memberships WHERE room_id=$1 AND user_id=$2",*in.RoomID,a.ID).Scan(&roomRole)
        if errors.Is(err,pgx.ErrNoRows){fail(w,404);return}
        if err!=nil{fail(w,503);return}
        if roomRole=="admin" && !a.Admin{role="room_admin"}
    case "system.users.read","system.users.update","system.stats.read":
        if in.RoomID!=nil{fail(w,400);return}
        if !a.Admin{fail(w,403);return}
    case "self.notifications.read","self.notifications.write":
        if in.RoomID!=nil{fail(w,400);return}
    default:fail(w,403);return
    }
    until:=time.Now().UTC().Add(10*time.Second)
    if a.Expires.Before(until){until=a.Expires}
    if err=tx.Commit(r.Context());err!=nil{fail(w,503);return}
    jsonResponse(w,200,map[string]any{"subject_id":a.ID,"allowed":true,"role":role,"authz_version":a.Version,"valid_until":until,"reason_code":"allowed"})
}

func page(r *http.Request)(int,int64,error){
    n:=100
    var err error
    if v:=r.URL.Query().Get("limit");v!=""{n,err=strconv.Atoi(v);if err!=nil||n<1||n>100{return 0,0,errors.New("invalid limit")}}
    var after int64
    if v:=r.URL.Query().Get("cursor");v!=""{
        b,e:=base64.RawURLEncoding.DecodeString(v);if e!=nil{return 0,0,e}
        after,e=strconv.ParseInt(string(b),10,64);if e!=nil||after<1{return 0,0,errors.New("invalid cursor")}
    }
    return n,after,nil
}

func cursor(id int64) string{return base64.RawURLEncoding.EncodeToString([]byte(strconv.FormatInt(id,10)))}

type user struct {ID int64 `json:"id"`;Username string `json:"username"`;Active bool `json:"active"`;CreatedAt time.Time `json:"created_at"`}
func scanUser(row interface{Scan(...any)error})(user,error){
    var u user;err:=row.Scan(&u.ID,&u.Username,&u.Active,&u.CreatedAt);return u,err
}

func (s *Server) users(w http.ResponseWriter,r *http.Request){
    n,after,err:=page(r);if err!=nil{fail(w,400);return}
    c:=s.claims(w,r);if c==nil{return}
    tx,err:=s.DB.BeginTx(r.Context(),pgx.TxOptions{IsoLevel:pgx.RepeatableRead,AccessMode:pgx.ReadOnly})
    if err!=nil{fail(w,503);return};defer tx.Rollback(r.Context())
    a,err:=loadActor(r.Context(),tx,c,false);if err!=nil{actorError(w,err);return}
    if !a.Admin{fail(w,403);return}
    var active int64
    if err=tx.QueryRow(r.Context(),"SELECT count(*) FROM users WHERE is_active").Scan(&active);err!=nil{fail(w,503);return}
    rows,err:=tx.Query(r.Context(),"SELECT id,username,is_active,created_at FROM users WHERE id>$1 ORDER BY id LIMIT $2",after,n+1)
    if err!=nil{fail(w,503);return};defer rows.Close()
    items:=[]user{}
    for rows.Next(){u,e:=scanUser(rows);if e!=nil{fail(w,503);return};items=append(items,u)}
    if rows.Err()!=nil{fail(w,503);return}
    rows.Close()
    var next any
    if len(items)>n{items=items[:n];next=cursor(items[n-1].ID)}
    if tx.Commit(r.Context())!=nil{fail(w,503);return}
    jsonResponse(w,200,map[string]any{"items":items,"next_cursor":next,"active_count":active})
}

var keyPattern=regexp.MustCompile("^[A-Za-z0-9._-]{16,128}$")

func (s *Server) update(w http.ResponseWriter,r *http.Request){
    target,err:=strconv.ParseInt(mux.Vars(r)["id"],10,64)
    key,requestID:=r.Header.Get("Idempotency-Key"),r.Header.Get("X-Request-ID")
    if err!=nil||target<=0||!keyPattern.MatchString(key)||len(requestID)<1||len(requestID)>128{fail(w,400);return}
    var in struct{Active *bool `json:"active"`};if !decode(w,r,&in){return};if in.Active==nil{fail(w,400);return}
    c:=s.claims(w,r);if c==nil{return}
    ctx:=r.Context()
    tx,err:=s.DB.Begin(ctx);if err!=nil{fail(w,503);return};defer tx.Rollback(ctx)
    // Serialize admin mutations, including last-admin checks and idempotency.
    if _,err=tx.Exec(ctx,"SELECT pg_advisory_xact_lock(31821,2)");err!=nil{fail(w,503);return}
    a,err:=loadActor(ctx,tx,c,true);if err!=nil{actorError(w,err);return}
    if !a.Admin{fail(w,403);return}
    var oldTarget int64;var oldActive bool;var response []byte
    err=tx.QueryRow(ctx,"SELECT target_id,active,response FROM integration_admin_audit WHERE actor_id=$1 AND idempotency_key=$2",a.ID,key).Scan(&oldTarget,&oldActive,&response)
    if err==nil{
        if oldTarget!=target||oldActive!=*in.Active{fail(w,409);return}
        if tx.Commit(ctx)!=nil{fail(w,503);return}
        jsonResponse(w,200,json.RawMessage(response));return
    }
    if !errors.Is(err,pgx.ErrNoRows){fail(w,503);return}
    if target==a.ID && !*in.Active{fail(w,409);return}
    var admin,active bool
    err=tx.QueryRow(ctx,"SELECT system_admin,is_active FROM users WHERE id=$1 FOR UPDATE",target).Scan(&admin,&active)
    if errors.Is(err,pgx.ErrNoRows){fail(w,404);return};if err!=nil{fail(w,503);return}
    if admin&&active&&!*in.Active{
        var total int
        if tx.QueryRow(ctx,"SELECT count(*) FROM users WHERE system_admin AND is_active").Scan(&total)!=nil{fail(w,503);return}
        if total<=1{fail(w,409);return}
    }
    u,err:=scanUser(tx.QueryRow(ctx,"UPDATE users SET is_active=$2,updated_at=now() WHERE id=$1 RETURNING id,username,is_active,created_at",target,*in.Active))
    if err!=nil{fail(w,503);return}
    response,err=json.Marshal(u);if err!=nil{fail(w,503);return}
    _,err=tx.Exec(ctx,"INSERT INTO integration_admin_audit(actor_id,idempotency_key,target_id,active,request_id,response) VALUES($1,$2,$3,$4,$5,$6::jsonb)",a.ID,key,target,*in.Active,requestID,string(response))
    if err!=nil||tx.Commit(ctx)!=nil{fail(w,503);return}
    jsonResponse(w,200,u)
}
