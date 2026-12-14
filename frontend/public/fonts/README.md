# Bundled fonts

The interface uses complete Be Vietnam Pro TTF faces (400, 500, 600, 700) from the official Google Fonts `ofl/bevietnampro` directory, with `OFL-BeVietnamPro.txt`. Lora remains the destination heading typeface. All faces are self-hosted; source URLs and SHA-256 hashes are recorded in `manifest.json`. The rebuild script also preserves the earlier Manrope assets for existing consumers.

Lora (400 normal and italic) and Manrope (400, 500, 600, 700 normal) are complete self-hosted WOFF faces, generated from the upstream Google Fonts variable TTFs. Their SIL Open Font Licenses are included alongside the fonts. Source URLs and SHA-256 hashes are recorded in `manifest.json`.

Do not replace these files with isolated Latin/Vietnamese subsets. The original Instrument Serif files lack Vietnamese glyphs; even split font files with precomposed Vietnamese coverage can cause browser fallback when a base letter and combining marks cross subset boundaries. The complete faces preserve both NFC and NFD rendering in one typeface.

Rebuild from the repository root with `python scripts/prepare_frontend_fonts.py` (requires the development-only `fontTools` package and internet access). The running application does not require Python fontTools or a font CDN.
