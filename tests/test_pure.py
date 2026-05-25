"""副作用のない純粋関数のユニットテスト。"""
from pathlib import Path
from textwrap import dedent

from mercari_auto.ai import _extract_json, collect_images
from mercari_auto.market import _parse_prices, median_or_none


def test_extract_json_with_fence():
    text = dedent(
        """
        ```json
        {"title": "テスト", "price": 1200}
        ```
        """
    )
    assert _extract_json(text) == {"title": "テスト", "price": 1200}


def test_extract_json_with_garbage_around():
    text = 'はい、結果です：{"a": 1} 以上です'
    assert _extract_json(text) == {"a": 1}


def test_parse_prices_skips_invalid():
    assert _parse_prices(["￥1,200", "￥980", "送料無料", "￥100,000"]) == [1200, 980, 100000]


def test_median_or_none_requires_three():
    assert median_or_none([100, 200]) is None
    assert median_or_none([100, 200, 300]) == 200


def test_collect_images_sorted(tmp_path: Path):
    (tmp_path / "b.jpg").write_bytes(b"x")
    (tmp_path / "a.png").write_bytes(b"x")
    (tmp_path / "ignore.txt").write_text("no")
    found = collect_images(tmp_path)
    assert {p.name for p in found} == {"a.png", "b.jpg"}
