"""Load, normalise and merge any number of CSV / JSONL datasets into one clean catalogue.

A file is treated as a *reviews* file if it has a review-text column, otherwise as a *products*
file. A file containing both review text and a product name is split into both.
Nothing is invented: missing price / image / description stay empty.
"""
import ast
import glob
import os
import re

import pandas as pd

CANONICAL = ["Electronic Devices", "Fashion", "Clothing", "Footwear", "Home Appliances", "Home and Kitchen",
             "Beauty and Personal Care", "Books", "Sports and Fitness", "Accessories", "Other"]

ALIASES = {
    "product_id": ["product_id", "parent_asin", "asin", "productid", "product id", "item_id", "id", "sku"],
    "text": ["text", "review_text", "reviewtext", "review_body", "review", "reviews.text", "content", "comment"],
    "rating": ["rating", "overall", "stars", "star_rating", "reviews.rating", "score"],
    "review_title": ["title", "review_title", "summary", "headline", "reviews.title"],
    "name": ["name", "product_name", "product_title", "item_name"],
    "category": ["category", "main_category", "categories", "category_name", "product_category"],
    "image_url": ["image_url", "image", "img_url", "imgurl", "images", "image_link"],
    "price": ["price", "actual_price", "discounted_price", "selling_price"],
    "description": ["description", "about_product", "product_description", "features"],
}

# (keywords, category) - first match wins. Used when a dataset has its own free-text categories.
CATEGORY_RULES = [
    (("shoe", "footwear", "sneaker", "sandal", "boot", "slipper", "loafer"), "Footwear"),
    (("watch", "wallet", "belt", "handbag", "sunglass", "jewel", "accessor", "backpack"), "Accessories"),
    (("appliance", "vacuum", "mixer", "refrigerator", "microwave", "washing"), "Home Appliances"),
    (("kitchen", "home", "furniture", "cookware", "bedding", "garden"), "Home and Kitchen"),
    (("beauty", "personal care", "skin", "hair", "makeup", "cosmetic", "fragrance"), "Beauty and Personal Care"),
    (("book", "kindle", "novel"), "Books"),
    (("sport", "fitness", "outdoor", "exercise", "yoga", "gym"), "Sports and Fitness"),
    (("clothing", "apparel", "shirt", "dress", "jeans", "jacket", "hoodie", "sweater", "pant"), "Clothing"),
    (("fashion",), "Fashion"),
    (("electronic", "computer", "phone", "camera", "headphone", "laptop", "tv", "audio", "speaker"), "Electronic Devices"),
]


def canonical_category(raw, default="Other"):
    raw = _first(raw)
    if not raw:
        return default
    low = str(raw).strip().lower()
    for c in CANONICAL:
        if low == c.lower():
            return c
    for words, cat in CATEGORY_RULES:
        if any(w in low for w in words):
            return cat
    return default


def _is_missing(v):
    if isinstance(v, (list, tuple, dict)):
        return len(v) == 0
    try:
        return v is None or pd.isna(v)
    except (TypeError, ValueError):
        return False


def _maybe_literal(v):
    if isinstance(v, str) and v.strip()[:1] in ("[", "{"):
        try:
            return ast.literal_eval(v)
        except Exception:
            return v
    return v


def _first(v):
    v = _maybe_literal(v)
    if isinstance(v, (list, tuple)):
        return str(v[0]) if len(v) else None
    return None if _is_missing(v) else str(v)


def _image(v):
    v = _maybe_literal(v)
    if isinstance(v, dict):  # Amazon 2023 stores {"hi_res": [...], "large": [...], "thumb": [...]}
        for key in ("hi_res", "large", "thumb"):
            vals = v.get(key) or []
            vals = [vals] if isinstance(vals, str) else list(vals)
            vals = [u for u in vals if isinstance(u, str) and u.startswith("http")]
            if vals:
                return vals[0]
        return None
    if isinstance(v, (list, tuple)):
        for item in v:
            out = _image(item)
            if out:
                return out
        return None
    if isinstance(v, str):
        v = v.strip()
        if v.startswith("http"):
            v = v.split("|")[0].strip()
            return v
        return None
    return None


def _price(v):
    if _is_missing(v):
        return None
    if isinstance(v, (int, float)):
        return float(v) if v > 0 else None
    m = re.search(r"\d[\d,]*\.?\d*", str(v))
    if not m:
        return None
    val = float(m.group().replace(",", ""))
    return val if val > 0 else None


def _desc(v):
    v = _maybe_literal(v)
    if isinstance(v, (list, tuple)):
        v = " ".join(str(x) for x in v)
    return None if _is_missing(v) else (str(v).strip()[:600] or None)


def _read(path):
    base = path[:-3] if path.lower().endswith(".gz") else path
    if base.lower().endswith(".csv"):
        df = pd.read_csv(path, low_memory=False, on_bad_lines="skip")
    else:
        df = pd.read_json(path, lines=True)
    df.columns = [str(c).strip().lower() for c in df.columns]
    return df


