"""Bundle synthetic fixtures and the dashboard for a no-install reviewer demo."""

import json

from assistant import ROOT
from dashboard import WEB, analyze


def build():
    fixtures = {}
    for folder, files in {
        "samples": ["1", "2", "3"],
        "examples": ["thai", "conflict", "review", "skip"],
    }.items():
        paths = [ROOT / folder / (name + ".eml") for name in files]
        fixtures[folder] = analyze([(p.name, p.read_bytes()) for p in paths])
    for step, indices in enumerate(((0,), (0, 2), (0, 2, 1)), 1):
        paths = [ROOT / "samples" / f"{i + 1}.eml" for i in indices]
        fixtures[f"step{step}"] = analyze([(p.name, p.read_bytes()) for p in paths])
    data = json.dumps(fixtures, ensure_ascii=False).replace("<", "\\u003c")
    page = (WEB / "index.html").read_text(encoding="utf8")
    css = (WEB / "style.css").read_text(encoding="utf8")
    js = (WEB / "app.js").read_text(encoding="utf8")
    page = page.replace(
        '<link rel="stylesheet" href="/style.css">', f"<style>{css}</style>"
    )
    page = page.replace(
        '<script src="/app.js"></script>',
        f"<script>const bundled={data};\n{js}</script>",
    )
    (ROOT / "START.html").write_text(page, encoding="utf8")


if __name__ == "__main__":
    build()
