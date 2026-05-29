"""メルカリ出品ページのフォーム自動入力（最終送信は人間が行う）。

メルカリ側のDOMは変更されやすいので、ラベル名・placeholder・data-testid 等の
複数の手段でロケータを取得する。失敗してもユーザーが手で入れられる状態で残す。
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from playwright.sync_api import Page, TimeoutError as PWTimeoutError, sync_playwright

SELL_URL = "https://jp.mercari.com/sell"


def _safe(fn, *args, **kwargs):
    """例外を握りつぶす補助。入力に失敗しても続行できるようにするため。"""
    try:
        fn(*args, **kwargs)
        return True
    except Exception:
        return False


def _fill_by_label(page: Page, label: str, value: str) -> bool:
    """get_by_label 優先。失敗したら placeholder で試す。"""
    try:
        page.get_by_label(label, exact=False).first.fill(value, timeout=3000)
        return True
    except Exception:
        try:
            page.get_by_placeholder(label, exact=False).first.fill(value, timeout=3000)
            return True
        except Exception:
            return False


def _select_by_label(page: Page, label: str, value: str) -> bool:
    """ラベル→クリックでドロップダウンを開き、value のテキストを選ぶ。"""
    try:
        # ラジオ/プルダウンのどちらもありうるため、まずラベル要素を見つけてから近接ボタンを探す
        loc = page.get_by_text(label, exact=False).first
        loc.scroll_into_view_if_needed(timeout=2000)
        loc.click(timeout=2000)
        page.get_by_text(value, exact=False).first.click(timeout=3000)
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

        # ログインしていない場合の検知。/login にリダイレクトされたら案内を出して終了
        try:
            page.wait_for_url("**/sell**", timeout=10_000)
        except PWTimeoutError:
            page.evaluate(
                "alert('メルカリにログインしてから、もう一度「出品フォームを開く」を押してください。"
                "このウィンドウでログインを済ませると、次回からCookieが保持されて自動化されます。')"
            )
            return

        # 画像アップロード
        try:
            page.set_input_files('input[type="file"]', image_paths)
        except Exception:
            _safe(page.evaluate, "alert('画像アップロード欄が見つかりませんでした。手動で画像を追加してください。')")

        page.wait_for_timeout(2000)

        # 画像確認モーダルの「次へ」をクリックしてフォームページへ遷移
        try:
            next_btn = page.get_by_role("button", name="次へ")
            next_btn.wait_for(state="visible", timeout=8000)
            next_btn.click()
            page.wait_for_timeout(2000)  # フォームページの描画を待つ
        except Exception:
            pass  # モーダルが出なかった場合（UIが変わった等）は続行

        # 各項目を入力（失敗してもUIに残るので人間が補えるようにする）
        _fill_by_label(page, "商品名", title)
        _fill_by_label(page, "商品の説明", description)

        # カテゴリ・状態・配送
        _select_by_label(page, "カテゴリー", category)
        _select_by_label(page, "商品の状態", condition)
        _select_by_label(page, "配送料の負担", shipping.get("shipping_payer", ""))
        _select_by_label(page, "配送の方法", shipping.get("shipping_method", ""))
        _select_by_label(page, "発送元の地域", shipping.get("shipping_from_area", ""))
        _select_by_label(page, "発送までの日数", shipping.get("shipping_days", ""))

        # 価格
        _fill_by_label(page, "販売価格", str(price))

        # ここで停止：最終「出品する」ボタンは絶対に押さない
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
