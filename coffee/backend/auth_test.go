package main

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestNormalizeEmail(t *testing.T) {
	got, ok := normalizeEmail("  EXAMPLE@Example.Test ")
	if !ok || got != "example@example.test" { t.Fatalf("got %q %v", got, ok) }
	for _, v := range []string{"a", "Alice <a@example.test>", "a@b@c", "a b@example.test"} {
		if _, ok := normalizeEmail(v); ok { t.Fatalf("accepted %q", v) }
	}
}

func TestOriginAndCookie(t *testing.T) {
	a := &authAPI{origin:"http://127.0.0.1:8082"}
	for _, tc := range []struct{ origin string; want int }{
		{"", 403}, {"http://evil.test", 403}, {a.origin, 204},
	} {
		w := httptest.NewRecorder()
		r := httptest.NewRequest("POST", "/api/logout", nil)
		if tc.origin != "" { r.Header.Set("Origin",tc.origin) }
		a.protect(func(w http.ResponseWriter,r *http.Request){ w.WriteHeader(204) },false)(w,r)
		if w.Code != tc.want { t.Fatalf("got %d, want %d",w.Code,tc.want) }
	}
	c := a.cookie("token", 60)
	if !c.HttpOnly || c.SameSite != http.SameSiteLaxMode || c.Secure || c.Path != "/" {
		t.Fatal("invalid local cookie attributes")
	}
	a.secure = true
	if !a.cookie("token",60).Secure { t.Fatal("HTTPS requires Secure") }
}

func TestCredentialBounds(t *testing.T) {
	for _, raw := range []string{
		`{"email":"a@example.test","password":"short"}`,
		`{"email":"a@example.test","password":"valid-password","extra":"bad"}`,
		`{"email":"a@example.test","password":"`+strings.Repeat("x",73)+`"}`,
		`{"email":"a@example.test","password":"valid-password"} {}`,
	} {
		w := httptest.NewRecorder()
		r := httptest.NewRequest("POST","/api/login",strings.NewReader(raw))
		r.Header.Set("Content-Type","application/json")
		if _,ok := readCredentials(w,r); ok || w.Code != 400 { t.Fatalf("accepted %q",raw) }
	}
}

func TestLimiter(t *testing.T) {
	var limit attemptLimiter
	now := time.Now()
	for i:=0;i<10;i++ { if !limit.allow("127.0.0.1",now) { t.Fatal("premature limit") } }
	if limit.allow("127.0.0.1",now) { t.Fatal("no per-IP limit") }
	if !limit.allow("127.0.0.1",now.Add(time.Minute)) { t.Fatal("limit did not reset") }
}
