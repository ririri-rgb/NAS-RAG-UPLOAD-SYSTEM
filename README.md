# README for EDE-upload-system

## 概要
EDE-upload-system は、文書のアップロード・プレビュー・検索・LLM による解析を提供するシステムです。
主に社内向けのドキュメント管理と検索補助を目的としています。

## システム構成
- frontend: React + Vite を使用したフロントエンド
- backend: Python (FastAPI) を用いた API サーバ
- db: PostgreSQL (pgvector を利用)
- ollama: ローカル/コンテナで動作する LLM サービス
- docker-compose によるローカル開発 / 本番向け構成

## 使用技術
- Python 3.12, FastAPI, SQLAlchemy
- PostgreSQL (pgvector)
- React, Vite
- Docker / docker-compose
- Ollama (LLM)

## 起動方法（開発）
1. リポジトリをクローン
2. `.env.example` をコピーして `.env` を作成し、必要な環境変数を設定する
   ```bash
   cp .env.example .env
   # エディタで .env を編集し、SECRET 等を設定
   ```
3. Docker Compose で起動
   ```bash
   docker-compose -f docker-compose.dev.yml up --build
   ```
4. フロントエンドは `http://localhost:3000`、Backendは `http://localhost:8000` を確認

## 起動方法（本番）
- `docker-compose.prod.yml` を使用してデプロイします。.env に本番用の環境変数を設定してください。

## ディレクトリ構成（主要）
- backend/ - API サーバ実装（FastAPI）
- frontend/ - React フロントエンド
- docker/ - Dockerfile 等
- docs/ / docs_v2/ - 設計書やドキュメント
- uploads/, temp/ - アップロード一時領域（ローカル）

## 今後の課題
- シークレット管理: .env の履歴からの完全削除（BFG / git-filter-repo）とシークレット回転
- セキュリティ: 外部キーや機密データの更なるスキャン、自動化テストの追加
- 運用: 本番向けの監査ログ、バックアップ、障害対応手順の整備
- スケーリング: Ollama を複数ノード/GPU 環境での運用検討

## 注意事項
- 現在のブランチは公開準備中です。`.env` やシークレットは必ず個別に管理してください。

## ライセンス
MIT
