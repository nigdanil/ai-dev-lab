package main

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"mime"
	"net"
	"net/http"
	"net/mail"
	"net/url"
	"strings"
	"sync"
	"time"

	"github.com/jackc/pgx/v5/pgconn"
	"golang.org/x/crypto/bcrypt"
)

const (
	sessionCookie = "coffee_session"
	sessionTTL = 12 * time.Hour
)

var errUnauthorized = errors.New("unauthorized")

type user struct {
	ID int64 `json:"id"`
	Email string `json:"email"`
}

type credentials struct {
	Email string `json:"email"`
	Password string `json:"password"`
}

// Fixed-window limit, shared by register and login. The map is bounded and
// reset each minute; client-supplied forwarding headers are never trusted.
type attemptLimiter struct {
	mu sync.Mutex
	window time.Time
	total int
	counts map[string]int
}

func (l *attemptLimiter) allow(ip string, now time.Time) bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.counts == nil || !now.Before(l.window.Add(time.Minute)) {
		l.window = now
		l.total = 0
		l.counts = make(map[string]int)
	}
	if l.total >= 100 || l.counts[ip] >= 10 {
		return false
	}
	l.total++
	l.counts[ip]++
	return true
}

type authAPI struct {
	db *sql.DB
	origin string
	secure bool
	dummyHash []byte
	limit attemptLimiter
	hashSlots chan struct{}
}

func newAuth(db *sql.DB, origin string) (*authAPI, error) {
	u, err := url.Parse(origin)
	if err != nil || u.Host == "" || u.User != nil || u.Path != "" ||
		u.RawQuery != "" || u.Fragment != "" ||
		(u.Scheme != "https" && u.Scheme != "http") {
		return nil, errors.New("invalid public origin")
	}
	if u.Scheme == "http" && u.Hostname() != "127.0.0.1" && u.Hostname() != "localhost" && u.Hostname() != "::1" {
		return nil, errors.New("HTTP origin must be loopback")
	}
	dummy, err := bcrypt.GenerateFromPassword([]byte("coffee-dummy-not-an-account"), bcrypt.DefaultCost)
	if err != nil {
		return nil, err
	}
	return &authAPI{db: db, origin: origin, secure: u.Scheme == "https",
		dummyHash: dummy, hashSlots: make(chan struct{}, 4)}, nil
}

func jsonResponse(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(value)
}

func apiError(w http.ResponseWriter, status int, message string) {
	jsonResponse(w, status, map[string]string{"error": message})
}

func normalizeEmail(raw string) (string, bool) {
	email := strings.ToLower(strings.TrimSpace(raw))
	if len(email) == 0 || len(email) > 254 {
		return "", false
	}
	for _, c := range email {
		if c < 33 || c > 126 {
			return "", false
		}
	}
	a, err := mail.ParseAddress(email)
	if err != nil || a.Name != "" || a.Address != email || strings.Count(email, "@") != 1 {
		return "", false
	}
	return email, true
}

func readCredentials(w http.ResponseWriter, r *http.Request) (credentials, bool) {
	var c credentials
	mediaType, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || mediaType != "application/json" {
		apiError(w, 415, "expected application/json")
		return c, false
	}
	r.Body = http.MaxBytesReader(w, r.Body, 4096)
	decoder := json.NewDecoder(r.Body)
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&c); err != nil {
		apiError(w, 400, "invalid JSON")
		return c, false
	}
	if err := decoder.Decode(new(any)); err != io.EOF {
		apiError(w, 400, "invalid JSON")
		return c, false
	}
	email, ok := normalizeEmail(c.Email)
	if !ok || len(c.Password) < 12 || len(c.Password) > 72 {
		apiError(w, 400, "valid email and 12–72 byte password required")
		return c, false
	}
	c.Email = email
	return c, true
}

func (a *authAPI) sameOrigin(r *http.Request) bool {
	origins := r.Header.Values("Origin")
	return len(origins) == 1 && origins[0] == a.origin
}

func (a *authAPI) protect(next http.HandlerFunc, limit bool) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		if !a.sameOrigin(r) {
			apiError(w, 403, "invalid origin")
			return
		}
		ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
		defer cancel()
		if limit {
			ip, _, err := net.SplitHostPort(r.RemoteAddr)
			if err != nil {
				ip = "unknown"
			}
			if !a.limit.allow(ip, time.Now()) {
				w.Header().Set("Retry-After", "60")
				apiError(w, 429, "too many attempts")
				return
			}
			select {
			case a.hashSlots <- struct{}{}:
				defer func(){ <-a.hashSlots }()
			default:
				w.Header().Set("Retry-After", "5")
				apiError(w, 429, "try again shortly")
				return
			}
		}
		next(w, r.WithContext(ctx))
	}
}

func sessionDigest(r *http.Request) ([]byte, bool) {
	c, err := r.Cookie(sessionCookie)
	if err != nil {
		return nil, false
	}
	raw, err := base64.RawURLEncoding.DecodeString(c.Value)
	if err != nil || len(raw) != 32 {
		return nil, false
	}
	digest := sha256.Sum256(raw)
	return digest[:], true
}

func (a *authAPI) cookie(value string, maxAge int) *http.Cookie {
	c := &http.Cookie{Name: sessionCookie, Value: value, Path: "/", HttpOnly: true,
		SameSite: http.SameSiteLaxMode, Secure: a.secure, MaxAge: maxAge}
	if maxAge < 0 {
		c.Expires = time.Unix(1, 0).UTC()
	}
	return c
}

