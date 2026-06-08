# -*- coding: utf-8 -*-
"""
LLMService - Ollama API通信基盤サービス

Ollama ローカルLLM APIとの通信を担当する基盤サービスです。

機能:
- httpx async クライアントによるHTTP通信
- JSON Structured Output（format: "json"）の強制
- Pydantic v2 によるレスポンスバリデーション
- 指数バックオフ付きリトライ（最大3回）
- 同時実行制御（asyncio.Semaphore）

技術制約:
- Ollama local API のみ使用（外部SaaS禁止）
- LangChain 禁止
"""

import asyncio
import json
import logging
from typing import Any, Optional, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# Ollama への同時リクエスト制限（OOM防止）
# 環境変数 OLLAMA_MAX_PARALLEL で制御（デフォルト2）
def _get_semaphore() -> asyncio.Semaphore:
    """設定値に基づくSemaphoreを遅延初期化して返す。"""
    global _semaphore_instance
    if _semaphore_instance is None:
        settings = get_settings()
        max_parallel = getattr(settings, "OLLAMA_MAX_PARALLEL", 2)
        _semaphore_instance = asyncio.Semaphore(max_parallel)
        import logging
        logging.getLogger(__name__).info(
            f"Ollama同時実行数: {max_parallel}"
        )
    return _semaphore_instance

_semaphore_instance: asyncio.Semaphore | None = None


class LLMServiceError(Exception):
    """LLMService固有の例外基底クラス"""
    pass


class LLMConnectionError(LLMServiceError):
    """Ollama接続エラー"""
    pass


class LLMTimeoutError(LLMServiceError):
    """Ollamaタイムアウトエラー"""
    pass


class LLMValidationError(LLMServiceError):
    """LLM出力のバリデーションエラー"""

    def __init__(
        self,
        message: str,
        *,
        response_body: str | None = None,
        validation_error: str | None = None,
    ):
        super().__init__(message)
        self.response_body = response_body
        self.validation_error = validation_error


class LLMHTTPStatusError(LLMServiceError):
    """Ollama HTTPステータスエラー"""

    def __init__(self, message: str, *, response_status: int | None = None, response_body: str | None = None):
        super().__init__(message)
        self.response_status = response_status
        self.response_body = response_body


