"""Run React and FastAPI together, using live Gemini with simulated travel data by default."""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def check_ports(parser: argparse.ArgumentParser, api_port: int, ui_port: int) -> None:
    if not all(1 <= port <= 65535 for port in (api_port, ui_port)):
        parser.error("Ports must be between 1 and 65535.")
    if api_port == ui_port:
        parser.error("API and UI must use different ports.")
    unavailable = []
    for name, port in (("API", api_port), ("React", ui_port)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            if os.name == "nt":
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                unavailable.append(f"{name} port {port}")
    if unavailable:
        parser.error(
            f"Cannot start: {', '.join(unavailable)} already in use or unavailable. "
            "Stop the existing server with Ctrl+C, or choose free ports, e.g. "
            "python scripts/run_local.py --api-port 8001 --ui-port 5174."
        )


def wait_until_ready(processes: list[subprocess.Popen], api_port: int, ui_port: int) -> None:
    urls = [f"http://127.0.0.1:{api_port}/health", f"http://127.0.0.1:{ui_port}"]
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if any(process.poll() is not None for process in processes):
            raise RuntimeError("A service exited during startup. Check its error output above.")
        for url in list(urls):
            try:
                with urlopen(url, timeout=0.5) as response:
                    if response.status == 200:
                        urls.remove(url)
            except (URLError, TimeoutError, OSError):
                pass
        if not urls:
            return
        time.sleep(0.25)
    raise RuntimeError("Services did not become ready within 60 seconds. Check the output above.")


def stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        # Kill only this launcher's child and its descendants, including MCP subprocesses.
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        import signal

        os.killpg(process.pid, signal.SIGTERM)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--live", action="store_true", help="Use configured model/provider modes from .env"
    )
    modes.add_argument(
        "--gemini", action="store_true", help="Live Gemini with simulated travel data (default)"
    )
    modes.add_argument(
        "--demo", action="store_true", help="Offline demo with no model API calls"
    )
    parser.add_argument("--api-port", type=int, default=8000)
    parser.add_argument("--ui-port", type=int, default=5173)
    args = parser.parse_args()
    use_gemini = not args.live and not args.demo
    if not shutil.which("node"):
        parser.error(
            "Node.js is required. Install Node.js 22 LTS and run npm install in frontend/."
        )
    vite = ROOT / "frontend" / "node_modules" / "vite" / "bin" / "vite.js"
    if not vite.exists():
        parser.error("Frontend dependencies are missing. Run npm install in frontend/ first.")
    check_ports(parser, args.api_port, args.ui_port)

    environment = os.environ.copy()
    environment["TRAVEL_API_URL"] = f"http://127.0.0.1:{args.api_port}"
    if not args.live:
        environment.update(
            USE_MOCK_LLM="true" if args.demo else "false",
            USE_MOCK_TRAVEL_DATA="true",
            LANGFUSE_ENABLED="false",
            PROMPT_BACKEND="local",
            PROMPT_AB_ENABLED="false",
            RESPONSE_CACHE_ENABLED="false",
            COST_BUDGET_ENABLED="false",
            USER_MEMORY_PATH=".cache/react-ui-memory.json",
        )
    if use_gemini:
        from dotenv import dotenv_values

        configured = dotenv_values(ROOT / ".env")
        if not any(
            environment.get(name, configured.get(name))
            for name in ("GEMINI_API_KEY", "GEMINI_API_KEYS")
        ):
            parser.error(
                "Add GEMINI_API_KEY to the repository .env, or use --demo for offline mode."
            )
        model = environment.get("LLM_MODEL", configured.get("LLM_MODEL", "")) or ""
        environment.update(
            LLM_PROVIDER="gemini",
            LLM_MODEL=model if model.startswith("gemini-") else "gemini-3.5-flash-lite",
            USE_MOCK_LLM="false",
        )
    if args.demo:
        environment.update(DATABASE_URL="", DATABASE_REQUIRED="false", PUBLIC_DEMO="false")
    processes: list[subprocess.Popen] = []
    try:
        print("Starting FastAPI and React...", flush=True)
        commands = [
            (
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(args.api_port),
                ],
                ROOT,
            ),
            (
                [
                    "node",
                    str(vite),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(args.ui_port),
                    "--strictPort",
                ],
                ROOT / "frontend",
            ),
        ]
        for command, cwd in commands:
            processes.append(
                subprocess.Popen(
                    command, cwd=cwd, env=environment, start_new_session=os.name != "nt"
                )
            )
        wait_until_ready(processes, args.api_port, args.ui_port)
        mode = (
            "live Gemini + simulated travel data" if use_gemini else
            "configured live/provider modes" if args.live else
            "offline model + simulated travel data"
        )
        print(f"\nAgentic Travel: http://127.0.0.1:{args.ui_port}", flush=True)
        print(f"API: http://127.0.0.1:{args.api_port}/docs | Mode: {mode}", flush=True)
        print("Press Ctrl+C to stop both services. Your .env is not modified.\n", flush=True)
        while all(process.poll() is None for process in processes):
            time.sleep(0.5)
        return next((process.returncode for process in processes if process.returncode), 0)
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError) as exc:
        print(f"Unable to start Agentic Travel: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        for process in reversed(processes):
            stop(process)


if __name__ == "__main__":
    raise SystemExit(main())
