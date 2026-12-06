"""Lightweight async in-memory MongoDB-compatible store for local dev when mongod is absent."""
import copy
import re
from typing import Any


class _Result:
    def __init__(self, matched=0, deleted=0):
        self.matched_count = matched
        self.deleted_count = deleted


class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key_or_list, direction=1):
        if isinstance(key_or_list, list):
            for key, dir_ in reversed(key_or_list):
                self._docs.sort(key=lambda d: str(d.get(key) or ""), reverse=(dir_ == -1))
        elif isinstance(key_or_list, str):
            self._docs.sort(key=lambda d: str(d.get(key_or_list) or ""), reverse=(direction == -1))
        return self

    def skip(self, n: int):
        self._docs = self._docs[n:]
        return self

    def limit(self, n: int):
        self._docs = self._docs[:n]
        return self

    async def to_list(self, n: int):
        return [copy.deepcopy(d) for d in self._docs[:n]]

    def __aiter__(self):
        self._iter = iter([copy.deepcopy(d) for d in self._docs])
        return self

    async def __anext__(self):
        try:
            return next(self._iter)
        except StopIteration:
            raise StopAsyncIteration


def _get_nested(doc: dict, path: str) -> Any:
    cur = doc
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


def _matches(doc: dict, query: dict) -> bool:
    if not query:
        return True
    for k, v in query.items():
        if k == "$or":
            if not any(_matches(doc, sub) for sub in v):
                return False
            continue
        if k == "$and":
            if not all(_matches(doc, sub) for sub in v):
                return False
            continue
        cur = _get_nested(doc, k)
        if isinstance(v, dict):
            if "$in" in v and cur not in v["$in"]:
                return False
            if "$nin" in v and cur in v["$nin"]:
                return False
            if "$ne" in v and cur == v["$ne"]:
                return False
            if "$gte" in v and (cur is None or cur < v["$gte"]):
                return False
            if "$regex" in v:
                flags = re.IGNORECASE if "i" in (v.get("$options") or "") else 0
                if cur is None or not re.search(v["$regex"], str(cur), flags):
                    return False
        else:
            if cur != v:
                return False
    return True


def _apply_proj(doc: dict, proj: dict | None) -> dict:
    d = copy.deepcopy(doc)
    if not proj:
        return d
    if proj.get("_id") == 0:
        d.pop("_id", None)
    return d


class InMemoryCollection:
    def __init__(self):
        self.docs: list[dict] = []

    async def find_one(self, query=None, projection=None, sort=None):
        items = [d for d in self.docs if _matches(d, query or {})]
        if sort:
            for key, dir_ in reversed(sort):
                items.sort(key=lambda d: str(d.get(key) or ""), reverse=(dir_ == -1))
        return _apply_proj(items[0], projection) if items else None

    def find(self, query=None, projection=None):
        items = [_apply_proj(d, projection) for d in self.docs if _matches(d, query or {})]
        return _Cursor(items)

    async def count_documents(self, query=None, limit=None):
        n = sum(1 for d in self.docs if _matches(d, query or {}))
        return min(n, limit) if limit is not None else n

    async def distinct(self, field: str, query=None):
        vals = set()
        for d in self.docs:
            if _matches(d, query or {}):
                v = _get_nested(d, field)
                if v is not None:
                    vals.add(v)
        return list(vals)

    async def insert_one(self, doc: dict):
        self.docs.append(copy.deepcopy(doc))

    async def update_one(self, query: dict, update: dict, upsert: bool = False):
        for d in self.docs:
            if _matches(d, query):
                if "$set" in update:
                    d.update(copy.deepcopy(update["$set"]))
                if "$addToSet" in update:
                    for k, val in update["$addToSet"].items():
                        lst = d.setdefault(k, [])
                        if val not in lst:
                            lst.append(copy.deepcopy(val))
                return _Result(matched=1)
        if upsert:
            new_doc = copy.deepcopy(query)
            if "$setOnInsert" in update:
                new_doc.update(copy.deepcopy(update["$setOnInsert"]))
            if "$set" in update:
                new_doc.update(copy.deepcopy(update["$set"]))
            self.docs.append(new_doc)
            return _Result(matched=1)
        return _Result(matched=0)

    async def update_many(self, query: dict, update: dict):
        n = 0
        for d in self.docs:
            if _matches(d, query):
                if "$set" in update:
                    d.update(copy.deepcopy(update["$set"]))
                n += 1
        return _Result(matched=n)

    async def delete_one(self, query: dict):
        for i, d in enumerate(self.docs):
            if _matches(d, query):
                self.docs.pop(i)
                return _Result(deleted=1)
        return _Result(deleted=0)

    async def find_one_and_update(self, query: dict, update: dict, upsert: bool = False, projection=None, return_document=None):
        await self.update_one(query, update, upsert=upsert)
        return await self.find_one(query, projection)

    def aggregate(self, pipeline: list):
        return _Cursor([])


class InMemoryDatabase:
    def __init__(self):
        self._cols: dict[str, InMemoryCollection] = {}

    def __getattr__(self, name: str) -> InMemoryCollection:
        return self._cols.setdefault(name, InMemoryCollection())

    def __getitem__(self, name: str) -> InMemoryCollection:
        return self._cols.setdefault(name, InMemoryCollection())
