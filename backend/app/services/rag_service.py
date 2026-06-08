# -*- coding: utf-8 -*-
"""
RAGService - 検索拡張生成（RAG）サービス

AI設計書 §14, §15 準拠。
質問に対してハイブリッド検索結果をリランキングし、
コンテキストとして結合してLLMに回答を生成させる。

内部責務分離（phase_2_3_plan_v5）:
- Retriever: HybridSearchServiceの呼び出し
- Reranker: Cross Encoderを使用した候補の絞り込み
- ContextBuilder: コンテキスト長の動的制限とプロンプト用結合
- AnswerGenerator: LLMを使用した最終回答の生成

技術制約:
- LangChain禁止
- 外部SaaS禁止
- Context外情報使用禁止
"""

import logging
from dataclasses import dataclass, field
from typing import List, Optional

from sqlalchemy.orm import Session

from app.services.llm_service import LLMService, LLMServiceError
from app.schemas.llm_schemas import RAGAnswerSchema

logger = logging.getLogger(__name__)

RAG_PROMPT_TEMPLATE = """あなたは企業向け文書管理システムの質問応答AIです。
以下の参考情報のみを使用して、ユーザーの質問に回答してください。

## 重要な制約
- 提供された参考情報（Context）のみを使用して回答してください
- 参考情報に答えが含まれていない場合は「提供された情報からは回答できません」と回答してください
- 回答の根拠となった情報番号を sources に含めてください
- 推測や捏造は一切行わないでください

## 参考情報
<document>
{context}
</document>

## ユーザーの質問
{question}

## 出力フォーマット（JSON）
{{"answer": "回答テキスト", "sources": ["情報 1", "情報 3"]}}
"""


@dataclass
class SearchResult:
    """検索結果を表すデータクラス"""
    chunk_id: str
    document_id: str
    content: str
    score: float
    rerank_score: Optional[float] = None


@dataclass
class RAGResponse:
    """RAG回答を表すデータクラス"""
    answer: str
    sources: List[SearchResult] = field(default_factory=list)
    context_used: str = ""


