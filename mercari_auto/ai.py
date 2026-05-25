"""Anthropic Claude Vision を使った商品情報生成。"""
from __future__ import annotations

import base64
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

from anthropic import Anthropic

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
ITEM_CONDITIONS = [
    "新品、未使用",
    "未使用に近い",
    "目立った傷や汚れなし",
    "やや傷や汚れあり",
    "傷や汚れあり",
    "全体的に状態が悪い",
]


@dataclass
class Listing:
    """生成された出品データ。"""

    title: str = ""
    description: str = ""
    price: int = 0
    category: str = ""
    condition: str = "目立った傷や汚れなし"
    raw_reasoning: str = ""
    images: list[Path] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["images"] = [str(p) for p in self.images]
        return d


def collect_images(folder: Path) -> list[Path]:
    """フォルダ内の画像を更新日時順に集める。"""
    if not folder.is_dir():
        return []
    files = [p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXTS]
    files.sort(key=lambda p: p.stat().st_mtime)
    return files


def _encode_image(path: Path) -> dict:
    """Anthropic API 用に画像を base64 ブロックへ変換。"""
    media_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }[path.suffix.lower()]
    data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": media_type, "data": data},
    }


def _build_prompt(categories: Iterable[str], market_hint: str | None) -> str:
    cats = "、".join(categories)
    hint = (
        f"\n参考相場情報（メルカリ売却済みの値）：{market_hint}\n"
        "この相場を強く参考にして価格を決めてください。"
        if market_hint
        else ""
    )
    conditions = "、".join(ITEM_CONDITIONS)
    return f"""あなたはメルカリ出品のプロです。提供された商品画像を分析し、メルカリで売れやすい出品情報を作成してください。

【出力形式】必ず以下のJSONのみを返答してください。前後の説明や ```json などのマークダウンは付けないでください。

{{
  "title": "メルカリ向け商品タイトル（40文字以内、検索ワードを意識）",
  "description": "商品説明文（200〜400文字程度。状態・特徴・サイズ・注意事項などを箇条書き混じりで読みやすく）",
  "price": 価格を整数の円で（300円以上、9999999円以下）,
  "category": "次の中から最も近いものを1つ：{cats}",
  "condition": "次の中から1つ：{conditions}",
  "reasoning": "価格とカテゴリの根拠を1〜2行で"
}}{hint}
"""


def _extract_json(text: str) -> dict:
    """応答テキストからJSON部分を抽出してパース。"""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"AI応答からJSONを抽出できませんでした：{text[:200]}")
    return json.loads(text[start : end + 1])


def generate_listing(
    *,
    api_key: str,
    model: str,
    images: list[Path],
    categories: list[str],
    market_hint: str | None = None,
) -> Listing:
    """画像群から出品情報を生成する。"""
    if not images:
        raise ValueError("画像が1枚もありません。")

    client = Anthropic(api_key=api_key)
    content: list[dict] = [_encode_image(p) for p in images[:8]]
    content.append({"type": "text", "text": _build_prompt(categories, market_hint)})

    resp = client.messages.create(
        model=model,
        max_tokens=1500,
        messages=[{"role": "user", "content": content}],
    )
    text = "".join(block.text for block in resp.content if getattr(block, "type", "") == "text")
    parsed = _extract_json(text)

    return Listing(
        title=str(parsed.get("title", "")).strip(),
        description=str(parsed.get("description", "")).strip(),
        price=int(parsed.get("price", 0)),
        category=str(parsed.get("category", "")).strip(),
        condition=str(parsed.get("condition", "目立った傷や汚れなし")).strip(),
        raw_reasoning=str(parsed.get("reasoning", "")).strip(),
        images=images,
    )
