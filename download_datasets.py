"""Download a ready-to-use sample of the Amazon Reviews 2023 dataset (McAuley Lab, UCSD).

Writes datasets/products.csv and datasets/reviews.csv in ReviewMart's format.

NOTE: this script streams very large files over the internet, so it can take a long time.
It was written from the dataset's published file layout and could not be tested against the live
servers by its author - if a download fails, follow README.md "Manual dataset download".

Examples:
  python download_datasets.py --categories All_Beauty Appliances
  python download_datasets.py            # all default categories (slow)
"""
import argparse
import csv
import gzip
import io
import json
import os
import sys
import urllib.request
from collections import Counter, defaultdict

from services.data_loader import canonical_category

BASE_URL = "https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw"
# Amazon category file -> ReviewMart category (None = decide per product from its name / categories)
CATEGORY_MAP = {
    "Electronics": "Electronic Devices", "Appliances": "Home Appliances", "Home_and_Kitchen": "Home and Kitchen",
    "All_Beauty": "Beauty and Personal Care", "Beauty_and_Personal_Care": "Beauty and Personal Care",
    "Books": "Books", "Sports_and_Outdoors": "Sports and Fitness", "Clothing_Shoes_and_Jewelry": None,
}
DEFAULTS = ["All_Beauty", "Appliances", "Electronics", "Sports_and_Outdoors", "Home_and_Kitchen",
            "Books", "Clothing_Shoes_and_Jewelry"]


def stream_lines(urls):
    """Yield decoded lines from the first URL that works; handles gzip or plain text."""
    last = None
    for url in urls:
        try:
            resp = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ReviewMart/1.0"}), timeout=60)
        except Exception as exc:
            last = exc
            continue
        print(f"    streaming {url}")
        head = resp.read(2)
        raw = io.BufferedReader(_Prepend(head, resp))
        stream = gzip.GzipFile(fileobj=raw) if head == b"\x1f\x8b" else raw
        for line in stream:
            yield line.decode("utf-8", "ignore")
        return
    raise RuntimeError(f"could not download any of {urls}: {last}")


class _Prepend(io.RawIOBase):
    def __init__(self, head, resp):
        self.buf, self.resp = head, resp

    def readable(self):
        return True

    def readinto(self, b):
        if self.buf:
            n = min(len(b), len(self.buf))
            b[:n] = self.buf[:n]
            self.buf = self.buf[n:]
            return n
        data = self.resp.read(len(b))
        b[:len(data)] = data
        return len(data)


def pick_image(images):
    for im in images or []:
        for key in ("hi_res", "large", "thumb"):
            if im.get(key):
                return im[key]
    return ""


def per_product_category(name, cats):
    text = (name + " " + " ".join(cats or [])).lower()
    for words, cat in [(("shoe", "sneaker", "boot", "sandal", "slipper", "footwear"), "Footwear"),
                       (("watch", "wallet", "belt", "handbag", "sunglass", "jewel", "necklace", "backpack"), "Accessories"),
                       (("shirt", "dress", "jeans", "pants", "hoodie", "sweater", "jacket", "coat", "skirt", "underwear"), "Clothing")]:
        if any(w in text for w in words):
            return cat
    return "Fashion"


def run(cat, args):
    print(f"[{cat}]")
    counts, reviews = Counter(), defaultdict(list)
    for n, line in enumerate(stream_lines([f"{BASE_URL}/review_categories/{cat}.jsonl.gz",
                                           f"{BASE_URL}/review_categories/{cat}.jsonl"])):
        if n >= args.review_lines:
            break
        try:
            r = json.loads(line)
        except ValueError:
            continue
        pid, text = r.get("parent_asin") or r.get("asin"), (r.get("text") or "").strip()
        if pid and text and r.get("rating"):
            counts[pid] += 1
            if len(reviews[pid]) < args.max_reviews_per_product:
                reviews[pid].append((r.get("title") or "", text, int(round(r["rating"]))))
    wanted = {p for p, c in counts.most_common(args.products_per_category * 4) if c >= args.min_reviews}
    print(f"    {len(wanted)} candidate products with >= {args.min_reviews} reviews; scanning metadata ...")

    meta = {}
    for n, line in enumerate(stream_lines([f"{BASE_URL}/meta_categories/meta_{cat}.jsonl.gz",
                                           f"{BASE_URL}/meta_categories/meta_{cat}.jsonl"])):
        if args.meta_lines and n >= args.meta_lines:
            break
        try:
            m = json.loads(line)
        except ValueError:
            continue
        pid = m.get("parent_asin")
        img = pick_image(m.get("images"))
        if pid in wanted and m.get("title") and img:  # products without a real image are skipped
            fixed = CATEGORY_MAP.get(cat) or per_product_category(m["title"], m.get("categories"))
            price = m.get("price")
            desc = " ".join(m.get("description") or []) or " ".join(m.get("features") or [])
            meta[pid] = [pid, m["title"], fixed, img, price if isinstance(price, (int, float)) else "", desc[:600]]
            if len(meta) >= len(wanted):
                break
    chosen = sorted(meta, key=lambda p: -counts[p])[:args.products_per_category]
    print(f"    kept {len(chosen)} products with images and metadata")
    return [meta[p] for p in chosen], [[p, *rv] for p in chosen for rv in reviews[p]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--categories", nargs="+", default=DEFAULTS)
    ap.add_argument("--review-lines", type=int, default=400000, help="max review lines to scan per category")
    ap.add_argument("--meta-lines", type=int, default=0, help="max metadata lines to scan (0 = until all found)")
    ap.add_argument("--products-per-category", type=int, default=120)
    ap.add_argument("--min-reviews", type=int, default=15)
    ap.add_argument("--max-reviews-per-product", type=int, default=150)
    ap.add_argument("--out", default="datasets")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    P, R = [], []
    for cat in args.categories:
        try:
            p, r = run(cat, args)
            P += p
            R += r
        except Exception as exc:
            print(f"    ! {cat} failed: {exc}", file=sys.stderr)
    if not P:
        sys.exit("Nothing downloaded. See README.md, 'Manual dataset download'.")
    with open(os.path.join(args.out, "products.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["product_id", "name", "category", "image_url", "price", "description"])
        w.writerows(P)
    with open(os.path.join(args.out, "reviews.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["product_id", "title", "text", "rating"])
        w.writerows(R)
    print(f"Done: {len(P)} products, {len(R)} reviews written to {args.out}/")


if __name__ == "__main__":
    main()
