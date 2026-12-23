#!/usr/bin/env python3
"""Builds the static demo page (GitHub Pages) from demo/data/demo_data.json.

    env -u PYTHONPATH .venv/bin/python demo/build_static.py      ->  docs/demo/index.html

Single self-contained file (data embedded; Plotly from a CDN). Same logic as demo/core.py, ported to JavaScript.
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import project_info as PI  # noqa: E402
data = json.loads((ROOT / "demo" / "data" / "demo_data.json").read_text(encoding="utf-8"))
data["info"] = dict(summary=PI.SUMMARY, flow=PI.FLOW, new=PI.NEW_IN_FINAL, notes=PI.NOTES, sql=PI.SQL)
payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

SITE = Path(__file__).resolve().parent / "site"
HTML = ("<!doctype html><html lang=\"tr\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        "<title>Hava Trafik Analizi: MobilityDB ile İstanbul Hava Sahasında Zaman-Uzamsal Sorgulama</title>"
        "<link rel=\"icon\" href=\"data:,\"><meta name=\"description\" content=\"MobilityDB ve ST-SQL ile İstanbul hava sahasında zaman-uzamsal sorgulama, görselleştirme ve güvenlik/gürültü analizi: etkileşimli demo.\">"
        "<link rel=\"preconnect\" href=\"https://fonts.googleapis.com\"><link rel=\"preconnect\" href=\"https://fonts.gstatic.com\" crossorigin>"
        "<link href=\"https://fonts.googleapis.com/css2?family=Roboto:wght@400;500&family=Roboto+Mono:wght@400;500&display=swap\" rel=\"stylesheet\">"
        "<script src=\"https://cdn.plot.ly/plotly-2.35.2.min.js\"></script><style>" + (SITE / "style.css").read_text(encoding="utf-8") + "</style></head><body>"
        + (SITE / "body.html").read_text(encoding="utf-8").replace("@@PANELS@@", (SITE / "panels.html").read_text(encoding="utf-8"))
        + "<script>" + (SITE / "app.js").read_text(encoding="utf-8") + "</script></body></html>")
out = ROOT / "docs" / "demo" / "index.html"
out.parent.mkdir(parents=True, exist_ok=True)
import shutil; shutil.copy(ROOT / "demo" / "assets" / "cpa_overview.png", out.parent / "cpa_overview.png")
out.write_text(HTML.replace("__DATA__", payload), encoding="utf-8")

print("yazıldı", out, f"{out.stat().st_size/1e3:.0f} kB")
