"""One shared request cap and pacing policy for SUT generations and judgments."""

from threading import Lock
from time import monotonic, sleep


class CallBudget:
    def __init__(self, max_calls=180, min_interval=6.1):
        self.max_calls = max_calls
        self.min_interval = min_interval
        self.calls = 0
        self.last_call = 0.0
        self.lock = Lock()

    def before_call(self):
        with self.lock:
            if self.calls >= self.max_calls:
                raise RuntimeError("Evaluation API-call cap reached")
            delay = self.min_interval - (monotonic() - self.last_call)
            if delay > 0:
                sleep(delay)
            self.calls += 1
            self.last_call = monotonic()
