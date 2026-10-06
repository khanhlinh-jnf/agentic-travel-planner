"""Gemini adapter used only by evaluation; never falls through to OpenAI."""

from types import SimpleNamespace

from app.prompts import registry
from app.services import llm
from app.services.observability import observation, record_usage
from evals.gemini_api import CallBudget


class GeminiSUT:
    def __init__(self, api_key, model, *, max_calls=180, min_interval=6.1):
        from google import genai
        from google.genai import types

        self.client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=120_000))
        self.model = model
        self.budget = CallBudget(max_calls, min_interval)

    def parse(self, name, schema, variables, *, token_limit=None):
        from app.services.model_pipeline import execute_model_call

        prompt = registry().get(name)
        cap = min(5000, token_limit or int(prompt.config["max_completion_tokens"]))
        return execute_model_call(
            prompt,
            schema,
            variables,
            model=self.model,
            params={"max_completion_tokens": cap, "temperature": 0, "provider": "gemini"},
            call=lambda: self.generate(name, schema, variables, token_limit=token_limit),
        )

    def generate(self, name, schema, variables, *, token_limit=None):
        from google.genai import types

        prompt = registry().get(name)
        if prompt.config["response_schema"] != schema.__name__:
            raise ValueError("Prompt and Python response schema mismatch")
        messages = prompt.compile(**variables)
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part.from_text(text=m["content"])],
            )
            for m in messages
            if m["role"] != "system"
        ]
        self.budget.before_call()
        llm._record_live_call()
        with observation(
            name,
            "generation",
            model=self.model,
            metadata={"provider": "gemini", "prompt": prompt.reference()},
        ):
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        response_mime_type="application/json",
                        response_json_schema=schema.model_json_schema(),
                        max_output_tokens=min(
                            5000, token_limit or int(prompt.config["max_completion_tokens"])
                        ),
                        temperature=0,
                    ),
                )
            except Exception as exc:
                record_usage(None, model=self.model, prompt=prompt, error=type(exc).__name__)
                raise RuntimeError(f"Gemini generation failed: {type(exc).__name__}") from exc
            usage = response.usage_metadata
            normalized = (
                None
                if usage is None
                else SimpleNamespace(
                    prompt_tokens=usage.prompt_token_count or 0,
                    completion_tokens=(usage.candidates_token_count or 0)
                    + (getattr(usage, "thoughts_token_count", 0) or 0),
                    prompt_tokens_details=SimpleNamespace(
                        cached_tokens=getattr(usage, "cached_content_token_count", 0) or 0
                    ),
                )
            )
            record_usage(SimpleNamespace(usage=normalized), model=self.model, prompt=prompt)
            return schema.model_validate_json(response.text or "")

    def close(self):
        self.client.close()
