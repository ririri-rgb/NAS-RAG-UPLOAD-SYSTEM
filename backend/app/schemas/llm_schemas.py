# -*- coding: utf-8 -*-
"""
LLM出力検証用Pydanticスキーマ定義モジュール

Phase2-3で使用するLLM（Ollama）のJSON Structured Outputを
検証するためのPydanticモデルを定義します。

主要スキーマ:
- EntitySchema: 型付き固有表現（エンティティ）
- DocumentMetadataSchema: 文書メタデータ一括生成の出力スキーマ
- FilenameSchema: ファイル名生成の出力スキーマ
- FolderReasonSchema / FolderRecommendationSchema: フォルダ推薦理由の出力スキーマ
- RAGAnswerSchema: RAG回答の出力スキーマ
"""

from typing import List, Optional, Literal
from pydantic import BaseModel, Field


class EntitySchema(BaseModel):
    """型付き固有表現スキーマ

    文書から抽出されたエンティティ（固有表現）を
    名前と種別のペアで表現します。
    entity_typeはLiteral制約で表記揺れを防止します。
    """
    name: str = Field(..., description="文書内に実際に出現した固有表現名")
    entity_type: Literal[
        "customer", "department", "project", "product", "equipment",
        "person", "organization", "location", "other"
    ] = Field(..., description="エンティティの種別")


class DocumentMetadataSchema(BaseModel):
    """文書メタデータ一括生成スキーマ

    DocumentMetadataServiceがLLMから受け取るJSON出力の
    バリデーション用スキーマです。

    注意: metadata_versionはLLM出力対象ではなく、
    システム内部で付与されるフィールドです。
    """
    # --- 検索・RAG向けメタデータ ---
    title: str = Field(..., description="文書の適切なタイトル")
    summary: str = Field(..., description="文書の要約（100〜300文字程度）")
    keywords: List[str] = Field(
        default_factory=list,
        description="検索に使う重要キーワード。文書テーマ、技術語、業務語を中心に8〜15個程度。",
    )
    entities: List[EntitySchema] = Field(
        default_factory=list,
        description="文書内に実際に出現する固有表現。人物、組織、部署、製品、設備、場所、案件名を8〜20個程度。",
    )

    # --- 不変タグ（AI推定 / Enum制約付き）---
    department: Optional[Literal[
        "営業部", "開発部", "品質保証部", "製造部", "人事部", "総務部", "unknown"
    ]] = Field(None, description="担当部署")

    document_type: Optional[Literal[
        "報告書", "議事録", "提案書", "仕様書", "設計書", "手順書",
        "契約書", "見積書", "請求書", "マニュアル", "稟議書", "調査資料", "画像", "unknown"
    ]] = Field(None, description="文書種別")

    business_category: Optional[Literal[
        "品質管理", "設備保全", "顧客対応", "研究開発", "製造管理",
        "安全管理", "教育訓練", "購買", "unknown"
    ]] = Field(None, description="業務カテゴリ")

    confidentiality: Optional[Literal[
        "公開", "社内限定", "部門限定", "機密", "極秘"
    ]] = Field(None, description="機密区分")

    # --- 複数対応フィールド ---
    project_names: List[str] = Field(default_factory=list, description="関連するプロジェクト名の一覧")
    customer_names: List[str] = Field(default_factory=list, description="関連する顧客名・企業名の一覧")
    products_or_equipments: List[str] = Field(default_factory=list, description="関連する製品名または設備名の一覧")


class FilenameSchema(BaseModel):
    """ファイル名生成スキーマ"""
    file_name: str = Field(..., description="推論されたファイル名")


class FolderReasonSchema(BaseModel):
    """個別フォルダ推薦理由スキーマ"""
    folder_path: str = Field(..., description="推薦フォルダのパス")
    reason: str = Field(..., description="推薦理由（50文字以内）")


class FolderRecommendationSchema(BaseModel):
    """フォルダ推薦理由一括スキーマ"""
    reasons: List[FolderReasonSchema] = Field(..., description="各フォルダの推薦理由リスト")


class RAGAnswerSchema(BaseModel):
    """RAG回答出力スキーマ

    LLMのformat:json強制に対応するため、
    RAG回答もJSON Structured Outputとして返却する。
    """
    answer: str = Field(..., description="ユーザーの質問に対する回答")
    sources: List[str] = Field(default_factory=list, description="回答の根拠となった情報番号（例: ['情報 1', '情報 3']）")