def _col(df, key):
    for name in ALIASES[key]:
        if name in df.columns:
            return df[name]
    return None


def _normalise_file(path):
    df = _read(path)
    hint = canonical_category(os.path.basename(path).split(".")[0].replace("_", " "), "Other")
    pid = _col(df, "product_id")
    if pid is None:
        raise ValueError("no product id / ASIN column")
    text = _col(df, "text")
    prods = revs = None

    if text is not None:  # reviews (or combined) file
        rating = _col(df, "rating")
        if rating is None:
            raise ValueError("no rating column")
        title = _col(df, "review_title")
        revs = pd.DataFrame({
            "product_id": pid.astype(str).str.strip(),
            "title": (title if title is not None else pd.Series([""] * len(df), index=df.index)).fillna("").astype(str),
            "text": text.fillna("").astype(str),
            "rating": pd.to_numeric(rating, errors="coerce"),
        })
        name = _col(df, "name")
        if name is not None:  # combined file: also derive products
            prods = _build_products(df, pid, name, hint)
    else:  # products file; here "title" is the product name
        name = _col(df, "name")
        if name is None and "title" in df.columns:
            name = df["title"]
        if name is None:
            raise ValueError("no product name column")
        prods = _build_products(df, pid, name, hint)
    return prods, revs


def _build_products(df, pid, name, hint):
    cat = _col(df, "category")
    img, price, desc = _col(df, "image_url"), _col(df, "price"), _col(df, "description")
    empty = pd.Series([None] * len(df), index=df.index, dtype=object)
    return pd.DataFrame({
        "product_id": pid.astype(str).str.strip(),
        "name": name.astype(str).str.strip(),
        "category": (cat if cat is not None else empty).map(lambda v: canonical_category(v, hint)),
        "image_url": (img if img is not None else empty).map(_image),
        "price": (price if price is not None else empty).map(_price),
        "description": (desc if desc is not None else empty).map(_desc),
    })


def load_all(datasets_dir, verbose=True):
    """Return (products_df, reviews_df, report) from every dataset file in datasets_dir."""
    files = []
    for pattern in ("*.csv", "*.csv.gz", "*.jsonl", "*.jsonl.gz", "*.json"):
        files += glob.glob(os.path.join(datasets_dir, pattern))
    files = [f for f in sorted(files) if "template" not in os.path.basename(f).lower()
             and not os.path.basename(f).startswith("_")]
    if not files:
        raise FileNotFoundError(f"No dataset files found in {datasets_dir}. See README.md, Step 3.")

    prod_parts, rev_parts, report = [], [], {"files": []}
    for f in files:
        try:
            p, r = _normalise_file(f)
        except Exception as exc:
            print(f"  ! skipped {os.path.basename(f)}: {exc}")
            continue
        report["files"].append(os.path.basename(f))
        if p is not None:
            prod_parts.append(p)
        if r is not None:
            rev_parts.append(r)
        if verbose:
            print(f"  loaded {os.path.basename(f)}: {0 if p is None else len(p)} product rows, "
                  f"{0 if r is None else len(r)} review rows")
    if not prod_parts or not rev_parts:
        raise ValueError("Need at least one products file and one reviews file (or one combined file).")

    products = pd.concat(prod_parts, ignore_index=True)
    products = products[products["name"].str.len() > 0]
    products = products[products["name"].str.lower() != "nan"].copy()
    products["_filled"] = products[["image_url", "price", "description"]].notna().sum(axis=1)
    products = products.sort_values("_filled", ascending=False, kind="stable")
    products = products.drop_duplicates("product_id").drop(columns="_filled")

    reviews = pd.concat(rev_parts, ignore_index=True)
    n0 = len(reviews)
    reviews = reviews.dropna(subset=["rating"])
    reviews = reviews[reviews["rating"].between(1, 5)].copy()
    reviews["rating"] = reviews["rating"].round().astype(int)
    reviews["text"] = reviews["text"].str.strip()
    reviews["title"] = reviews["title"].str.strip()
    reviews = reviews[reviews["text"].str.len() >= 3]
    reviews = reviews.drop_duplicates(subset=["product_id", "text"])
    n_bad = n0 - len(reviews)
    reviews = reviews[reviews["product_id"].isin(set(products["product_id"]))]
    report["reviews_dropped_invalid_or_duplicate"] = n_bad
    report["reviews_dropped_no_product"] = n0 - n_bad - len(reviews)
    if verbose:
        print(f"  cleaned: {len(products)} products, {len(reviews)} reviews "
              f"({n_bad} invalid/duplicate and {report['reviews_dropped_no_product']} unmatched reviews dropped)")
    return products.reset_index(drop=True), reviews.reset_index(drop=True), report


def model_text(reviews):
    """The text fed to the model: review title + body."""
    return (reviews["title"].fillna("") + " " + reviews["text"]).str.strip()
