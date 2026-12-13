"""Safe provider errors, shared by the model adapter and HTTP boundary."""


class LLMProviderError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 502, completion=None):
        super().__init__(message)
        self.status_code = status_code
        self.completion = completion


class LLMConfigurationError(LLMProviderError):
    def __init__(self, message: str):
        super().__init__(message, status_code=503)


class ModelOutputLimitError(RuntimeError):
    def __init__(self, completion):
        super().__init__("Gemini output token limit reached")
        self.completion = completion
