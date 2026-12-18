package main

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"io"
	"mime"
	"net/http"
	"sort"
	"time"
)

const (
	maxOrderLines = 20
	maxLineQuantity = 10
	maxOrderQuantity = 30
)

type orderRequest struct {
	Items []requestedItem `json:"items"`
}

type requestedItem struct {
	ProductID int64 `json:"product_id"`
	Quantity int `json:"quantity"`
}

type orderItem struct {
	ProductID int64 `json:"product_id"`
	Name string `json:"name"`
	UnitPriceCents int64 `json:"unit_price_cents"`
	Quantity int `json:"quantity"`
}

type order struct {
	ID int64 `json:"id"`
	CreatedAt time.Time `json:"created_at"`
	TotalCents int64 `json:"total_cents"`
	Items []orderItem `json:"items"`
}

func validOrder(items []requestedItem) bool {
	if len(items) == 0 || len(items) > maxOrderLines {
		return false
	}
	seen := make(map[int64]bool, len(items))
	total := 0
	for _, item := range items {
		if item.ProductID <= 0 || item.Quantity < 1 || item.Quantity > maxLineQuantity || seen[item.ProductID] {
			return false
		}
		seen[item.ProductID] = true
		total += item.Quantity
		if total > maxOrderQuantity {
			return false
		}
	}
	return true
}

func readOrder(w http.ResponseWriter, r *http.Request) (orderRequest, bool) {
	var req orderRequest
	mediaType, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || mediaType != "application/json" {
		apiError(w, 415, "expected application/json")
		return req, false
	}
	r.Body = http.MaxBytesReader(w, r.Body, 8192)
	decoder := json.NewDecoder(r.Body)
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&req); err != nil {
		apiError(w, 400, "invalid JSON")
		return req, false
	}
	if err := decoder.Decode(new(any)); err != io.EOF {
		apiError(w, 400, "invalid JSON")
		return req, false
	}
	if !validOrder(req.Items) {
		apiError(w, 400, "order requires 1–20 distinct products, 1–10 units per product, maximum 30 units")
		return req, false
	}
	return req, true
}

func (a *authAPI) orderUser(w http.ResponseWriter, r *http.Request) (user, bool) {
	u, err := a.currentUser(r)
	if errors.Is(err, errUnauthorized) {
		apiError(w, 401, "authentication required")
		return u, false
	}
	if err != nil {
		apiError(w, 503, "service unavailable")
		return u, false
	}
	return u, true
}

func (a *authAPI) createOrder(w http.ResponseWriter, r *http.Request) {
	u, ok := a.orderUser(w, r)
	if !ok {
		return
	}
	req, ok := readOrder(w, r)
	if !ok {
		return
	}
	// Always lock products in a deterministic order, so concurrent checkouts
	// hold consistent server prices until the transaction commits.
	sort.Slice(req.Items, func(i, j int) bool {
		return req.Items[i].ProductID < req.Items[j].ProductID
	})
	ctx := r.Context()
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		apiError(w, 503, "service unavailable")
		return
	}
	defer tx.Rollback()

	result := order{Items: make([]orderItem, 0, len(req.Items))}
	for _, requested := range req.Items {
		item := orderItem{ProductID: requested.ProductID, Quantity: requested.Quantity}
		err := tx.QueryRowContext(ctx, `
			SELECT name, price_cents FROM products
			WHERE id = $1 AND active
			FOR SHARE`, item.ProductID).Scan(&item.Name, &item.UnitPriceCents)
		if errors.Is(err, sql.ErrNoRows) {
			apiError(w, 409, "product unavailable")
			return
		}
		if err != nil {
			apiError(w, 503, "service unavailable")
			return
		}
		// price_cents is a positive PostgreSQL integer; the bounded quantity
		// makes the int64 total safe even at the largest allowed DB price.
		result.TotalCents += item.UnitPriceCents * int64(item.Quantity)
		result.Items = append(result.Items, item)
	}
	err = tx.QueryRowContext(ctx, `
		INSERT INTO orders(user_id,total_cents) VALUES($1,$2)
		RETURNING id,created_at`, u.ID, result.TotalCents).Scan(&result.ID, &result.CreatedAt)
	if err != nil {
		apiError(w, 503, "service unavailable")
		return
	}
	for _, item := range result.Items {
		_, err := tx.ExecContext(ctx, `
			INSERT INTO order_items(order_id,product_id,product_name,unit_price_cents,quantity)
			VALUES($1,$2,$3,$4,$5)`, result.ID, item.ProductID, item.Name, item.UnitPriceCents, item.Quantity)
		if err != nil {
			apiError(w, 503, "service unavailable")
			return
		}
	}
	if err := tx.Commit(); err != nil {
		apiError(w, 503, "service unavailable")
		return
	}
	jsonResponse(w, 201, result)
}

func (a *authAPI) orderHistory(w http.ResponseWriter, r *http.Request) {
	u, ok := a.orderUser(w, r)
	if !ok {
		return
	}
	// Filter by the validated session's user before joining items. Limit
	// recent orders rather than joined rows to avoid partial orders.
	ctx, cancel := context.WithTimeout(r.Context(), 3*time.Second)
	defer cancel()
	rows, err := a.db.QueryContext(ctx, `
		WITH recent AS (
			SELECT id, created_at, total_cents FROM orders
			WHERE user_id = $1 ORDER BY created_at DESC, id DESC LIMIT 50
		)
		SELECT o.id, o.created_at, o.total_cents,
		       i.product_id, i.product_name, i.unit_price_cents, i.quantity
		FROM recent o JOIN order_items i ON i.order_id = o.id
		ORDER BY o.created_at DESC, o.id DESC, i.product_id`, u.ID)
	if err != nil {
		apiError(w, 503, "service unavailable")
		return
	}
	defer rows.Close()
	result := make([]order, 0)
	for rows.Next() {
		var o order
		var item orderItem
		if err := rows.Scan(&o.ID, &o.CreatedAt, &o.TotalCents, &item.ProductID,
			&item.Name, &item.UnitPriceCents, &item.Quantity); err != nil {
			apiError(w, 503, "service unavailable")
			return
		}
		if len(result) == 0 || result[len(result)-1].ID != o.ID {
			o.Items = make([]orderItem, 0)
			result = append(result, o)
		}
		idx := len(result)-1
		result[idx].Items = append(result[idx].Items, item)
	}
	if err := rows.Err(); err != nil {
		apiError(w, 503, "service unavailable")
		return
	}
	jsonResponse(w, 200, result)
}

func (a *authAPI) orderRoutes(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/orders", a.protect(a.createOrder, false))
	mux.HandleFunc("GET /api/orders", a.orderHistory)
}
