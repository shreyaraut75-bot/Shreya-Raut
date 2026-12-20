"""All catalogue queries and statistics. Every number comes from the SQLite database."""
from services.recommender import recommend

BASE = """
SELECT p.product_id, p.name, p.category, p.image_url, p.price, p.description,
       COUNT(r.id) AS n_reviews,
       COALESCE(ROUND(AVG(r.rating), 2), 0) AS avg_rating,
       COALESCE(SUM(r.sentiment = 'Positive'), 0) AS pos,
       COALESCE(SUM(r.sentiment = 'Neutral'), 0)  AS neu,
       COALESCE(SUM(r.sentiment = 'Negative'), 0) AS neg
FROM products p LEFT JOIN reviews r ON r.product_id = p.product_id
"""
SORTS = {
    "popular": "n_reviews DESC, avg_rating DESC",
    "rating": "avg_rating DESC, n_reviews DESC",
    "reviews": "n_reviews DESC",
    "price_asc": "p.price IS NULL, p.price ASC",
    "price_desc": "p.price IS NULL, p.price DESC",
    "name": "p.name ASC",
}


def _enrich(row):
    d = dict(row)
    n = d["n_reviews"] or 0
    d["pos_pct"] = d["pos"] / n if n else 0
    d["neu_pct"] = d["neu"] / n if n else 0
    d["neg_pct"] = d["neg"] / n if n else 0
    d["recommendation"] = recommend(d["avg_rating"], d["pos_pct"], d["neg_pct"], n)
    return d


def search_products(conn, q="", category="", sort="popular", page=1, per_page=24):
    where, args = [], []
    if q:
        where.append("(p.name LIKE ? OR p.description LIKE ? OR p.category LIKE ?)")
        args += [f"%{q}%"] * 3
    if category:
        where.append("p.category = ?")
        args.append(category)
    w = (" WHERE " + " AND ".join(where)) if where else ""
    total = conn.execute(f"SELECT COUNT(*) FROM products p{w}", args).fetchone()[0]
    order = SORTS.get(sort, SORTS["popular"])
    rows = conn.execute(f"{BASE}{w} GROUP BY p.product_id ORDER BY {order} LIMIT ? OFFSET ?",
                        args + [per_page, (page - 1) * per_page]).fetchall()
    return [_enrich(r) for r in rows], total


def get_product(conn, pid):
    row = conn.execute(f"{BASE} WHERE p.product_id = ? GROUP BY p.product_id", (pid,)).fetchone()
    return _enrich(row) if row else None


def featured(conn, limit=8, min_reviews=10):
    rows = conn.execute(f"{BASE} GROUP BY p.product_id HAVING n_reviews >= ? "
                        f"ORDER BY avg_rating DESC, n_reviews DESC LIMIT ?", (min_reviews, limit)).fetchall()
    return [_enrich(r) for r in rows]


def category_counts(conn):
    return [dict(r) for r in conn.execute(
        "SELECT category, COUNT(*) AS n FROM products GROUP BY category ORDER BY n DESC")]


def totals(conn):
    return {"products": conn.execute("SELECT COUNT(*) FROM products").fetchone()[0],
            "reviews": conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0],
            "categories": conn.execute("SELECT COUNT(DISTINCT category) FROM products").fetchone()[0]}


def reviews_for(conn, pid, sentiment="", limit=60):
    sql, args = "SELECT title, text, rating, sentiment, confidence FROM reviews WHERE product_id = ?", [pid]
    if sentiment in ("Positive", "Neutral", "Negative"):
        sql += " AND sentiment = ?"
        args.append(sentiment)
    return [dict(r) for r in conn.execute(sql + " ORDER BY id LIMIT ?", args + [limit])]


def product_options(conn, limit=300):
    return [dict(r) for r in conn.execute(
        "SELECT p.product_id, p.name, COUNT(r.id) AS n FROM products p JOIN reviews r ON r.product_id = p.product_id "
        "GROUP BY p.product_id ORDER BY n DESC LIMIT ?", (limit,))]


def product_analytics(conn, pid):
    p = get_product(conn, pid)
    if not p:
        return None
    dist = {r["rating"]: r["c"] for r in conn.execute(
        "SELECT rating, COUNT(*) AS c FROM reviews WHERE product_id = ? GROUP BY rating", (pid,))}
    return {"product_id": pid, "name": p["name"], "n_reviews": p["n_reviews"], "avg_rating": p["avg_rating"],
            "sentiment": {"Positive": p["pos"], "Neutral": p["neu"], "Negative": p["neg"]},
            "rating_dist": [dist.get(i, 0) for i in range(1, 6)],
            "pos_pct": round(p["pos_pct"] * 100, 1), "neg_pct": round(p["neg_pct"] * 100, 1),
            "recommendation": p["recommendation"]}


def compare(conn, ids):
    out = []
    for pid in ids:
        p = get_product(conn, pid)
        if p and p["n_reviews"]:
            out.append({"product_id": pid, "name": p["name"], "avg_rating": p["avg_rating"],
                        "pos_pct": round(p["pos_pct"] * 100, 1), "neg_pct": round(p["neg_pct"] * 100, 1),
                        "n_reviews": p["n_reviews"]})
    return out
