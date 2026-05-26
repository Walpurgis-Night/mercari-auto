# メルカリ自動出品アプリ

[![Unit Tests](https://github.com/Walpurgis-Night/mercari-auto/actions/workflows/test.yml/badge.svg)](https://github.com/Walpurgis-Night/mercari-auto/actions/workflows/test.yml)

商品画像をフォルダに入れるだけで、AIがタイトル・説明文・価格・カテゴリを生成し、
GUIで確認・編集してメルカリの出品フォームに自動入力するデスクトップアプリです。

## 重要な注意（必読）

- メルカリの利用規約上、機械的な自動出品はグレーです。本アプリは **「フォームを自動入力するところまで」** を行い、**最終的な「出品する」ボタンは人間が押す半自動モード** を既定としています。
- 商用や大量出品には使わず、自己責任での個人利用にとどめてください。

## セットアップ（Windows 11）

```powershell
cd C:\Claude\apps\mercari-auto
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
```

環境変数を設定（PowerShell・ユーザー環境）：

```powershell
[Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", "sk-ant-...", "User")
```

## 使い方

1. `listings/` の下に **1商品＝1サブフォルダ** を作り、商品画像（JPG/PNG）を入れる
   例：`listings/my-camera/IMG_0001.jpg`, `IMG_0002.jpg`
2. アプリを起動：`python -m mercari_auto`
3. フォルダ一覧から商品を選び「AIで生成」→ 内容を確認・編集
4. 「出品フォームを開く」を押すとブラウザが立ち上がりメルカリの出品ページにフォーム自動入力
5. 内容を最終確認して **自分の手で「出品する」を押す**

## 設定

`config.json` を編集すると配送・状態のデフォルトを変更できます。
初回起動時にテンプレートが自動生成されます。
