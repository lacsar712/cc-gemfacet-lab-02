# -*- coding: utf-8 -*-
"""GF-F02-Y · 红测丙（race_gf_rough_02）：双会话并发抢磨。

同一规划号两端同时开磨，只允许一条粗磨中/待开磨现行轨落账；
另一端必须拿到拒因，不得叠出两条粗磨中。
"""
import threading
from pathlib import Path
import sys

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from db import connect, ensure_db  # noqa: E402
from services import plan_svc, rough_svc, stone_svc  # noqa: E402

STONE = "ST-COL-06Y"
PLAN = "PL-COL-06Y"


def _seed_formal():
    ensure_db()
    stone_svc.create_item(
        {"stone_no": STONE, "origin": "斯里兰卡夹具矿", "carat_raw": 3.9, "status": "已点收"},
        "fixture",
    )
    plan_svc.create_item(
        {"plan_no": PLAN, "stone_no": STONE, "cut_style": "明亮式", "status": "正式切向"},
        "fixture",
    )


def _payload(rough_no):
    return {
        "rough_no": rough_no,
        "stone_no": STONE,
        "plan_no": PLAN,
        "grit": 360.0,
        "status": "粗磨中",
    }


def test_concurrent_open_single_rail(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMFACET_DATA", str(tmp_path))
    _seed_formal()

    barrier = threading.Barrier(2)
    errors: list[Exception] = []
    winners: list[dict] = []
    lock = threading.Lock()

    def worker(rough_no: str) -> None:
        barrier.wait()
        try:
            item = rough_svc.create_item(_payload(rough_no), "grinder")
            with lock:
                winners.append(item)
        except Exception as exc:  # noqa: BLE001 - 并发口只接受 ValueError 拒因
            with lock:
                errors.append(exc)

    t1 = threading.Thread(target=worker, args=("RG-RACE-01",))
    t2 = threading.Thread(target=worker, args=("RG-RACE-02",))
    t1.start(); t2.start()
    t1.join(timeout=30); t2.join(timeout=30)

    assert len(winners) == 1, f"只允许一端开磨成功，实际成功 {len(winners)} 条"
    assert len(errors) == 1
    assert isinstance(errors[0], ValueError)

    with connect() as conn:
        active = [dict(r) for r in conn.execute(
            "SELECT * FROM rough_grind WHERE plan_no=? AND status IN ('待开磨','粗磨中')",
            (PLAN,),
        ).fetchall()]
    assert len(active) == 1, "同号粗磨单轨：不得叠两条粗磨中"

    board = rough_svc.open_board()
    row = next(x for x in board["items"] if x["plan_no"] == PLAN)
    assert row["openable"] is False


def test_serial_second_open_also_rejected(tmp_path, monkeypatch):
    """串行再开也拒：单轨约束不依赖并发时序。"""
    monkeypatch.setenv("GEMFACET_DATA", str(tmp_path))
    _seed_formal()
    rough_svc.create_item(_payload("RG-SER-01"), "grinder")
    with pytest.raises(ValueError):
        rough_svc.create_item(_payload("RG-SER-02"), "grinder")
    rails = [r for r in rough_svc.list_items()
             if r["plan_no"] == PLAN and r["status"] in ("待开磨", "粗磨中")]
    assert len(rails) == 1
