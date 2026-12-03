from django.db import connection


_collection = None


def _get_collection():
    global _collection
    if _collection is None:
        _collection = connection.database["analyses"]
    return _collection

def save_analysis(snapshot: dict) -> dict:
    """Insert the immutable snapshot and return it with a string id."""
    doc = dict(snapshot)
    result = _get_collection().insert_one(doc)
    doc.pop("_id", None)
    doc["id"] = str(result.inserted_id)
    return doc