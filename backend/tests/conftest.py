"""Pytest conftest：提供测试客户端和 fixture。"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# 将 backend 目录加入路径以便 import
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app  # noqa: E402
from app.seed import SEED_ROWS  # noqa: E402


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def store():
    from app.store import store as _store
    return _store


@pytest.fixture(autouse=True)
def reset_store():
    """每个用例前后都把内存仓库还原成种子快照，测试之间不串状态。"""
    from app.store import store as _store

    snapshot = copy.deepcopy(_store._tables)
    yield
    _store._tables = copy.deepcopy(snapshot)
    # 兜底：若种子本身被改动也能恢复初始结构
    for name, rows in SEED_ROWS.items():
        if name not in _store._tables:
            _store._tables[name] = copy.deepcopy(rows)
