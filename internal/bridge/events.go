package bridge

import (
    "crypto/sha256"
    "encoding/hex"
    "encoding/json"
    "fmt"
    "net/http"
    "regexp"
    "strconv"
    "strings"
    "time"

    "github.com/jackc/pgx/v5"
)

var uuidPattern=regexp.MustCompile("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

func (s *Server) recipients(w http.ResponseWriter,r *http.Request){
    n,after,err:=page(r)
    room,e:=strconv.ParseInt(r.URL.Query().Get("room_id"),10,64)
    if err!=nil||e!=nil||room<=0{fail(w,400);return}
    rows,err:=s.DB.Query(r.Context(),`SELECT m.user_id FROM memberships m JOIN users u ON u.id=m.user_id
        WHERE m.room_id=$1 AND m.user_id>$2 AND u.is_active ORDER BY m.user_id LIMIT $3`,room,after,n+1)
    if err!=nil{fail(w,503);return};defer rows.Close()
    items:=[]int64{}
    for rows.Next(){var id int64;if rows.Scan(&id)!=nil{fail(w,503);return};items=append(items,id)}
    if rows.Err()!=nil{fail(w,503);return}
    var next any
    if len(items)>n{items=items[:n];next=cursor(items[n-1])}
    jsonResponse(w,200,map[string]any{"items":items,"next_cursor":next})
}

func (s *Server) eligibility(w http.ResponseWriter,r *http.Request){
    var in struct{EventID string `json:"event_id"`;RoomID int64 `json:"room_id"`;RecipientID int64 `json:"recipient_id"`}
    if !decode(w,r,&in){return}
    if !uuidPattern.MatchString(in.EventID)||in.RoomID<=0||in.RecipientID<=0{fail(w,400);return}
    // Audience at creation AND the identical, still-active membership. Never trust an unverified email.
    var address *string
    err:=s.DB.QueryRow(r.Context(),`SELECT CASE WHEN u.email_verified THEN u.email ELSE NULL END
        FROM integration_audience a JOIN integration_outbox e ON e.event_id=a.event_id
        JOIN memberships m ON m.id=a.membership_id AND m.user_id=a.user_id AND m.room_id=e.aggregate_id
        JOIN users u ON u.id=a.user_id
        JOIN messages msg ON msg.id=(e.data->>'id')::bigint AND msg.room_id=m.room_id
        WHERE e.event_id=$1::uuid AND e.event_type='message.created' AND e.aggregate_id=$2
          AND a.user_id=$3 AND u.is_active`,in.EventID,in.RoomID,in.RecipientID).Scan(&address)
    if err==pgx.ErrNoRows{jsonResponse(w,200,map[string]any{"allowed":false,"verified_address":nil,"reason":"ineligible"});return}
    if err!=nil{fail(w,503);return}
    jsonResponse(w,200,map[string]any{"allowed":true,"verified_address":address,"reason":"eligible"})
}

func (s *Server) lease(w http.ResponseWriter,r *http.Request){
    var in struct{BatchSize int `json:"batch_size"`};if !decode(w,r,&in){return}
    if in.BatchSize<1||in.BatchSize>100{fail(w,400);return}
    ctx:=r.Context();tx,err:=s.DB.Begin(ctx);if err!=nil{fail(w,503);return};defer tx.Rollback(ctx)
    var id string;var expiry time.Time
    err=tx.QueryRow(ctx,"SELECT gen_random_uuid()::text,clock_timestamp()+interval '30 seconds'").Scan(&id,&expiry)
    if err!=nil{fail(w,503);return}
    rows,err:=tx.Query(ctx,`WITH picked AS (
        SELECT sequence_id FROM integration_outbox WHERE acked_at IS NULL AND (lease_until IS NULL OR lease_until<=clock_timestamp())
        ORDER BY sequence_id LIMIT $1 FOR UPDATE SKIP LOCKED
    ), claimed AS (
        UPDATE integration_outbox o SET lease_id=$2::uuid,lease_until=$3 FROM picked p
        WHERE o.sequence_id=p.sequence_id RETURNING o.*
    ) SELECT jsonb_build_object('event_id',event_id,'schema_version',1,'type',event_type,'occurred_at',occurred_at,
        'aggregate',jsonb_build_object('kind',aggregate_kind,'id',aggregate_id),'data',data)
        FROM claimed ORDER BY sequence_id`,in.BatchSize,id,expiry)
    if err!=nil{fail(w,503);return};defer rows.Close()
    events:=[]json.RawMessage{}
    for rows.Next(){var b []byte;if rows.Scan(&b)!=nil{fail(w,503);return};events=append(events,json.RawMessage(b))}
    if rows.Err()!=nil{fail(w,503);return};rows.Close()
    if tx.Commit(ctx)!=nil{fail(w,503);return}
    jsonResponse(w,200,map[string]any{"lease_id":id,"expires_at":expiry,"events":events})
}

func (s *Server) ack(w http.ResponseWriter,r *http.Request){
    var in struct{LeaseID string `json:"lease_id"`;EventIDs []string `json:"event_ids"`};if !decode(w,r,&in){return}
    if !uuidPattern.MatchString(in.LeaseID)||len(in.EventIDs)<1||len(in.EventIDs)>100{fail(w,400);return}
    seen:=map[string]bool{}
    for i,id:=range in.EventIDs{
        id=strings.ToLower(id);in.EventIDs[i]=id
        if !uuidPattern.MatchString(id)||seen[id]{fail(w,400);return};seen[id]=true
    }
    ctx:=r.Context();tx,err:=s.DB.Begin(ctx);if err!=nil{fail(w,503);return};defer tx.Rollback(ctx)
    // ACKs are retry-safe for an already ACKed event held by the same lease.
    tag,err:=tx.Exec(ctx,`UPDATE integration_outbox SET acked_at=COALESCE(acked_at,clock_timestamp())
        WHERE lease_id=$1::uuid AND event_id::text=ANY($2::text[]) AND (acked_at IS NOT NULL OR lease_until>clock_timestamp())`,in.LeaseID,in.EventIDs)
    if err!=nil{fail(w,503);return}
    if tag.RowsAffected()!=int64(len(in.EventIDs)){fail(w,409);return}
    if tx.Commit(ctx)!=nil{fail(w,503);return}
    w.WriteHeader(http.StatusOK)
}

type snapshotMessage struct {
    ID int64 `json:"id"`
    Room int64 `json:"room_id"`
    Sender int64 `json:"sender_id"`
    Content string `json:"content"`
    Timestamp string `json:"timestamp"`
}

// Match Python json.dumps(ensure_ascii=False, separators=(",",":"), sort_keys=True).
func canonicalString(s string) string{
    var b strings.Builder;b.WriteByte('"')
    for _,r:=range s{
        switch r{
        case '"','\\':b.WriteByte('\\');b.WriteRune(r)
        case '\b':b.WriteString("\\b")
        case '\f':b.WriteString("\\f")
        case '\n':b.WriteString("\\n")
        case '\r':b.WriteString("\\r")
        case '\t':b.WriteString("\\t")
        default:if r<32{fmt.Fprintf(&b,"\\u%04x",r)}else{b.WriteRune(r)}
        }
    }
    b.WriteByte('"');return b.String()
}

func canonicalMessage(m snapshotMessage) string{
    return fmt.Sprintf("{\"content\":%s,\"id\":%d,\"room_id\":%d,\"sender_id\":%d,\"timestamp\":%s}\n",
        canonicalString(m.Content),m.ID,m.Room,m.Sender,canonicalString(m.Timestamp))
}

func canonicalTime(t time.Time) string {
    t=t.UTC()
    if t.Nanosecond()==0{return t.Format("2006-01-02T15:04:05Z")}
    return t.Format("2006-01-02T15:04:05.000000Z")
}

func (s *Server) snapshot(w http.ResponseWriter,r *http.Request){
    if !s.SnapshotEnabled{fail(w,503);return}
    n,after,err:=page(r);if err!=nil{fail(w,400);return}
    // Maintenance only: all core writes must be paused for the entire multi-page import.
    // Recompute manifest on each page; Python rejects any changed manifest.
    rows,err:=s.DB.Query(r.Context(),"SELECT id,room_id,sender_id,content,created_at FROM messages ORDER BY id")
    if err!=nil{fail(w,503);return};defer rows.Close()
    h:=sha256.New();var count int64;items:=[]snapshotMessage{};more:=false
    for rows.Next(){
        var m snapshotMessage;var ts time.Time
        if rows.Scan(&m.ID,&m.Room,&m.Sender,&m.Content,&ts)!=nil{fail(w,503);return}
        m.Timestamp=canonicalTime(ts)
        _,_=h.Write([]byte(canonicalMessage(m)));count++
        if m.ID>after{if len(items)<n{items=append(items,m)}else{more=true}}
    }
    if rows.Err()!=nil{fail(w,503);return}
    digest:=hex.EncodeToString(h.Sum(nil));var next any
    if more{next=cursor(items[len(items)-1].ID)}
    jsonResponse(w,200,map[string]any{"epoch":"maintenance-"+digest,"count":count,"sha256":digest,"items":items,"next_cursor":next})
}
