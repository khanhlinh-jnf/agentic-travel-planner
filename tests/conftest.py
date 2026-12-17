import os

# Keep legacy OpenAI unit stubs deterministic, independently of the user's live provider.
os.environ["LLM_PROVIDER"] = "openai"
os.environ["LLM_MODEL"] = "gpt-6-luna"
os.environ["OPENAI_BASE_URL"] = "https://api.openai.com/v1"
os.environ["USE_MOCK_LLM"] = "true"
os.environ["USE_MOCK_TRAVEL_DATA"] = "true"
os.environ["USER_MEMORY_PATH"] = "./data/user_memory.test.json"
os.environ["LANGFUSE_ENABLED"] = "false"
os.environ["PROMPT_BACKEND"] = "local"
os.environ["PROMPT_AB_ENABLED"] = "false"
os.environ["RESPONSE_CACHE_ENABLED"] = "false"
os.environ["COST_BUDGET_ENABLED"] = "false"
# Never inherit production persistence or key pools in offline unit tests.
os.environ["DATABASE_URL"] = ""
os.environ["DATABASE_REQUIRED"] = "false"
os.environ["PUBLIC_DEMO"] = "false"
os.environ["GEMINI_API_KEYS"] = ""
