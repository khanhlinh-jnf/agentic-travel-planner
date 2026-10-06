"""Versioned exact response cache and a conservative, bounded semantic tier."""

import hashlib
import json
import math
import re
import sqlite3
import time
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from types import SimpleNamespace


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class SQLiteCache:
    def __init__(self, path, clock=time.time):
        self.path, self.clock = str(path), clock
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS cache "
                "(key TEXT PRIMARY KEY, namespace TEXT, payload TEXT, expires REAL)"
            )
            db.execute("CREATE INDEX IF NOT EXISTS cache_namespace ON cache(namespace)")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def get(self, key):
        with self.connect() as db:
            row = db.execute("SELECT payload,expires FROM cache WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row and row[1] > self.clock() else None

    def put(self, key, namespace, payload, ttl):
        with self.connect() as db:
            db.execute("DELETE FROM cache WHERE expires<=?", (self.clock(),))
            db.execute(
                "INSERT OR REPLACE INTO cache VALUES (?,?,?,?)",
                (key, namespace, canonical(payload), self.clock() + ttl),
            )
            db.execute(
                "DELETE FROM cache WHERE key IN (SELECT key FROM cache WHERE namespace=? "
                "ORDER BY expires DESC LIMIT -1 OFFSET 500)",
                (namespace,),
            )

    def candidates(self, namespace):
        with self.connect() as db:
            rows = db.execute(
                "SELECT payload FROM cache WHERE namespace=? AND expires>? "
                "ORDER BY expires DESC LIMIT 500",
                (namespace, self.clock()),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]


class RedisCache:
    def __init__(self, url, client=None):
        if client is None:
            import redis

            client = redis.Redis.from_url(
                url, decode_responses=True, socket_timeout=2, socket_connect_timeout=2
            )
        self.client = client

    def get(self, key):
        raw = self.client.get("travel:response:" + key)
        return json.loads(raw) if raw is not None else None

    def put(self, key, namespace, payload, ttl):
        entry, index = "travel:response:" + key, "travel:response:index:" + namespace
        with self.client.pipeline(transaction=True) as pipe:
            pipe.set(entry, canonical(payload), ex=ttl)
            pipe.zadd(index, {entry: time.time()})
            pipe.expire(index, ttl)
            pipe.zremrangebyrank(index, 0, -501)
            pipe.execute()

    def candidates(self, namespace):
        keys = self.client.zrevrange("travel:response:index:" + namespace, 0, 499)
        return [json.loads(raw) for raw in self.client.mget(keys) if raw] if keys else []


def plain(text):
    text = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    return " ".join(
        re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c)))
    )


def semantic_scope(name, variables):
    """Allow only a closed subset of standalone intake; unparsed intent abstains."""
    if name != "trip_intake" or variables.get("current_request", "{}") != "{}":
        return None
    text = variables.get("user_message", "")
    normalized = plain(text)
    if re.search(
        r"\d|\b(?:khong|doi|giu|con|truoc|sau|ngay|dem|tuan|thang|nam|mai|"
        r"mot|hai|ba|bon|nam|sau|bay|tam|chin|muoi|tren|cu|tie[pn])\b",
        normalized,
    ):
        return None
    allowed = set(
        "toi minh muon di du lich tu den tp hcm ho chi minh sai gon ha noi da nang "
        "phu quoc tokyo narita thich bien an uong do am thuc van hoa mua sam chill "
        "thu gian nhe nhang lich day nhieu diem tan dung va voi chuyen lap ke hoach "
        "cho xin hay vui long giup toi".split()
    )
    if set(normalized.split()) - allowed:
        return None
    from app.services.llm import heuristic_trip_patch

    patch = heuristic_trip_patch(text)
    if not patch.origin or not patch.destination:
        return None
    # The fallback parser scans cities in a fixed order. Independently verify
    # direction so reversed routes cannot share a semantic namespace.
    cities = {
        "tp hcm": "hcm",
        "ho chi minh": "hcm",
        "ha noi": "han",
        "da nang": "dad",
        "phu quoc": "pqc",
        "tokyo": "tyo",
    }
    route = re.search(r"\btu (.+?) (?:den|di) (.+)", normalized)
    if not route or route[1] not in cities:
        return None
    destinations = [city for city in cities if route[2] == city or route[2].startswith(city + " ")]
    if len(destinations) != 1:
        return None
    mentions = re.findall(r"\b(?:" + "|".join(cities) + r")\b", normalized)
    if len(mentions) != 2:
        return None
    if (cities[route[1]], cities[destinations[0]]) != (
        cities.get(plain(patch.origin)),
        cities.get(plain(patch.destination)),
    ):
        return None
    guard = patch.model_dump(
        mode="json", exclude={"free_text_constraints", "date_is_ambiguous"}, exclude_none=True
    )
    context = {key: value for key, value in variables.items() if key != "user_message"}
    return {"guard": guard, "context": context}


