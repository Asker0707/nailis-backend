"""Сборка статического сайта без Docker: запускает build_landing.py на самом компьютере.

    python3 deploy/landing/build_host.py --site-url https://olesia-nails.ru [другие аргументы build_landing.py]

Нужен только jinja2. Модулям приложения для сборки нужны лишь пути и ссылки, поэтому то,
что тянет базу данных и FastAPI, здесь подменяется заглушками; ссылки на Telegram и
Instagram берутся из services/course_access.py, чтобы не расходиться с приложением.
publish_github.sh и deploy.sh вызывают этот скрипт сами, если контейнер web не запущен.
"""
from __future__ import annotations

import re
import runpy
import sys
import types
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def stub(name: str, **attrs) -> None:
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module


source = (ROOT / "services" / "course_access.py").read_text(encoding="utf-8")
links = dict(re.findall(r'^(TELEGRAM_BUY_URL|INSTAGRAM_URL)\s*=\s*"([^"]+)"', source, flags=re.M))

stub("core.config", settings=SimpleNamespace(BASE_DIR=str(ROOT)))
stub("fastapi.templating", Jinja2Templates=object)
stub("auth.csrf", get_request_csrf_token=lambda *_args, **_kw: "")
stub("services.course_access", **links)

sys.argv = [str(ROOT / "deploy" / "landing" / "build_landing.py"), *sys.argv[1:]]
runpy.run_path(sys.argv[0], run_name="__main__")
