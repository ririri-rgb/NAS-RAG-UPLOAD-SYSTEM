# -*- coding: utf-8 -*-
"""
データベースベースクラス定義モジュール

SQLAlchemyの宣言的ベース（declarative_base）を定義します。
全てのORMモデルはこのBaseクラスを継承します。

このモジュールを他のモデルからインポートしても循環importが発生しません。
"""

from sqlalchemy.orm import declarative_base

# 全モデルの基底クラス
Base = declarative_base()
