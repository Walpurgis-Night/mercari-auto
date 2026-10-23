"""設定ロード。config.jsonが無ければ config.default.json からコピーする。"""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = APP_ROOT / "config.json"
DEFAULT_CONFIG_PATH = APP_ROOT / "config.default.json"


class ConfigError(RuntimeError):
    """設定に関するエラー。"""


@dataclass(frozen=True)
class Config:
    listings_dir: Path
    browser_profile_dir: Path
    anthropic_model: str
    default_shipping: dict[str, str]
    category_candidates: list[str]
    anthropic_api_key: str

    @property
    def app_root(self) -> Path:
        return APP_ROOT


def _ensure_config_file() -> dict[str, Any]:
    """config.json が無ければ default をコピーして読み込む。"""
    if not CONFIG_PATH.exists():
        if not DEFAULT_CONFIG_PATH.exists():
            raise ConfigError(
                "config.default.json が見つかりません。アプリ配布物が壊れている可能性があります。"
            )
        shutil.copy(DEFAULT_CONFIG_PATH, CONFIG_PATH)
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"config.json の読み込みに失敗しました：{e}") from e


def load_config() -> Config:
    """設定とAPIキーをロードして Config を返す。"""
    data = _ensure_config_file()
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise ConfigError(
            "環境変数 ANTHROPIC_API_KEY が設定されていません。\n"
            "このフォルダの .env に次の1行を書いてください（start.command が読み込みます）：\n"
            "  ANTHROPIC_API_KEY=sk-ant-...\n"
            "PC 全体の環境変数には入れないでください（Claude Code がログインより API キーを優先してしまうため）。"
        )

    listings_dir = (APP_ROOT / data.get("listings_dir", "listings")).resolve()
    listings_dir.mkdir(parents=True, exist_ok=True)
    profile_dir = (APP_ROOT / data.get("browser_profile_dir", ".browser_profile")).resolve()
    profile_dir.mkdir(parents=True, exist_ok=True)

    return Config(
        listings_dir=listings_dir,
        browser_profile_dir=profile_dir,
        anthropic_model=data.get("anthropic_model", "claude-sonnet-4-6"),
        default_shipping=dict(data.get("default_shipping", {})),
        category_candidates=list(data.get("category_candidates", [])),
        anthropic_api_key=api_key,
    )
