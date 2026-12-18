package main

import (
	"context"
	"errors"
	"net/http/httptest"
	"testing"
)

type fakeDB struct{ err error }

func (f fakeDB) PingContext(context.Context) error { return f.err }

func TestHealth(t *testing.T) {
	for _, tc := range []struct {
		db fakeDB
		want int
		}{
		{fakeDB{}, 200},
		{fakeDB{errors.New("offline")}, 503},
	} {
		w := httptest.NewRecorder()
		newRouter(tc.db).ServeHTTP(w, httptest.NewRequest("GET", "/api/healthz", nil))
		if w.Code != tc.want { t.Fatalf("got %d, want %d", w.Code, tc.want) }
	}
}
