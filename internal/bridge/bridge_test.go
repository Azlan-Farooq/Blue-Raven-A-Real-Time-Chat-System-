package bridge

import (
    "net/http"
    "net/http/httptest"
    "strings"
    "testing"
    "time"
)

func TestServiceBoundary(t *testing.T){
    s:=Server{ServiceToken:strings.Repeat("x",32)}
    for _,test:=range []struct{token,path string;status int}{
        {"","/internal/v1/ready",401},
        {"wrong","/internal/v1/authorize",401},
        {s.ServiceToken,"/api/rooms",404},
    }{
        req:=httptest.NewRequest(http.MethodGet,test.path,nil)
        req.Header.Set("X-Service-Token",test.token)
        w:=httptest.NewRecorder();s.Handler().ServeHTTP(w,req)
        if w.Code!=test.status{t.Fatalf("%s got %d want %d",test.path,w.Code,test.status)}
    }
}
func TestCanonicalSnapshot(t *testing.T){
    m:=snapshotMessage{ID:1,Room:2,Sender:3,Content:"Hi <&>\n\u2028 \" \\ 世界",Timestamp:canonicalTime(time.Date(2026,1,2,3,4,5,120000000,time.UTC))}
    want:="{\"content\":\"Hi <&>\\n\u2028 \\\" \\\\ 世界\",\"id\":1,\"room_id\":2,\"sender_id\":3,\"timestamp\":\"2026-01-02T03:04:05.120000Z\"}\n"
    if got:=canonicalMessage(m);got!=want{t.Fatalf("got %q want %q",got,want)}
}
