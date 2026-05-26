"""ttkbootstrap によるデスクトップGUI。"""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

import ttkbootstrap as ttk
from PIL import Image, ImageTk

from mercari_auto.ai import Listing, collect_images, generate_listing
from mercari_auto.browser import open_sell_form
from mercari_auto.config import Config, ConfigError, load_config
from mercari_auto.market import fetch_sold_median

PREVIEW_SIZE = (320, 320)


class App:
    def __init__(self, root: ttk.Window, cfg: Config) -> None:
        self.root = root
        self.cfg = cfg
        self.current_folder: Path | None = None
        self.current_listing: Listing | None = None
        self._preview_image: ImageTk.PhotoImage | None = None

        root.title("メルカリ自動出品アプリ")
        root.geometry("1100x760")

        self._build_widgets()
        self._refresh_folder_list()
        # mainloop 開始後にダイアログを表示することで、
        # OK押下後にメインウィンドウが前面に来るようにする
        root.after(200, self._show_disclaimer)

    # ---------------- UI 構築 ----------------
    def _build_widgets(self) -> None:
        outer = ttk.Frame(self.root, padding=10)
        outer.pack(fill=tk.BOTH, expand=True)

        # 左：フォルダ一覧
        left = ttk.Labelframe(outer, text="出品フォルダ一覧", padding=8)
        left.pack(side=tk.LEFT, fill=tk.Y)

        self.folder_list = tk.Listbox(left, width=28, height=30)
        self.folder_list.pack(fill=tk.Y, expand=True)
        self.folder_list.bind("<<ListboxSelect>>", self._on_folder_selected)

        ttk.Button(left, text="一覧を更新", command=self._refresh_folder_list).pack(
            fill=tk.X, pady=(6, 0)
        )
        ttk.Button(left, text="listingsフォルダを開く", command=self._open_listings_dir).pack(
            fill=tk.X, pady=(4, 0)
        )

        # 右：プレビュー＋編集
        right = ttk.Frame(outer, padding=(10, 0, 0, 0))
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.preview_label = ttk.Label(right, text="画像プレビュー", anchor=tk.CENTER)
        self.preview_label.pack(pady=(0, 8))

        form = ttk.Labelframe(right, text="出品内容（編集可）", padding=8)
        form.pack(fill=tk.BOTH, expand=True)

        ttk.Label(form, text="タイトル").grid(row=0, column=0, sticky=tk.W)
        self.title_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.title_var, width=70).grid(
            row=0, column=1, sticky=tk.EW, pady=2
        )

        ttk.Label(form, text="説明文").grid(row=1, column=0, sticky=tk.NW)
        self.desc_text = tk.Text(form, height=10, width=70, wrap=tk.WORD)
        self.desc_text.grid(row=1, column=1, sticky=tk.EW, pady=2)

        ttk.Label(form, text="価格(円)").grid(row=2, column=0, sticky=tk.W)
        self.price_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.price_var, width=15).grid(
            row=2, column=1, sticky=tk.W, pady=2
        )

        ttk.Label(form, text="カテゴリ").grid(row=3, column=0, sticky=tk.W)
        self.category_var = tk.StringVar()
        ttk.Combobox(
            form,
            textvariable=self.category_var,
            values=self.cfg.category_candidates,
            width=40,
        ).grid(row=3, column=1, sticky=tk.W, pady=2)

        ttk.Label(form, text="商品の状態").grid(row=4, column=0, sticky=tk.W)
        self.condition_var = tk.StringVar()
        from mercari_auto.ai import ITEM_CONDITIONS

        ttk.Combobox(
            form,
            textvariable=self.condition_var,
            values=ITEM_CONDITIONS,
            width=40,
        ).grid(row=4, column=1, sticky=tk.W, pady=2)

        form.columnconfigure(1, weight=1)

        # ボタン列
        btns = ttk.Frame(right, padding=(0, 10, 0, 0))
        btns.pack(fill=tk.X)
        self.use_market_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            btns,
            text="メルカリ相場を参照（生成が遅くなります）",
            variable=self.use_market_var,
        ).pack(side=tk.LEFT)
        ttk.Button(btns, text="AIで生成 / 再生成", command=self._on_generate).pack(
            side=tk.LEFT, padx=8
        )
        ttk.Button(
            btns,
            text="出品フォームを開く（最終確認は手動）",
            command=self._on_open_form,
            bootstyle="success",
        ).pack(side=tk.RIGHT)

        self.status_var = tk.StringVar(value="準備OK")
        ttk.Label(self.root, textvariable=self.status_var, anchor=tk.W).pack(
            fill=tk.X, side=tk.BOTTOM
        )

    # ---------------- 動作 ----------------
    def _show_disclaimer(self) -> None:
        messagebox.showwarning(
            "ご利用前の注意",
            "メルカリ規約上、機械的な自動出品はグレーゾーンです。\n"
            "本アプリはフォーム自動入力までを行い、最終的な「出品する」ボタンは\n"
            "必ずあなた自身でクリックしてください（半自動モード）。\n\n"
            "自己責任でご利用ください。",
        )

    def _refresh_folder_list(self) -> None:
        self.folder_list.delete(0, tk.END)
        for sub in sorted(self.cfg.listings_dir.iterdir() if self.cfg.listings_dir.exists() else []):
            if sub.is_dir():
                self.folder_list.insert(tk.END, sub.name)
        self.status_var.set(f"{self.cfg.listings_dir} を読み込みました")

    def _open_listings_dir(self) -> None:
        import os

        os.startfile(str(self.cfg.listings_dir))  # type: ignore[attr-defined]

    def _on_folder_selected(self, _event) -> None:
        sel = self.folder_list.curselection()
        if not sel:
            return
        name = self.folder_list.get(sel[0])
        folder = self.cfg.listings_dir / name
        self.current_folder = folder
        imgs = collect_images(folder)
        if imgs:
            self._show_preview(imgs[0])
            self.status_var.set(f"{name}：画像{len(imgs)}枚")
        else:
            self.status_var.set(f"{name}：画像が見つかりません")

    def _show_preview(self, path: Path) -> None:
        img = Image.open(path)
        img.thumbnail(PREVIEW_SIZE)
        self._preview_image = ImageTk.PhotoImage(img)
        self.preview_label.configure(image=self._preview_image, text="")

    def _set_form(self, listing: Listing) -> None:
        self.title_var.set(listing.title)
        self.desc_text.delete("1.0", tk.END)
        self.desc_text.insert("1.0", listing.description)
        self.price_var.set(str(listing.price))
        self.category_var.set(listing.category)
        self.condition_var.set(listing.condition)

    def _on_generate(self) -> None:
        if not self.current_folder:
            messagebox.showinfo("案内", "左のリストから出品フォルダを選択してください。")
            return
        images = collect_images(self.current_folder)
        if not images:
            messagebox.showerror("エラー", "選択フォルダに画像がありません。")
            return

        self.status_var.set("AI生成中…画像をClaudeに送信しています")
        self.root.update_idletasks()

        def worker() -> None:
            try:
                market_hint: str | None = None
                if self.use_market_var.get():
                    # 仮タイトルを軽量プロンプトで作るのは負荷が高いので、フォルダ名を検索キーに使う
                    keyword = self.current_folder.name if self.current_folder else ""
                    median = fetch_sold_median(keyword, self.cfg.browser_profile_dir, headless=True)
                    if median:
                        market_hint = f"{median}円（売却済み中央値）"

                listing = generate_listing(
                    api_key=self.cfg.anthropic_api_key,
                    model=self.cfg.anthropic_model,
                    images=images,
                    categories=self.cfg.category_candidates,
                    market_hint=market_hint,
                )
                self.current_listing = listing
                self.root.after(0, lambda: self._set_form(listing))
                self.root.after(
                    0,
                    lambda: self.status_var.set(
                        "AI生成完了。"
                        + (f" 相場参考={market_hint}" if market_hint else " 相場参照なし")
                    ),
                )
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("AI生成エラー", str(e)))
                self.root.after(0, lambda: self.status_var.set("AI生成に失敗しました"))

        threading.Thread(target=worker, daemon=True).start()

    def _gather_listing_from_form(self) -> Listing | None:
        if not self.current_folder:
            messagebox.showinfo("案内", "出品フォルダを選択してください。")
            return None
        try:
            price = int(self.price_var.get().replace(",", "").strip())
        except ValueError:
            messagebox.showerror("入力エラー", "価格は半角数字で入力してください。")
            return None
        if price < 300:
            messagebox.showerror("入力エラー", "メルカリの最低価格は300円です。")
            return None
        return Listing(
            title=self.title_var.get().strip(),
            description=self.desc_text.get("1.0", tk.END).strip(),
            price=price,
            category=self.category_var.get().strip(),
            condition=self.condition_var.get().strip(),
            images=collect_images(self.current_folder),
        )

    def _on_open_form(self) -> None:
        listing = self._gather_listing_from_form()
        if listing is None:
            return
        if not listing.title or not listing.description:
            messagebox.showerror("入力エラー", "タイトルと説明文を入力してください。")
            return
        ok = messagebox.askokcancel(
            "確認",
            "ブラウザを起動してメルカリ出品フォームに自動入力します。\n"
            "最終的な「出品する」ボタンは必ずご自身で押してください。\n\n"
            "続行しますか？",
        )
        if not ok:
            return

        self.status_var.set("ブラウザを起動中…")
        self.root.update_idletasks()

        def worker() -> None:
            try:
                open_sell_form(
                    profile_dir=self.cfg.browser_profile_dir,
                    images=listing.images,
                    title=listing.title,
                    description=listing.description,
                    price=listing.price,
                    category=listing.category,
                    condition=listing.condition,
                    shipping=self.cfg.default_shipping,
                )
                self.root.after(0, lambda: self.status_var.set("ブラウザを閉じました"))
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("ブラウザ操作エラー", str(e)))
                self.root.after(0, lambda: self.status_var.set("ブラウザ操作に失敗しました"))

        threading.Thread(target=worker, daemon=True).start()


def run_app() -> None:
    try:
        cfg = load_config()
    except ConfigError as e:
        # GUI起動前のエラーはダイアログで表示
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("設定エラー", str(e))
        return

    root = ttk.Window(themename="cosmo")
    App(root, cfg)
    root.mainloop()
