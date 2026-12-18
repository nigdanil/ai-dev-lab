package main

import "testing"

func TestCatalogCategory(t *testing.T) {
	for _, tc := range []struct {
		query string
		want string
		ok bool
	}{
		{"", "", true},
		{"category=coffee", "coffee", true},
		{"category=dessert", "dessert", true},
		{"category=unknown", "unknown", false},
		{"category=", "", false},
		{"category=coffee&category=dessert", "", false},
		{"other=coffee", "", false},
		{"category=%ZZ", "", false},
	} {
		got, ok := catalogCategory(tc.query)
		if got != tc.want || ok != tc.ok {
			t.Errorf("%q: got %q %v, want %q %v", tc.query, got, ok, tc.want, tc.ok)
		}
	}
}