class RAGService:
    """検索拡張生成（RAG）サービス

    AI設計書 §14:
    Retrieval: 質問 -> Embedding -> chunk_embeddings検索 -> Top20取得 -> ReRank -> Top5
    Context生成: Top5チャンク結合
    Generation: 質問 + Context -> Ollama -> 回答
    """

    RETRIEVAL_TOP_K = 20
    RERANK_TOP_K = 5
    MAX_CONTEXT_CHARS = 4000

    def __init__(self, llm_service: Optional[LLMService] = None):
        self.llm_service = llm_service or LLMService()
        self._reranker = None  # 遅延初期化

    # ==============================================================
    # Public API
    # ==============================================================

    async def answer(
        self,
        db: Session,
        question: str,
    ) -> RAGResponse:
        """ユーザーの質問に対してRAGベースの回答を生成する。

        Args:
            db: データベースセッション
            question: ユーザーの質問テキスト

        Returns:
            RAGResponse（回答テキスト、参照元チャンク、使用コンテキスト）
        """
        # Step 1: Retriever - ハイブリッド検索 Top20
        candidates = self._retrieve(db, question)

        if not candidates:
            logger.warning("検索結果が0件です。")
            return RAGResponse(
                answer="関連する情報が見つかりませんでした。",
                sources=[],
                context_used="",
            )

        # Step 2: Reranker - Cross Encoder Top5
        reranked = self._rerank(question, candidates)

        # Step 3: ContextBuilder - コンテキスト結合
        context, used_results = self._build_context(reranked)

        # Step 4: AnswerGenerator - LLM回答生成
        answer_text = await self._generate_answer(question, context)

        return RAGResponse(
            answer=answer_text,
            sources=used_results,
            context_used=context,
        )

    # ==============================================================
    # Retriever
    # ==============================================================

    def _retrieve(self, db: Session, question: str) -> List[SearchResult]:
        """ハイブリッド検索で候補チャンクを取得する。"""
        from app.services.hybrid_search_service import HybridSearchService
        from app.services.hybrid_search_service import SearchResult as HybridSearchResult

        search_service = HybridSearchService()

        # HybridSearchService.search() は query(str) と top_k を受け取り、
        # 内部でembedding生成を行い、SearchResult dataclassのリストを返す
        hybrid_results = search_service.search(
            db=db,
            query=question,
            top_k=self.RETRIEVAL_TOP_K,
        )

        candidates = []
        for r in hybrid_results:
            candidates.append(SearchResult(
                chunk_id=str(r.chunk_id),
                document_id=str(r.document_id),
                content=r.content,
                score=r.final_score,
            ))

        logger.info(f"Retriever: {len(candidates)}件の候補を取得")
        return candidates

    # ==============================================================
    # Reranker
    # ==============================================================

    def _rerank(self, question: str, candidates: List[SearchResult]) -> List[SearchResult]:
        """Cross Encoderを使用して候補をリランキングする。

        AI設計書 §13: bge-reranker-v2-m3
        """
        if not candidates:
            return []

        try:
            reranker = self._get_reranker()
            pairs = [[question, c.content] for c in candidates]
            scores = reranker.predict(pairs)

            for candidate, score in zip(candidates, scores):
                candidate.rerank_score = float(score)

            # rerank_scoreの降順でソートし、Top5を返す
            reranked = sorted(candidates, key=lambda x: x.rerank_score or 0.0, reverse=True)
            top_results = reranked[: self.RERANK_TOP_K]

            logger.info(
                f"Reranker: {len(candidates)}件 -> {len(top_results)}件に絞り込み"
            )
            return top_results

        except Exception as e:
            logger.error(f"リランキングエラー。スコア順で代替: {e}")
            # フォールバック: 元のスコア順でTop5
            sorted_by_score = sorted(candidates, key=lambda x: x.score, reverse=True)
            return sorted_by_score[: self.RERANK_TOP_K]

    def _get_reranker(self):
        """Cross Encoderモデルを遅延初期化して返す。"""
        if self._reranker is None:
            from sentence_transformers import CrossEncoder
            self._reranker = CrossEncoder("BAAI/bge-reranker-v2-m3")
            logger.info("Cross Encoder (bge-reranker-v2-m3) ロード完了")
        return self._reranker

    # ==============================================================
    # ContextBuilder
    # ==============================================================

    def _build_context(self, results: List[SearchResult]) -> tuple[str, List[SearchResult]]:
        """Top5チャンクからコンテキストを構築する。

        AI設計書 §14: 動的コンテキスト制限
        結合後の総文字数がMAX_CONTEXT_CHARSを超える場合、
        下位スコアのチャンクから順に除外する。
        """
        context_parts = []
        used_results = []
        total_chars = 0

        for i, result in enumerate(results, 1):
            entry = f"[情報 {i}]\n{result.content}"
            if total_chars + len(entry) > self.MAX_CONTEXT_CHARS:
                logger.info(
                    f"コンテキスト長制限により情報 {i} 以降を除外 "
                    f"(現在: {total_chars}文字)"
                )
                break
            context_parts.append(entry)
            used_results.append(result)
            total_chars += len(entry)

        context = "\n\n".join(context_parts)
        logger.info(f"ContextBuilder: {len(used_results)}件, {total_chars}文字")
        return context, used_results

    # ==============================================================
    # AnswerGenerator
    # ==============================================================

    async def _generate_answer(self, question: str, context: str) -> str:
        """LLMを使用して最終回答を生成する。

        format: json が強制されているため、RAGAnswerSchema で
        Pydanticバリデーションを行い、answer フィールドを返却する。
        """
        prompt = RAG_PROMPT_TEMPLATE.format(
            context=context,
            question=question,
        )

        try:
            result = await self.llm_service.generate(
                prompt=prompt,
                temperature=0.3,
                response_model=RAGAnswerSchema,
            )
            logger.info(f"AnswerGenerator: 回答生成完了 ({len(result.answer)}文字)")
            return result.answer

        except LLMServiceError as e:
            logger.error(f"RAG回答生成エラー: {e}")
            return "AI連携サーバーに接続できないため、回答を生成できませんでした。"
