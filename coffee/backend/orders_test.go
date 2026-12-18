package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

func TestValidOrder(t *testing.T) {
	tests := []struct {
		name string
		items []requestedItem
		want bool
	}{
		{"one", []requestedItem{{1,1}}, true},
		{"max quantity", []requestedItem{{1,10},{2,10},{3,10}}, true},
		{"empty", nil, false},
		{"zero id", []requestedItem{{0,1}}, false},
		{"zero qty", []requestedItem{{1,0}}, false},
		{"negative qty", []requestedItem{{1,-1}}, false},
		{"too many per line", []requestedItem{{1,11}}, false},
		{"duplicate", []requestedItem{{1,1},{1,1}}, false},
		{"total over limit", []requestedItem{{1,10},{2,10},{3,10},{4,1}}, false},
		{"too many lines", make([]requestedItem,21), false},
	}
	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			if validOrder(test.items) != test.want {
				t.Fatalf("unexpected result for %v", test.items)
			}
		})
	}
}

func TestReadOrder(t *testing.T) {
	for _, test := range []struct {
		body string
		contentType string
		status int
	}{
		{`{"items":[{"product_id":1,"quantity":1}]}`, "application/json", 200},
		{`{"items":[]}`, "application/json", 400},
		{`{"items":[{"product_id":1,"quantity":1,"unit_price_cents":1}]}`, "application/json", 400},
		{`{"items":[{"product_id":1,"quantity":1}],"user_id":2}`, "application/json", 400},
		{`{"items":[{"product_id":1,"quantity":1}]} {}`, "application/json", 400},
		{`{"items":[{"product_id":1,"quantity":1.5}]}`, "application/json", 400},
		{"{}", "text/plain", 415},
		{strings.Repeat(" ", 9000) + "{}", "application/json", 400},
	} {
		w := httptest.NewRecorder()
		r := httptest.NewRequest("POST", "/api/orders", strings.NewReader(test.body))
		r.Header.Set("Content-Type", test.contentType)
		_, ok := readOrder(w,r)
		if ok != (test.status == 200) || w.Code != test.status {
			t.Fatalf("got status %d, valid %v; want %d", w.Code, ok, test.status)
		}
	}
}
