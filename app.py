"""ReviewMart - Flask application.  Run:  python app.py   then open http://127.0.0.1:5000"""
import json
import os

from flask import Flask, g, jsonify, render_template, request

from services import analytics
from services.db import BASE_DIR, DB_PATH, connect
from services.sentiment import SentimentModel

app = Flask(__name__)
MODEL_PATH = os.path.join(BASE_DIR, "models", "sentiment_model.joblib")
METRICS_PATH = os.path.join(BASE_DIR, "models", "metrics.json")
SORT_LABELS = [("popular", "Most reviewed"), ("rating", "Top rated"), ("price_asc", "Price: low to high"),
               ("price_desc", "Price: high to low"), ("name", "Name A-Z")]

_model = None


def get_model():
    global _model
    if _model is None and os.path.exists(MODEL_PATH):
        _model = SentimentModel(MODEL_PATH)
    return _model


def db():
    if "db" not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@app.before_request
def check_setup():
    if request.endpoint in ("static", "about") or request.path.startswith("/api/predict"):
        return None
    if not os.path.exists(DB_PATH):
        msg = ("The database has not been created yet. Run these in the project folder: "
               "python train_model.py, then python prepare_data.py (see README.md).")
        if request.path.startswith("/api/"):
            return jsonify(error=msg), 503
        return render_template("error.html", code=503, title="Setup needed", message=msg), 503
    return None


@app.context_processor
def inject_globals():
    return {"currency": os.environ.get("REVIEWMART_CURRENCY", "$")}


@app.route("/")
def index():
    return render_template("index.html", featured=analytics.featured(db(), 8),
                           categories=analytics.category_counts(db()), totals=analytics.totals(db()))


@app.route("/products")
def products():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    sort = request.args.get("sort", "popular")
    page = max(1, request.args.get("page", 1, type=int))
    per_page = 24
    items, total = analytics.search_products(db(), q, category, sort, page, per_page)
    pages = max(1, -(-total // per_page))
    return render_template("products.html", items=items, total=total, q=q, category=category, sort=sort,
                           page=page, pages=pages, categories=analytics.category_counts(db()), sorts=SORT_LABELS)


@app.route("/product/<path:pid>")
def product_detail(pid):
    p = analytics.get_product(db(), pid)
    if not p:
        return render_template("error.html", code=404, title="Product not found",
                               message="That product does not exist."), 404
    sentiment = request.args.get("sentiment", "")
    return render_template("product_detail.html", p=p, sentiment=sentiment,
                           reviews=analytics.reviews_for(db(), pid, sentiment))


@app.route("/sentiment")
def sentiment_page():
    return render_template("sentiment.html", model_ready=get_model() is not None)


@app.route("/analytics")
def analytics_page():
    options = analytics.product_options(db())
    pid = request.args.get("pid") or (options[0]["product_id"] if options else "")
    return render_template("analytics.html", options=options, pid=pid)


@app.route("/about")
def about():
    metrics = None
    if os.path.exists(METRICS_PATH):
        with open(METRICS_PATH) as f:
            metrics = json.load(f)
    return render_template("about.html", metrics=metrics)


@app.route("/api/predict", methods=["POST"])
def api_predict():
    model = get_model()
    if model is None:
        return jsonify(error="Model not trained yet. Run: python train_model.py"), 503
    text = ((request.get_json(silent=True) or {}).get("text") or "").strip()
    if len(text) < 3:
        return jsonify(error="Please enter a review of at least a few words."), 400
    return jsonify(model.predict(text[:5000]))


@app.route("/api/analytics/<path:pid>")
def api_analytics(pid):
    data = analytics.product_analytics(db(), pid)
    return (jsonify(data), 200) if data else (jsonify(error="Product not found"), 404)


@app.route("/api/compare")
def api_compare():
    ids = [i for i in request.args.get("ids", "").split("~") if i][:12]
    if not ids:
        ids = [o["product_id"] for o in analytics.product_options(db(), 6)]
    return jsonify(analytics.compare(db(), ids))


@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, title="Page not found", message="That page does not exist."), 404


@app.errorhandler(500)
def server_error(_):
    return render_template("error.html", code=500, title="Something went wrong",
                           message="An unexpected error occurred. Check the terminal for details."), 500


if __name__ == "__main__":
    app.run(debug=True)