class LLMService:
    """Ollama API通信基盤サービス

    AI設計書 §4: qwen3:14b モデルを使用
    format: "json" パラメータでStructured Outputを強制
    Pydanticバリデーション + リトライ(最大2回 = 計3回試行)
    """

    DEFAULT_MAX_RETRIES = 3
    MAX_RETRIES = DEFAULT_MAX_RETRIES
    CONNECT_TIMEOUT = 5.0
    READ_TIMEOUT = 240.0

    def __init__(
        self,
        *,
        read_timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ):
        settings = get_settings()
        self.base_url = getattr(settings, "OLLAMA_BASE_URL", "http://ollama:11434")
        self.model = getattr(settings, "OLLAMA_MODEL", "qwen3:14b")
        default_read_timeout = getattr(settings, "LLM_TIMEOUT_DEFAULT", self.READ_TIMEOUT)
        self.read_timeout = read_timeout or default_read_timeout
        self.max_retries = max_retries or self.DEFAULT_MAX_RETRIES
        self.timeout = httpx.Timeout(
            connect=self.CONNECT_TIMEOUT,
            read=self.read_timeout,
            write=10.0,
            pool=10.0,
        )

    async def generate(
        self,
        prompt: str,
        *,
        temperature: float = 0.3,
        response_model: Optional[Type[T]] = None,
    ) -> T | str:
        """Ollama APIを呼び出し、JSON Structured Outputを取得する。

        Args:
            prompt: LLMへの入力プロンプト
            temperature: 生成温度（低いほど決定論的）
            response_model: レスポンスのバリデーション用Pydanticモデル

        Returns:
            response_modelが指定されていればパース済みPydanticオブジェクト、
            未指定ならJSON文字列をそのまま返す

        Raises:
            LLMConnectionError: Ollama接続エラー
            LLMTimeoutError: タイムアウト
            LLMValidationError: 全リトライ後もバリデーション失敗
        """
        last_error: Optional[Exception] = None

        for attempt in range(1, self.max_retries + 1):
            try:
                format_schema: str | dict[str, Any] = "json"
                if response_model is not None:
                    format_schema = response_model.model_json_schema()

                raw_text = await self._call_ollama(
                    prompt=prompt,
                    temperature=temperature,
                    format_schema=format_schema,
                )
                logger.debug(f"Ollama応答 (attempt {attempt}): {raw_text[:200]}...")

                if response_model is None:
                    return raw_text

                normalized_text = self._normalize_json_response(raw_text)
                normalized_text = self._apply_response_defaults(
                    normalized_text,
                    response_model,
                )

                # Pydantic v2 バリデーション
                parsed = response_model.model_validate_json(normalized_text)
                logger.info(
                    f"LLMバリデーション成功: model={response_model.__name__}, "
                    f"attempt={attempt}"
                )
                return parsed

            except ValidationError as e:
                last_error = e
                logger.warning(
                    f"LLM出力バリデーション失敗 (attempt {attempt}/{self.max_retries}): {e}"
                )
                if attempt < self.max_retries:
                    backoff = 2 ** (attempt - 1)
                    await asyncio.sleep(backoff)
                continue

            except httpx.ConnectError as e:
                last_error = e
                logger.error(f"Ollama接続エラー (attempt {attempt}): {e}")
                if attempt < self.max_retries:
                    backoff = 2 ** (attempt - 1)
                    await asyncio.sleep(backoff)
                continue

            except httpx.ReadTimeout as e:
                last_error = e
                logger.error(f"Ollamaタイムアウト (attempt {attempt}): {e}")
                if attempt < self.max_retries:
                    backoff = 2 ** (attempt - 1)
                    await asyncio.sleep(backoff)
                continue

            except httpx.HTTPStatusError as e:
                last_error = e
                logger.error(
                    f"Ollama HTTPエラー (attempt {attempt}): "
                    f"status={e.response.status_code}, body={e.response.text[:500]}"
                )
                if attempt < self.max_retries:
                    backoff = 2 ** (attempt - 1)
                    await asyncio.sleep(backoff)
                continue

        # 全リトライ失敗
        if isinstance(last_error, ValidationError):
            raise LLMValidationError(
                f"LLM出力のバリデーションに{self.max_retries}回失敗しました: {last_error}",
                response_body=locals().get("raw_text"),
                validation_error=str(last_error),
            ) from last_error
        elif isinstance(last_error, httpx.ConnectError):
            raise LLMConnectionError(
                f"Ollamaサーバーに接続できません: {self.base_url}"
            ) from last_error
        elif isinstance(last_error, httpx.ReadTimeout):
            raise LLMTimeoutError(
                f"Ollamaサーバーがタイムアウトしました（{self.read_timeout}秒）"
            ) from last_error
        elif isinstance(last_error, httpx.HTTPStatusError):
            raise LLMHTTPStatusError(
                f"Ollama APIがHTTPエラーを返しました: {last_error.response.status_code}",
                response_status=last_error.response.status_code,
                response_body=last_error.response.text,
            ) from last_error
        else:
            raise LLMServiceError(f"LLM呼び出しに失敗しました: {last_error}") from last_error

    @staticmethod
    def _normalize_json_response(raw_text: str) -> str:
        """Markdown fenceや説明文を除去してJSONオブジェクト部分を抽出する。"""
        text = (raw_text or "").strip()
        if text.startswith("```"):
            text = text.removeprefix("```json").removeprefix("```").strip()
            if text.endswith("```"):
                text = text[:-3].strip()

        if text.startswith("{") and text.endswith("}"):
            return text

        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and start < end:
            return text[start : end + 1]
        return text

    @staticmethod
    def _apply_response_defaults(text: str, response_model: Type[T]) -> str:
        """DocumentMetadataSchemaの欠損・表記揺れを補完してvalidation失敗を減らす。"""
        if response_model.__name__ != "DocumentMetadataSchema":
            return text

        try:
            data = json.loads(text)
        except Exception:
            return text

        if not isinstance(data, dict):
            return text

        data.setdefault("title", "抽出文書")
        data.setdefault("summary", "抽出テキストから文書メタデータを生成しました。")
        for key in [
            "keywords",
            "entities",
            "project_names",
            "customer_names",
            "products_or_equipments",
        ]:
            if not isinstance(data.get(key), list):
                data[key] = []

        allowed_entities = {
            "customer", "department", "project", "product", "equipment",
            "person", "organization", "location", "other",
        }
        normalized_entities: list[dict[str, str]] = []
        for entity in data.get("entities", []):
            if isinstance(entity, str):
                name = entity.strip()
                entity_type = "other"
            elif isinstance(entity, dict):
                name = str(entity.get("name", "")).strip()
                entity_type = str(entity.get("entity_type", "other")).strip()
            else:
                continue
            if not name:
                continue
            if entity_type not in allowed_entities:
                entity_type = "other"
            normalized_entities.append({"name": name, "entity_type": entity_type})
        data["entities"] = normalized_entities

        allowed_values = {
            "department": {"営業部", "開発部", "品質保証部", "製造部", "人事部", "総務部", "unknown"},
            "document_type": {
                "報告書", "議事録", "提案書", "仕様書", "設計書", "手順書",
                "契約書", "見積書", "請求書", "マニュアル", "稟議書", "調査資料", "画像", "unknown",
            },
            "business_category": {
                "品質管理", "設備保全", "顧客対応", "研究開発", "製造管理",
                "安全管理", "教育訓練", "購買", "unknown",
            },
            "confidentiality": {"公開", "社内限定", "部門限定", "機密", "極秘"},
        }
        for key, allowed in allowed_values.items():
            value = data.get(key)
            if value is None:
                continue
            if value not in allowed:
                data[key] = "unknown" if "unknown" in allowed else None

        return json.dumps(data, ensure_ascii=False)

    async def _call_ollama(
        self,
        prompt: str,
        temperature: float,
        format_schema: str | dict[str, Any],
    ) -> str:
        """Ollama /api/generate エンドポイントを呼び出す内部メソッド。

        Semaphoreにより同時実行を制限し、OOMを防止する。
        """
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "format": format_schema,
            "options": {
                "temperature": temperature,
                "num_predict": 1024,
            },
        }

        async with _get_semaphore():
            logger.info(
                f"Ollama API呼び出し: model={self.model}, "
                f"prompt_len={len(prompt)}, temp={temperature}, "
                f"timeout={self.read_timeout}, max_retries={self.max_retries}"
            )
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                return data.get("response", "")
