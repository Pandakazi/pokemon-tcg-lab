"""User-facing search normalization; never changes stored card identity or text."""
import unicodedata


def search_fold(value):
    value = unicodedata.normalize('NFKD', value or '').casefold()
    return ''.join(c for c in value if not unicodedata.combining(c) and c not in "'’‘ʼ＇")


def register_search(db):
    db.create_function('search_fold', 1, search_fold, deterministic=True)
    return db
