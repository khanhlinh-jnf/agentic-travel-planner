"""Live OpenAI benchmark adapters; no mock fallback and no automatic retries."""

import math
from threading import Lock
from types import SimpleNamespace

from openai import OpenAI

from app.services.cost_metrics import count_tokens
from app.services.observability import record_usage
from app.services.pricing import model_price
from evals.gemini_api import CallBudget


class LiveBudget:
    def __init__(self, *, max_calls=600, max_usd=5, min_interval=0.2):
        if max_calls < 1 or not math.isfinite(max_usd) or max_usd <= 0 or min_interval < 0:
            raise ValueError("Invalid live benchmark budget")
        self.requests = CallBudget(max_calls, min_interval)
        self.max_usd, self.reserved, self.charged = max_usd, 0.0, 0.0
        self.lock = Lock()

    @property
    def calls(self):
        return self.requests.calls

    def reserve(self, ceiling):
        with self.lock:
            if self.charged + self.reserved + ceiling > self.max_usd:
                raise RuntimeError("Live benchmark USD admission cap reached")
            self.reserved += ceiling
        try:
            self.requests.before_call()
        except Exception:
            self.settle(ceiling, 0)
            raise

    def settle(self, ceiling, actual):
        with self.lock:
            self.reserved = max(0.0, self.reserved - ceiling)
            self.charged += actual if actual is not None else ceiling


class OpenAIProvider:
    def __init__(self, api_key, model, budget, *, client=None):
        if model_price(model) is None:
            raise ValueError("Generation model needs verified pricing")
        self.client = client or OpenAI(api_key=api_key, max_retries=0, timeout=90)
        self.model, self.budget = model, budget

    def generate(self, prompt, schema, variables):
        from app.services.llm import _record_live_call

        messages = prompt.compile(**variables)
        rates = model_price(self.model)
        cap = min(5000, int(prompt.config["max_completion_tokens"]))
        # Byte ceiling rather than the approximate profiler tokenizer.
        input_ceiling = sum(len(m["content"].encode()) for m in messages)
        input_ceiling += len(str(schema.model_json_schema()).encode()) + 1024
        ceiling = (input_ceiling * rates["input"] + cap * rates["output"]) / 1e6
        self.budget.reserve(ceiling)
        _record_live_call()
        record = None
        try:
            response = self.client.chat.completions.parse(
                model=self.model,
                messages=messages,
                response_format=schema,
                max_completion_tokens=cap,
            )
            record = record_usage(response, model=self.model, prompt=prompt)
            record.update(response_id=response.id, resolved_model=response.model)
            output = response.choices[0].message.parsed
            if output is None:
                raise ValueError("No structured output (refusal or empty response)")
            return output
        except Exception as exc:
            if record is None:
                record = record_usage(
                    getattr(exc, "completion", None),
                    model=self.model,
                    prompt=prompt,
                    error=type(exc).__name__,
                )
            raise
        finally:
            self.budget.settle(ceiling, record["cost_usd"] if record else None)

    def close(self):
        self.client.close()


class OpenAIEmbedder:
    def __init__(self, provider, model="text-embedding-3-small"):
        if model_price(model) is None:
            raise ValueError("Embedding model needs verified pricing")
        self.provider, self.identity = provider, model
        self.calls, self.tokens, self.cost = 0, 0, 0.0
        self.lock = Lock()

    def embed(self, text):
        rates = model_price(self.identity)
        ceiling = (len(text.encode()) + 128) * rates["input"] / 1e6
        self.provider.budget.reserve(ceiling)
        prompt = SimpleNamespace(
            reference=lambda: {"name": "semantic_embedding", "version": 1, "source": "openai"}
        )
        record = None
        with self.lock:
            self.calls += 1
        try:
            response = self.provider.client.embeddings.create(
                model=self.identity, input=text, dimensions=768, encoding_format="float"
            )
            record = record_usage(response, model=self.identity, prompt=prompt)
            record.update(feature="semantic_embedding", response_cache="embedding")
            with self.lock:
                self.tokens += record["input_tokens"]
                self.cost = (
                    self.cost + record["cost_usd"]
                    if self.cost is not None and record["cost_usd"] is not None
                    else None
                )
            return response.data[0].embedding
        except Exception as exc:
            if record is None:
                record = record_usage(
                    None, model=self.identity, prompt=prompt, error=type(exc).__name__
                )
                record.update(
                    feature="semantic_embedding",
                    response_cache="embedding",
                    input_tokens_estimate=count_tokens(text),
                )
            with self.lock:
                self.cost = None
            raise
        finally:
            self.provider.budget.settle(ceiling, record["cost_usd"] if record else None)
