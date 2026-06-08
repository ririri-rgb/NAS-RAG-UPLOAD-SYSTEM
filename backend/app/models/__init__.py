# -*- coding: utf-8 -*-
"""
データモデルパッケージ

SQLAlchemyのORMモデル定義を格納します。
各モジュールはデータベーステーブルに対応するモデルクラスを定義します。

モジュール一覧:
- user.py: ユーザー・ロール・権限に関するモデル
- document.py: 文書メタデータモデル
- chunk.py: 文書チャンク（分割テキスト）モデル
- document_embedding.py: 文書ベクトル埋め込み（Mean Pooling）モデル
- tag.py: 動的タグ・静的タグモデル
- task.py: 非同期処理タスクモデル
- similarity_history.py: 類似度検索履歴モデル
- llm_cache.py: LLM応答キャッシュモデル
"""
