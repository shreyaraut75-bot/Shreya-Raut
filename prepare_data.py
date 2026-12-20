"""Build database/reviewmart.db from the dataset files and the trained model.

Usage:  python prepare_data.py [--min-reviews 5] [--max-reviews-per-product 200]
Run train_model.py first.
"""
import argparse
import os

from services.data_loader import load_all, model_text
from services.db import BASE_DIR, DB_PATH, SCHEMA, connect
from services.sentiment import SentimentModel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", default=os.path.join(BASE_DIR, "datasets"))
    ap.add_argument("--min-reviews", type=int, default=5, help="drop products with fewer reviews")
    ap.add_argument("--max-reviews-per-product", type=int, default=200)
    args = ap.parse_args()

    model_path = os.path.join(BASE_DIR, "models", "sentiment_model.joblib")
    if not os.path.exists(model_path):
        raise SystemExit("Model not found. Run: python train_model.py")
    model = SentimentModel(model_path)

    print("Loading datasets ...")
    products, reviews, _ = load_all(args.datasets)
    reviews = reviews.groupby("product_id", group_keys=False).head(args.max_reviews_per_product)
    counts = reviews["product_id"].value_counts()
    keep = counts[counts >= args.min_reviews].index
    reviews = reviews[reviews["product_id"].isin(keep)].reset_index(drop=True)
    products = products[products["product_id"].isin(keep)]
    if reviews.empty:
        raise SystemExit("No products left after filtering. Lower --min-reviews or add more data.")

    print(f"Predicting sentiment for {len(reviews)} reviews ...")
    labels, conf = [], []
    texts = model_text(reviews).tolist()
    for i in range(0, len(texts), 5000):
        l, c = model.predict_batch(texts[i:i + 5000])
        labels += l
        conf += c
    reviews["sentiment"], reviews["confidence"] = labels, conf

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = connect()
    conn.executescript(SCHEMA)
    conn.executemany("INSERT INTO products VALUES (?,?,?,?,?,?)",
                     [(r.product_id, r.name, r.category, r.image_url if isinstance(r.image_url, str) else None,
                       None if r.price != r.price else float(r.price) if r.price is not None else None,
                       r.description if isinstance(r.description, str) else None)
                      for r in products.itertuples()])
    conn.executemany("INSERT INTO reviews (product_id,title,text,rating,sentiment,confidence) VALUES (?,?,?,?,?,?)",
                     list(reviews[["product_id", "title", "text", "rating", "sentiment", "confidence"]]
                          .itertuples(index=False, name=None)))
    conn.commit()
    print(f"Database ready: {len(products)} products, {len(reviews)} reviews -> {DB_PATH}")
    for row in conn.execute("SELECT category, COUNT(*) FROM products GROUP BY category ORDER BY 2 DESC"):
        print(f"   {row[0]}: {row[1]} products")
    conn.close()


if __name__ == "__main__":
    main()
