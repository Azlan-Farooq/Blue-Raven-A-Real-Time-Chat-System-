package middleware

import (
    "testing"
    "time"
    "strings"
    "chat-system/internal/models"
    "github.com/golang-jwt/jwt/v5"
)

func TestParseToken(t *testing.T){
    secret:=strings.Repeat("s",32)
    claims:=models.Claims{UserID:1,SessionVersion:1,RegisteredClaims:jwt.RegisteredClaims{ExpiresAt:jwt.NewNumericDate(time.Now().Add(time.Minute)),IssuedAt:jwt.NewNumericDate(time.Now())}}
    for _,v:=range []struct{version int64;method jwt.SigningMethod;valid bool}{
        {1,jwt.SigningMethodHS256,true},
        {0,jwt.SigningMethodHS256,false},
        {1,jwt.SigningMethodHS512,false},
    }{
        claims.SessionVersion=v.version
        raw,err:=jwt.NewWithClaims(v.method,claims).SignedString([]byte(secret));if err!=nil{t.Fatal(err)}
        _,err=ParseToken(secret,raw)
        if (err==nil)!=v.valid{t.Fatalf("unexpected validity %v",v)}
    }
}
