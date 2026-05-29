"""メルカリ出品ページのフォーム自動入力（最終送信は人間が行う）。

jp.mercari.com/sell/create のDOM構造（2026-05確認）：
  - 画像      : input[data-testid="photo-upload"]
  - 商品名    : input[name="name"]
  - 説明文    : textarea[name="description"]
  - 配送料負担: select[name="shippingPayer"]
  - 発送元地域: select[name="shippingFromArea"]
  - 発送日数  : select[name="shippingDuration"]
  - 価格      : input[data-testid="price-text-input"] / input[name="price"]
  - 配送の方法: カスタムコンポーネント（クリックベース）
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from playwright.sync_api import Page, TimeoutError as PWTimeoutError, sync_playwright

SELL_URL = "https://jp.mercari.com/sell/create"


def _safe(fn, *args, **kwargs):
    """例外を握りつぶす補助。入力に失敗しても続行できるようにするため。"""
    try:
        fn(*args, **kwargs)
        return True
    except Exception:
        return False


def _fill(page: Page, selector: str, value: str, timeout: int = 4000) -> bool:
    """セレクターで要素を探してfill。失敗しても続行。"""
    try:
        page.locator(selector).first.fill(value, timeout=timeout)
        return True
    except Exception:
        return False


def _select(page: Page, selector: str, label: str, timeout: int = 4000) -> bool:
    """標準<select>要素にラベルテキストで値を設定。"""
    try:
        page.locator(selector).first.select_option(label=label, timeout=timeout)
        return True
    except Exception:
        return False


def _click_select_by_text(page: Page, label: str, value: str) -> bool:
    """カスタムドロップダウン用：ラベルをクリックして開き、値をクリック。"""
    try:
        loc = page.get_by_text(label, exact=False).first
        loc.scroll_into_view_if_needed(timeout=2000)
        loc.click(timeout=2000)
        page.wait_for_timeout(700)
        page.get_by_text(value, exact=False).first.click(timeout=4000)
        return True
    except Exception:
        return False


def open_sell_form(
    *,
    profile_dir: Path,
    images: Iterable[Path],
    title: str,
    description: str,
    price: int,
    category: str,
    condition: str,
    shipping: dict[str, str],
) -> None:
    """ブラウザを起動して出品フォームに入力し、最終送信は人間に委ねる。

    完了したら呼び出し側で別途ブラウザを閉じる必要は無く、本関数内では閉じない
    （人間が出品ボタンを押すまでブラウザは開きっぱなしにする）。
    """
    image_paths = [str(p) for p in images]
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            headless=False,
            locale="ja-JP",
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(SELL_URL, wait_until="domcontentloaded", timeout=60_000)

        # ログインしていない場合の検知
        try:
            page.wait_for_url("**/sell**", timeout=10_000)
        except PWTimeoutError:
            page.evaluate(
                "alert('メルカリにログインしてから、もう一度「出品フォームを開く」を押してください。"
                "このウィンドウでログインを済ませると、次回からCookieが保持されて自動化されます。')"
            )
            return

        page.wait_for_timeout(1500)

        # ── 画像アップロード ──────────────────────────────────────────
        try:
            page.locator('[data-testid="photo-upload"]').set_input_files(image_paths)
        except Exception:
            try:
                page.set_input_files('input[type="file"]', image_paths)
            except Exception:
                _safe(page.evaluate, "alert('画像アップロード欄が見つかりませんでした。手動で画像を追加してください。')")

        page.wait_for_timeout(2000)

        # 画像確認モーダルの「次へ」があればクリック（旧レイアウト対応）
        try:
            next_btn = page.get_by_role("button", name="次へ")
            next_btn.wait_for(state="visible", timeout=3000)
            next_btn.click()
            page.wait_for_timeout(2000)
        except Exception:
            pass  # 新レイアウト（モーダルなし）では不要

        # ── テキストフィールド ────────────────────────────────────────
        _fill(page, 'input[name="name"]', title)
        _fill(page, 'textarea[name="description"]', description)

        # ── 価格（「価格を設定する」ラジオ → 価格入力） ──────────────
        _safe(page.locator('[data-testid="set-price-option"]').first.check)
        _fill(page, '[data-testid="price-text-input"], input[name="price"]', str(price))

        # ── 配送（標準 <select> 要素） ────────────────────────────────
        _select(page, 'select[name="shippingPayer"]',    shipping.get("shipping_payer", ""))
        _select(page, 'select[name="shippingFromArea"]', shipping.get("shipping_from_area", ""))
        _select(page, 'select[name="shippingDuration"]', shipping.get("shipping_days", ""))

        # 配送の方法（カスタムコンポーネント）
        _click_select_by_text(page, "配送の方法", shipping.get("shipping_method", ""))

        # ── ここで停止：最終「出品する」ボタンは絶対に押さない ─────────
        _safe(
            page.evaluate,
            "alert('フォーム入力が完了しました。\\n内容を確認して、メルカリの「出品する」ボタンを"
            "ご自身で押してください。')",
        )

        # ユーザーが操作している間プロセスを保つため、ページが閉じられるまで待機
        try:
            page.wait_for_event("close", timeout=0)
        except Exception:
            pass
