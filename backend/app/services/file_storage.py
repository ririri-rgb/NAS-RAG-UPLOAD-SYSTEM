"""
file_storage.py - ファイルストレージサービス

セキュアなファイル操作を提供するサービス。
パストラバーサル攻撃の防御、ファイルのハッシュ計算、
一時ディレクトリおよびNASへのファイル保存を担当する。

Phase1 Backend で実装。
"""

import hashlib
import os
import shutil
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, status

from app.core.config import get_settings


class FileStorageService:
    """
    ファイルストレージ操作を安全に実行するサービスクラス。

    主な責務:
    - アップロードファイルの一時保存
    - SHA256ハッシュ値の計算（重複検出用）
    - NASへの本保存（パストラバーサル防御付き）
    - ファイルパスの安全性検証
    """

    def __init__(self):
        """設定値からディレクトリパスを取得して初期化する"""
        settings = get_settings()
        self.upload_dir = Path(settings.resolved_upload_dir)
        self.temp_dir = Path(settings.resolved_temp_dir)
        self.nas_root = Path(settings.resolved_nas_root)

        # ディレクトリが存在しない場合は作成する
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir.mkdir(parents=True, exist_ok=True)

    def save_temp_file(self, file_content: bytes, document_id: UUID, original_filename: str) -> str:
        """
        アップロードされたファイルを一時ディレクトリに保存する。

        Args:
            file_content: ファイルのバイナリデータ
            document_id: 文書のUUID（ファイル名の衝突回避に使用）
            original_filename: 元のファイル名

        Returns:
            保存先のファイルパス（文字列）
        """
        # ドキュメントIDごとにサブディレクトリを作成して衝突を回避
        doc_dir = self.upload_dir / str(document_id)
        doc_dir.mkdir(parents=True, exist_ok=True)

        # ファイル名をサニタイズ（ディレクトリトラバーサル防止）
        safe_filename = Path(original_filename).name
        file_path = doc_dir / safe_filename

        # ファイルを書き込む
        with open(file_path, "wb") as f:
            f.write(file_content)

        return str(file_path)

    def calculate_hash(self, file_path: str) -> str:
        """
        ファイルのSHA256ハッシュ値を計算する。
        重複検出（設計書: 重複検出 SHA256）に使用。

        Args:
            file_path: 対象ファイルのパス

        Returns:
            SHA256ハッシュ値（16進数文字列）
        """
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            # 大容量ファイル対応: チャンク単位で読み込む
            while chunk := f.read(8192):
                sha256.update(chunk)
        return sha256.hexdigest()

    def validate_path_safety(self, base_path: Path, target_path_str: str) -> Path:
        """
        パストラバーサル攻撃を防御するためのパス検証。

        設計書 API-04 のセキュリティ要件:
        「folderパラメータに対する厳密なバリデーションを実施
        （../等を禁止し、許可されたルートディレクトリ内か絶対パス検証を実施）」

        Args:
            base_path: 許可されたルートディレクトリ
            target_path_str: ユーザー入力のパス文字列

        Returns:
            検証済みの安全な絶対パス

        Raises:
            HTTPException: パストラバーサルが検出された場合
        """
        # ".." や絶対パスの直接指定を禁止
        if ".." in target_path_str:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="パスに不正な文字列 '..' が含まれています。"
            )

        # 絶対パスが指定された場合は拒否
        if os.path.isabs(target_path_str):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="絶対パスは指定できません。"
            )

        # resolve()で正規化し、ベースパス配下であることを確認
        resolved = (base_path / target_path_str).resolve()
        base_resolved = base_path.resolve()

        if not str(resolved).startswith(str(base_resolved)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="指定されたパスは許可されたディレクトリ外です。"
            )

        return resolved

    def save_to_nas(self, temp_file_path: str, folder: str, filename: str) -> str:
        """
        一時保存ファイルをNASの指定フォルダに本保存する。

        設計書 API-04 に準拠:
        - パストラバーサル検証後にコピーを実行
        - コピー成功後、DB上の file_path を更新するための最終パスを返す

        Args:
            temp_file_path: 一時保存されたファイルのパス
            folder: NAS上の保存先フォルダ（相対パス）
            filename: 保存時のファイル名

        Returns:
            NAS上の保存先パス（文字列）

        Raises:
            HTTPException: パス検証エラーまたはファイル操作エラー
        """
        # フォルダパスの安全性を検証
        safe_folder = self.validate_path_safety(self.nas_root, folder)

        # ファイル名のサニタイズ（ディレクトリセパレータを除去）
        safe_filename = Path(filename).name
        if not safe_filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="無効なファイル名です。"
            )

        # 保存先ディレクトリを作成
        safe_folder.mkdir(parents=True, exist_ok=True)

        # 最終保存先パス
        dest_path = safe_folder / safe_filename

        try:
            # ファイルをNASにコピー
            shutil.copy2(temp_file_path, str(dest_path))
        except OSError as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"NASへのファイル保存に失敗しました: {e}"
            )

        return str(dest_path)

    def get_file_path(self, file_path: str) -> Path:
        """
        ダウンロード用にファイルパスを取得し、存在確認を行う。

        Args:
            file_path: DBに保存されたファイルパス

        Returns:
            検証済みのPathオブジェクト

        Raises:
            HTTPException: ファイルが存在しない場合
        """
        path = Path(file_path)
        if not path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定されたファイルが見つかりません。"
            )
        return path
