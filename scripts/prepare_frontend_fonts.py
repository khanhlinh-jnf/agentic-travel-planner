"""Build self-hosted, complete WOFF faces; requires fontTools only when rebuilding."""

import hashlib
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1] / "frontend" / "public" / "fonts"
BASE = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FAMILIES = [
    ("lora", "Lora%5Bwght%5D.ttf", "lora", [400]),
    ("lora", "Lora-Italic%5Bwght%5D.ttf", "lora-italic", [400]),
    ("manrope", "Manrope%5Bwght%5D.ttf", "manrope", [400, 500, 600, 700]),
]


def fetch(url):
    request = Request(url, headers={"User-Agent": "AgenticTravelPlanner-FontBuild/1.0"})
    with urlopen(request, timeout=30) as response:
        return response.read()


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for family, filename, stem, weights in FAMILIES:
        source_url = BASE + family + "/" + filename
        source = fetch(source_url)
        for weight in weights:
            original = TTFont(io.BytesIO(source))
            font = instantiateVariableFont(original, {"wght": weight}, inplace=False)
            font.flavor = "woff"
            destination = ROOT / f"{stem}-{weight}.woff"
            font.save(destination)
            manifest.append(
                {
                    "file": destination.name,
                    "source_url": source_url,
                    "source_sha256": hashlib.sha256(source).hexdigest(),
                    "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
                }
            )
            print(f"{destination.name}: {destination.stat().st_size} bytes")
    for family in {item[0] for item in FAMILIES}:
        (ROOT / f"{family}-OFL.txt").write_bytes(fetch(BASE + family + "/OFL.txt"))
    for weight, name in [(400, "Regular"), (500, "Medium"), (600, "SemiBold"), (700, "Bold")]:
        source_url = BASE + "bevietnampro/BeVietnamPro-" + name + ".ttf"
        data = fetch(source_url)
        font = TTFont(io.BytesIO(data))
        assert ord("Đ") in font.getBestCmap() and ord("ẵ") in font.getBestCmap()
        destination = ROOT / f"be-vietnam-pro-{weight}.ttf"
        destination.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        manifest.append(
            {
                "file": destination.name,
                "source_url": source_url,
                "source_sha256": digest,
                "sha256": digest,
            }
        )
    (ROOT / "OFL-BeVietnamPro.txt").write_bytes(fetch(BASE + "bevietnampro/OFL.txt"))
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