func (a *authAPI) issueSession(ctx context.Context, tx *sql.Tx, r *http.Request, userID int64) (string, error) {
	raw := make([]byte, 32)
	if _, err := rand.Read(raw); err != nil {
		return "", err
	}
	digest := sha256.Sum256(raw)
	if old, ok := sessionDigest(r); ok {
		if _, err := tx.ExecContext(ctx, "DELETE FROM sessions WHERE token_hash=$1", old); err != nil {
			return "", err
		}
	}
	if _, err := tx.ExecContext(ctx, "DELETE FROM sessions WHERE expires_at <= now()"); err != nil {
		return "", err
	}
	if _, err := tx.ExecContext(ctx, "INSERT INTO sessions(token_hash,user_id,expires_at) VALUES($1,$2,$3)",
		digest[:], userID, time.Now().Add(sessionTTL)); err != nil {
		return "", err
	}
	return base64.RawURLEncoding.EncodeToString(raw), nil
}

func (a *authAPI) register(w http.ResponseWriter, r *http.Request) {
	c, ok := readCredentials(w, r)
	if !ok { return }
	hash, err := bcrypt.GenerateFromPassword([]byte(c.Password), bcrypt.DefaultCost)
	if err != nil { apiError(w, 500, "registration failed"); return }
	ctx := r.Context()
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil { apiError(w, 503, "service unavailable"); return }
	defer tx.Rollback()
	u := user{Email: c.Email}
	err = tx.QueryRowContext(ctx, "INSERT INTO users(email,password_hash) VALUES($1,$2) RETURNING id",
		c.Email, string(hash)).Scan(&u.ID)
	if err != nil {
		var pgErr *pgconn.PgError
		if errors.As(err, &pgErr) && pgErr.Code == "23505" {
			apiError(w, 409, "email already registered")
		} else {
			apiError(w, 503, "service unavailable")
		}
		return
	}
	token, err := a.issueSession(ctx, tx, r, u.ID)
	if err != nil { apiError(w, 503, "service unavailable"); return }
	if err := tx.Commit(); err != nil { apiError(w, 503, "service unavailable"); return }
	http.SetCookie(w, a.cookie(token, int(sessionTTL.Seconds())))
	jsonResponse(w, 201, u)
}

func (a *authAPI) login(w http.ResponseWriter, r *http.Request) {
	c, ok := readCredentials(w, r)
	if !ok { return }
	ctx := r.Context()
	var u user
	var hash string
	err := a.db.QueryRowContext(ctx, "SELECT id,email,password_hash FROM users WHERE email=$1", c.Email).Scan(&u.ID,&u.Email,&hash)
	if errors.Is(err, sql.ErrNoRows) {
		_ = bcrypt.CompareHashAndPassword(a.dummyHash, []byte(c.Password))
		apiError(w, 401, "invalid email or password")
		return
	}
	if err != nil { apiError(w, 503, "service unavailable"); return }
	if bcrypt.CompareHashAndPassword([]byte(hash), []byte(c.Password)) != nil {
		apiError(w, 401, "invalid email or password")
		return
	}
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil { apiError(w, 503, "service unavailable"); return }
	defer tx.Rollback()
	token, err := a.issueSession(ctx, tx, r, u.ID)
	if err != nil { apiError(w, 503, "service unavailable"); return }
	if err := tx.Commit(); err != nil { apiError(w, 503, "service unavailable"); return }
	http.SetCookie(w, a.cookie(token, int(sessionTTL.Seconds())))
	jsonResponse(w, 200, u)
}

func (a *authAPI) currentUser(r *http.Request) (user, error) {
	var u user
	digest, ok := sessionDigest(r)
	if !ok { return u, errUnauthorized }
	ctx, cancel := context.WithTimeout(r.Context(), 3*time.Second)
	defer cancel()
	err := a.db.QueryRowContext(ctx, "SELECT u.id,u.email FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=$1 AND s.expires_at>now()",digest).Scan(&u.ID,&u.Email)
	if errors.Is(err, sql.ErrNoRows) { return u, errUnauthorized }
	return u, err
}

func (a *authAPI) me(w http.ResponseWriter, r *http.Request) {
	u, err := a.currentUser(r)
	if errors.Is(err, errUnauthorized) {
		apiError(w, 401, "authentication required")
		return
	}
	if err != nil { apiError(w, 503, "service unavailable"); return }
	jsonResponse(w, 200, u)
}

func (a *authAPI) logout(w http.ResponseWriter, r *http.Request) {
	if digest, ok := sessionDigest(r); ok {
		if _, err := a.db.ExecContext(r.Context(), "DELETE FROM sessions WHERE token_hash=$1", digest); err != nil {
			apiError(w, 503, "service unavailable")
			return
		}
	}
	http.SetCookie(w, a.cookie("", -1))
	jsonResponse(w, 200, map[string]string{"status":"ok"})
}

func (a *authAPI) routes(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/register", a.protect(a.register, true))
	mux.HandleFunc("POST /api/login", a.protect(a.login, true))
	mux.HandleFunc("POST /api/logout", a.protect(a.logout, false))
	mux.HandleFunc("GET /api/me", a.me)
}
