"""Собрать HTML-макет терминала из вывода демонстрационного запуска.

Запуск: python scripts/make_terminal_html.py
"""

from __future__ import annotations

from html import escape
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SOURCE = BASE_DIR / "demo_dry_run_output.txt"
TARGET = BASE_DIR / "docs" / "screenshots" / "terminal.html"

TEMPLATE = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>ai-cp-generator — демонстрационный запуск</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 40px;
    background: #0f1720;
    font-family: "Segoe UI", Arial, sans-serif;
  }}
  .window {{
    max-width: 1180px; margin: 0 auto;
    background: #101a24; border-radius: 12px;
    box-shadow: 0 24px 60px rgba(0,0,0,.55);
    border: 1px solid #223140; overflow: hidden;
  }}
  .bar {{
    display: flex; align-items: center; gap: 14px;
    padding: 12px 18px; background: #17232f;
    border-bottom: 1px solid #223140;
  }}
  .dots {{ display: flex; gap: 8px; }}
  .dot {{ width: 12px; height: 12px; border-radius: 50%; }}
  .red {{ background: #ff5f57; }} .yellow {{ background: #febc2e; }}
  .green {{ background: #28c840; }}
  .title {{ color: #8ba0b5; font-size: 13px; letter-spacing: .2px; }}
  pre {{
    margin: 0; padding: 22px 26px 30px;
    color: #d6e2ee; font-size: 13.5px; line-height: 1.55;
    font-family: "Cascadia Mono", Consolas, "Courier New", monospace;
    white-space: pre-wrap; word-break: break-word;
  }}
  .ok {{ color: #4ec9b0; }}
</style>
</head>
<body>
  <div class="window">
    <div class="bar">
      <div class="dots"><span class="dot red"></span><span class="dot yellow"></span><span class="dot green"></span></div>
      <div class="title">ai-cp-generator — PowerShell — python -m src.main --dry-run</div>
    </div>
    <pre>{content}</pre>
  </div>
</body>
</html>
"""


def main() -> None:
    if not SOURCE.exists():
        raise SystemExit(
            "Сначала выполните: python -m src.main --dry-run *> demo_dry_run_output.txt"
        )
    raw = SOURCE.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8-sig")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(TEMPLATE.format(content=escape(text)), encoding="utf-8")
    print(f"Создан {TARGET}")


if __name__ == "__main__":
    main()
