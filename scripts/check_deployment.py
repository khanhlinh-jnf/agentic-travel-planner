"""Check public readiness, mode and CORS without creating trips or calling an LLM."""

import argparse
import json
import sys
import time
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", required=True)
    parser.add_argument("--ui-url", required=True)
    args = parser.parse_args()
    api_url, ui_url = args.api_url.rstrip("/"), args.ui_url.rstrip("/")
    for value in (api_url, ui_url):
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username:
            parser.error("Use HTTP(S) origins without credentials.")
    deadline = time.monotonic() + 120
    while True:
        try:
            with urlopen(api_url + "/api/capabilities", timeout=12) as response:
                capabilities = json.load(response)
            break
        except (URLError, TimeoutError, ValueError):
            if time.monotonic() >= deadline:
                print("Backend unavailable after 120 seconds.", file=sys.stderr)
                return 1
            time.sleep(3)
    expected = {
        "llm_provider": "openai",
        "llm_model": "gpt-6-luna",
        "available_models": ["gpt-6-luna", "gpt-6.1-terra", "gemini-3.5-flash-lite"],
        "llm_mode": "live",
        "trip_persistence": "postgres",
        "travel_data_mode": "live_with_fallback",
        "hotel_provider": "serpapi_google_hotels",
    }
    if any(capabilities.get(key) != value for key, value in expected.items()):
        print("Unexpected backend modes: " + json.dumps(capabilities), file=sys.stderr)
        return 1
    preflight = Request(
        api_url + "/api/trips/start",
        method="OPTIONS",
        headers={
            "Origin": ui_url,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-visitor-id",
        },
    )
    try:
        with urlopen(preflight, timeout=12) as response:
            if response.headers.get("Access-Control-Allow-Origin") != ui_url:
                raise ValueError("CORS origin does not match the frontend")
        with urlopen(ui_url, timeout=12) as response:
            if "text/html" not in response.headers.get("Content-Type", ""):
                raise ValueError("Frontend did not return HTML")
    except (URLError, TimeoutError, ValueError):
        print("Frontend/CORS check failed. Check URLs and CORS_ORIGINS.", file=sys.stderr)
        return 1
    print("Deployment modes, frontend and CORS verified. No model calls were made.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
