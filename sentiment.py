"""Wrapper around the saved scikit-learn pipeline (TF-IDF + Logistic Regression)."""
import joblib
import numpy as np


class SentimentModel:
    def __init__(self, path):
        self.pipe = joblib.load(path)
        self.vec = self.pipe.named_steps["tfidf"]
        self.clf = self.pipe.named_steps["clf"]
        self.classes = list(self.clf.classes_)
        self.vocab = np.array(self.vec.get_feature_names_out())

    def predict(self, text, top_k=6):
        proba = self.pipe.predict_proba([text])[0]
        i = int(proba.argmax())
        X = self.vec.transform([text]).tocoo()
        contrib = {int(j): float(v) * float(self.clf.coef_[i][j]) for j, v in zip(X.col, X.data)}
        top = sorted(contrib.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
        return {
            "sentiment": self.classes[i],
            "confidence": round(float(proba[i]), 4),
            "probabilities": {c: round(float(p), 4) for c, p in zip(self.classes, proba)},
            "keywords": [{"word": str(self.vocab[j]), "weight": round(c, 3)} for j, c in top if c > 0],
        }

    def predict_batch(self, texts):
        proba = self.pipe.predict_proba(list(texts))
        idx = proba.argmax(axis=1)
        labels = [self.classes[i] for i in idx]
        conf = proba[np.arange(len(idx)), idx]
        return labels, [round(float(c), 4) for c in conf]
