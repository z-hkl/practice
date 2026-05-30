from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class AppError(Exception):
    def __init__(self, text: str, code: str = "APP_ERROR") -> None:
        self.text = text
        self.code = code
        super().__init__(text)


class AuthError(AppError):
    def __init__(self, text: str = "Требуется авторизация") -> None:
        super().__init__(text, "AUTH")


@dataclass
class Config:
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_pass: str
    logs_dir: Path
    logs_mask: str
    host: str
    port: int
    secret: str


def load_config(path: str | None = None) -> Config:
    cfg_file = Path(path).resolve() if path else ROOT / "config.json"
    if not cfg_file.exists():
        raise AppError(f"Не найден config.json: {cfg_file}")
    data = json.loads(cfg_file.read_text(encoding="utf-8"))
    try:
        logs_dir = (ROOT / data["logs"]["dir"]).resolve()
        logs_dir.mkdir(parents=True, exist_ok=True)
        return Config(
            db_host=str(data["database"]["host"]),
            db_port=int(data["database"]["port"]),
            db_name=str(data["database"]["name"]),
            db_user=str(data["database"]["user"]),
            db_pass=str(data["database"]["password"]),
            logs_dir=logs_dir,
            logs_mask=str(data["logs"]["mask"]),
            host=str(data["web"]["host"]),
            port=int(data["web"]["port"]),
            secret=str(data["web"]["secret"]),
        )
    except Exception as err:
        raise AppError(f"Ошибка конфигурации: {err}") from err
