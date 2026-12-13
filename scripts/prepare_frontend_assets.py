"""Fetch the four attributed destination photographs used by the React client."""

from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1] / "frontend" / "public" / "images"
PHOTOS = {
    "hero-hoi-an": ("photo-1602593053069-46bc683e4be4", 1600, 1000),
    "da-nang": ("photo-1708776480405-7ae14fe1d4c4", 900, 600),
    "phu-quoc": ("photo-1732243395944-cb3ff9311091", 900, 600),
    "tokyo": ("photo-1695500950831-1dcd862e714f", 900, 600),
}


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    for name, (photo, width, height) in PHOTOS.items():
        url = (
            f"https://images.unsplash.com/{photo}"
            f"?auto=format&fit=crop&fm=webp&w={width}&h={height}&q=82"
        )
        request = Request(url, headers={"User-Agent": "AgenticTravelPlanner/1.0"})
        with urlopen(request, timeout=30) as response:
            content = response.read()
            if "image/" not in response.headers.get("Content-Type", ""):
                raise ValueError(f"Not an image: {name}")
        (ROOT / f"{name}.webp").write_bytes(content)
        print(f"{name}: {len(content)} bytes")


if __name__ == "__main__":
    main()
