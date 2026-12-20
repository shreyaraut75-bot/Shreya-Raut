"""Text cleaning shared by training (train_model.py) and prediction (app.py)."""
import re

_FALLBACK = set("""a about above after again all am an and any are as at be because been before being below
between both by could did do does doing down during each few for from further had has have having he her here hers
herself him himself his how i if in into is it its itself just me more most my myself of off on once only or other our
ours ourselves out over own same she should so some such than that the their theirs them themselves then there these
they this those through to under until up was we were what when where which while who whom why will with would you
your yours yourself yourselves""".split())

try:  # NLTK stop-words if available, otherwise the built-in list above
    import nltk
    try:
        from nltk.corpus import stopwords
        _STOP = set(stopwords.words("english"))
    except LookupError:
        nltk.download("stopwords", quiet=True)
        from nltk.corpus import stopwords
        _STOP = set(stopwords.words("english"))
except Exception:
    _STOP = set(_FALLBACK)

# Negations and contrast words carry sentiment, so they are never removed.
_KEEP = {"not", "no", "nor", "never", "but", "very", "too", "against", "only", "most", "more", "few", "off"}
STOP_WORDS = _STOP - _KEEP

_URL = re.compile(r"https?://\S+|www\.\S+")
_TAG = re.compile(r"<[^>]+>")


def clean_text(text):
    """Lower-case, expand contractions, strip noise, drop stop-words (keeping negations)."""
    text = str(text).lower().replace("\u2019", "'")
    text = _URL.sub(" ", text)
    text = _TAG.sub(" ", text)
    text = text.replace("won't", "will not").replace("can't", "can not").replace("n't", " not")
    text = re.sub(r"[^a-z\s]", " ", text)
    return " ".join(w for w in text.split() if w not in STOP_WORDS and len(w) > 1)


def rating_to_sentiment(rating):
    """4-5 stars Positive, 3 Neutral, 1-2 Negative."""
    r = int(rating)
    return "Positive" if r >= 4 else "Neutral" if r == 3 else "Negative"
