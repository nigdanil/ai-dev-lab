package main

import (
	"context"
	"database/sql"
	"net/http"
	"net/url"
	"time"
)

type product struct {
	ID int64 `json:"id"`
	Slug string `json:"slug"`
	Name string `json:"name"`
	Category string `json:"category"`
	Description string `json:"description"`
	PriceCents int64 `json:"price_cents"`
}

func catalogCategory(raw string) (string, bool) {
	q, err := url.ParseQuery(raw)
	if err != nil { return "", false }
	for k, values := range q {
		if k != "category" || len(values) != 1 { return "", false }
	}
	if !q.Has("category") { return "", true }
	v := q.Get("category")
	return v, v == "coffee" || v == "dessert"
}

func catalogHandler(db *sql.DB) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		category, ok := catalogCategory(r.URL.RawQuery)
		if !ok {
			apiError(w, http.StatusBadRequest, "invalid category filter")
			return
		}
		ctx, cancel := context.WithTimeout(r.Context(), 3*time.Second)
		defer cancel()
		rows, err := db.QueryContext(ctx, `
			SELECT id, slug, name, category, description, price_cents
			FROM products
			WHERE active AND ($1 = '' OR category = $1)
			ORDER BY category, id`, category)
		if err != nil { apiError(w, 503, "service unavailable"); return }
		defer rows.Close()
		products := make([]product, 0)
		for rows.Next() {
			var p product
			if err := rows.Scan(&p.ID, &p.Slug, &p.Name, &p.Category, &p.Description, &p.PriceCents); err != nil {
				apiError(w, 503, "service unavailable")
				return
			}
			products = append(products, p)
		}
		if err := rows.Err(); err != nil {
			apiError(w, 503, "service unavailable")
			return
		}
		jsonResponse(w, 200, products)
	}
}
