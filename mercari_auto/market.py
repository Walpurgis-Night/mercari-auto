"""メルカリの売却済み相場をPlaywrightで取得する補助モジュール。

DOM構造変更に弱いため、失敗しても None を返してAI推定にフォールバックする方針。
"""
from __future__ import annotations

import re
import statistics
from pathlib import Path
from typing import Optional

from playwright.sync_api import sync_playwright


def _parse_prices(texts: list[str]) -> list[int]:
    """'￥1,200' などの文字列から整数の価格を抽出する純粋関数。"""
    prices: list[int] = []
    for t in texts:
        m = re.search(r"[\d,]{3,}", t.replace("￥", "").replace("¥", ""))
        if not m:
            continue
        try:
            v = int(m.group(0).replace(",", ""))
        except ValueError:
            continue
        if 100 <= v <= 9_999_999:
            prices.append(v)
    return prices


def median_or_none(prices: list[int]) -> Optional[int]:
    """中央値（最低3件必要）。"""
    if len(prices) < 3:
        return None
    return int(statistics.median(prices))


def fetch_sold_median(
    keyword: str,
    profile_dir: Path,
    *,
    max_items: int = 20,
    headless: bool = True,
) -> Optional[int]:
    """売却済み商品の価格中央値を返す。失敗時は None。"""
    keyword = keyword.strip()
    if not keyword:
        return None

    url = (
        "https://jp.mercari.com/search?keyword="
        + keyword.replace(" ", "%20")
        + "&status=sold_out"
    )
    try:
        with sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                headless=headless,
                locale="ja-JP",
            )
            page = ctx.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            page.wait_for_timeout(2500)
            nodes = page.locator('[data-testid="price"]')
            texts: list[str] = []
            count = min(nodes.count(), max_items)
            for i in range(count):
                try:
                    texts.append(nodes.nth(i).inner_text(timeout=2000))
                except Exception:
                    continue
            ctx.close()
        return median_or_none(_parse_prices(texts))
    except Exception:
        return None
