"""Train and evaluate the sentiment model, then save it with joblib.

Usage:  python train_model.py [--max-samples 200000] [--compare]
Labels are derived from star ratings (4-5 Positive, 3 Neutral, 1-2 Negative).
"""
import argparse
import json
import os

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from services.data_loader import load_all, model_text
from services.text_utils import clean_text, rating_to_sentiment

BASE = os.path.dirname(os.path.abspath(__file__))
LABELS = ["Negative", "Neutral", "Positive"]


def make_vectorizer():
    return TfidfVectorizer(preprocessor=clean_text, ngram_range=(1, 2), min_df=2,
                           max_features=60000, sublinear_tf=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", default=os.path.join(BASE, "datasets"))
    ap.add_argument("--max-samples", type=int, default=200000, help="cap on training rows (keeps training fast)")
    ap.add_argument("--compare", action="store_true", help="also compare LinearSVC and Naive Bayes")
    args = ap.parse_args()

    print("Loading datasets ...")
    _, reviews, _ = load_all(args.datasets)
    if len(reviews) > args.max_samples:
        reviews = reviews.sample(args.max_samples, random_state=42)
    X = model_text(reviews)
    y = reviews["rating"].map(rating_to_sentiment)
    print("Label distribution:\n", y.value_counts().to_string())
    if y.nunique() < 3 or y.value_counts().min() < 10:
        raise SystemExit("Need at least 10 reviews in each of Positive / Neutral / Negative to train.")

    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)

    if args.compare:
        vec = make_vectorizer()
        A, B = vec.fit_transform(X_tr), vec.transform(X_te)
        for name, clf in [("LogisticRegression", LogisticRegression(max_iter=1000, class_weight="balanced")),
                          ("LinearSVC", LinearSVC(class_weight="balanced")),
                          ("MultinomialNB", MultinomialNB())]:
            p = clf.fit(A, y_tr).predict(B)
            print(f"  {name:20s} accuracy={accuracy_score(y_te, p):.3f}  macro-F1={f1_score(y_te, p, average='macro'):.3f}")

    pipe = Pipeline([("tfidf", make_vectorizer()),
                     ("clf", LogisticRegression(max_iter=1000, class_weight="balanced"))])
    pipe.fit(X_tr, y_tr)
    pred = pipe.predict(X_te)
    acc, mf1 = accuracy_score(y_te, pred), f1_score(y_te, pred, average="macro")
    print(f"\nTF-IDF + Logistic Regression: accuracy={acc:.3f}, macro-F1={mf1:.3f}\n")
    print(classification_report(y_te, pred, labels=LABELS, digits=3))
    cm = confusion_matrix(y_te, pred, labels=LABELS)
    print("Confusion matrix (rows = true, cols = predicted, order Negative/Neutral/Positive):\n", cm)

    os.makedirs(os.path.join(BASE, "models"), exist_ok=True)
    joblib.dump(pipe, os.path.join(BASE, "models", "sentiment_model.joblib"))
    metrics = {"algorithm": "TF-IDF (1-2 grams) + Logistic Regression", "accuracy": round(acc, 4),
               "macro_f1": round(mf1, 4), "n_train": int(len(X_tr)), "n_test": int(len(X_te)),
               "labels": LABELS, "confusion_matrix": cm.tolist(),
               "report": classification_report(y_te, pred, labels=LABELS, output_dict=True),
               "label_distribution": {k: int(v) for k, v in y.value_counts().items()}}
    with open(os.path.join(BASE, "models", "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)
    print("\nSaved models/sentiment_model.joblib and models/metrics.json")


if __name__ == "__main__":
    main()