class LexicalEmbedder:
    """Deterministic offline proxy; not a trained semantic model."""

    identity = "lexical-hash-proxy-v1"

    def embed(self, text):
        stop = set(
            "toi minh muon di du lich tu den thich va voi xin hay vui long giup cho lap "
            "ke hoach chuyen".split()
        )
        vector = [0.0] * 512
        for word in plain(text).split():
            if word not in stop:
                index = int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % len(vector)
                vector[index] += 1
        return vector


class GeminiEmbedder:
    def __init__(self, api_key, model="gemini-embedding-001", budget=None):
        from google import genai
        from google.genai import types

        self.client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=15_000))
        self.identity, self.budget = model, budget
        self.calls = 0

    def embed(self, text):
        from google.genai import types

        from app.services.observability import record_usage

        if self.budget:
            self.budget.before_call()
        self.calls += 1
        error = None
        try:
            response = self.client.models.embed_content(
                model=self.identity,
                contents=text,
                config=types.EmbedContentConfig(
                    task_type="SEMANTIC_SIMILARITY", output_dimensionality=768
                ),
            )
            return response.embeddings[0].values
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            # This endpoint exposes no billable token usage. Keep its spend
            # unknown instead of presenting a semantic hit as free overall.
            prompt = SimpleNamespace(
                reference=lambda: {"name": "semantic_embedding", "version": 1, "source": "gemini"}
            )
            record = record_usage(None, model=self.identity, prompt=prompt, error=error)
            record.update(response_cache="embedding", feature="semantic_embedding")

    def close(self):
        self.client.close()


def cosine(left, right):
    if len(left) != len(right) or not left:
        return -1.0
    norm = math.sqrt(sum(x * x for x in left) * sum(x * x for x in right))
    return sum(a * b for a, b in zip(left, right, strict=True)) / norm if norm else -1.0


def semantic_output_matches(result, safe):
    return (
        not result.date_is_ambiguous
        and result.model_dump(
            mode="json", exclude={"free_text_constraints", "date_is_ambiguous"}, exclude_none=True
        )
        == safe["guard"]
    )


@dataclass
class CacheOutcome:
    layer: str = "miss"
    similarity: float | None = None
    matched_text: str | None = None
    error: str | None = None


class ResponseCache:
    def __init__(self, store, *, ttl=86400, embedder=None, threshold=0.93):
        if ttl < 1 or not 0.9 <= threshold <= 1:
            raise ValueError("Invalid cache TTL or semantic threshold")
        self.store, self.ttl = store, ttl
        self.embedder, self.threshold = embedder, threshold
        self.locks = [RLock() for _ in range(256)]

    def execute(self, prompt, schema, variables, *, model, params, user_scope, call):
        lock_key = digest({"prompt": prompt.name, "variables": variables, "scope": user_scope})
        with self.locks[int(lock_key[:4], 16) % len(self.locks)]:
            return self._execute(
                prompt,
                schema,
                variables,
                model=model,
                params=params,
                user_scope=user_scope,
                call=call,
            )

    def _execute(self, prompt, schema, variables, *, model, params, user_scope, call):
        artifact = {"messages": prompt.messages, "config": prompt.config}
        identity = {
            "scope": user_scope,
            "prompt": prompt.name,
            "version": prompt.version,
            "artifact": digest(artifact),
            "model": model,
            "params": params,
            "schema": schema.model_json_schema(),
        }
        key = digest({**identity, "messages": prompt.compile(**variables)})
        outcome, vector, namespace = CacheOutcome(), None, ""
        safe = semantic_scope(prompt.name, variables) if self.embedder else None
        try:
            entry = self.store.get(key)
            if entry is not None:
                return schema.model_validate(entry["output"]), CacheOutcome("exact")
            if safe:
                namespace = digest({**identity, **safe, "embedding": self.embedder.identity})
                vector = self.embedder.embed(variables["user_message"])
                matches = [
                    (cosine(vector, entry["vector"]), entry)
                    for entry in self.store.candidates(namespace)
                    if entry.get("vector")
                ]
                score, entry = max(matches, key=lambda item: item[0], default=(-1, None))
                if score >= self.threshold:
                    result = schema.model_validate(entry["output"])
                    if not semantic_output_matches(result, safe):
                        raise ValueError("Cached extraction disagrees with semantic guard")
                    result = result.model_copy(
                        update={"free_text_constraints": [variables["user_message"]]}
                    )
                    return result, CacheOutcome("semantic", score, entry["text"])
        except Exception as exc:
            outcome.error = type(exc).__name__
        result = call()
        if result is not None:
            entry = {"output": result.model_dump(mode="json")}
            if vector is not None and namespace and semantic_output_matches(result, safe):
                entry.update(vector=vector, text=variables["user_message"])
            try:
                self.store.put(key, namespace, entry, self.ttl)
            except Exception as exc:
                outcome.error = type(exc).__name__
        return result, outcome
