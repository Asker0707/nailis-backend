"""Локальный предпросмотр главной без Docker — для записи сцены «сайт» в рекламном ролике.

Рендерит главную, оферту и политику (templates/index.html, templates/legal/*) так же, как deploy/landing/build_landing.py (static_site=True),
но без настроек приложения (.env, база не нужны), и раздаёт его вместе со /static.

    python3 promo/preview_site.py [порт]      # по умолчанию 8095
"""
from __future__ import annotations

import http.server
import time
import sys
import types
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# сервисам отзывов и ленты из настроек нужен только BASE_DIR
config_stub = types.ModuleType("core.config")
config_stub.settings = SimpleNamespace(BASE_DIR=str(ROOT))
sys.modules["core.config"] = config_stub

from jinja2 import Environment, FileSystemLoader, select_autoescape  # noqa: E402

from services.lenta_service import list_lenta_clips  # noqa: E402
from services.testimonials import list_testimonials  # noqa: E402

TELEGRAM_URL = "https://t.me/Dyshekova_Olesia"  # как в services/course_access.py
INSTAGRAM_URL = "https://www.instagram.com/nailis.hub/"


PAGES = {"/": "index.html", "/index.html": "index.html", "/offer": "legal/offer.html", "/privacy": "legal/privacy.html"}


def render_page(template: str) -> bytes:
    env = Environment(loader=FileSystemLoader(str(ROOT / "templates")), autoescape=select_autoescape(["html"]))
    env.filters["rub"] = lambda v: f"{int(v):,}".replace(",", " ") + " ₽"
    env.filters["course_cover"] = lambda v: v or ""
    html = env.get_template(template).render(
        request=SimpleNamespace(url=SimpleNamespace(path="/")),
        user=None,
        static_site=True,
        site_url="https://olesia-nails.ru",
        asset_v=str(time.time_ns()),
        dev_live_reload=False,
        csrf_token="",
        hero_clips=list_lenta_clips(),
        testimonials=list_testimonials(include_samples=False),
        testimonials_demo=False,
        telegram_url=TELEGRAM_URL,
        instagram_url=INSTAGRAM_URL,
    )
    return html.encode("utf-8")


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):  # noqa: N802
        page = PAGES.get(self.path.split("?")[0].rstrip("/") or "/")
        if page:
            body = render_page(page)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if not self.path.startswith("/static/"):
            self.send_error(404)
            return
        super().do_GET()

    def end_headers(self):
        # предпросмотр для правок: браузер не должен держать старые CSS/JS
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8095
    print(f"http://127.0.0.1:{port}/")
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
