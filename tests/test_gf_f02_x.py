# -*- coding: utf-8 -*-
"""GF-F02-X · 红测乙：粗磨对账把试切影涂成可开磨绿（假绿）。

假绿散落在 rough_svc、plan_svc、gem_gate 三处：
- gem_gate 须明确给出「试切不可开粗磨」的判定，不得把试切规划算作就绪；
- rough_svc.open_board 的可开磨灯须与 gem_gate 同口径；
- plan_svc 定档灯不得把仍在试切的规划映成正式。
"""
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from db import ensure_db  # noqa: E402
from services import gem_gate, plan_svc, rough_svc, stone_svc  # noqa: E402

STONE = "ST-COL-06X"
PLAN = "PL-COL-06X"


def _seed():
    ensure_db()
    stone_svc.create_item(
        {"stone_no": STONE, "origin": "莫桑比克夹具矿", "carat_raw": 4.4, "status": "已点收"},
        "fixture",
    )
    plan_svc.create_item(
        {"plan_no": PLAN, "stone_no": STONE, "cut_style": "椭圆", "status": "试切"},
        "fixture",
    )


def test_gem_gate_trial_plan_not_rough_ready(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMFACET_DATA", str(tmp_path))
    _seed()
    # 新口径：试切规划不得被判为可开粗磨。
    assert gem_gate.rough_openable(STONE)["openable"] is False
    reasons = gem_gate.rough_openable(STONE)["reject_reasons"]
    assert any("试切" in r for r in reasons)
    # 既有正式定档判定保持，不允许把试切映成正式灯。
    assert gem_gate.plan_fixed(STONE) is False


def test_open_board_no_false_green_for_trial_shadow(tmp_path, monkeypatch):
    """粗磨台对账：试切规划号在板上必须是红灯（openable=False），不得假绿。"""
    monkeypatch.setenv("GEMFACET_DATA", str(tmp_path))
    _seed()
    board = rough_svc.open_board()
    row = next(x for x in board["items"] if x["plan_no"] == PLAN)
    assert row["plan_status"] == "试切"
    assert row["openable"] is False
    assert row["reject_reasons"]

    # 定档后灯才转绿（此时无占用轨）。
    plan_row = next(p for p in plan_svc.list_items() if p["plan_no"] == PLAN)
    plan_svc.update_status(plan_row["id"], "正式切向", "fixture")
    board2 = rough_svc.open_board()
    row2 = next(x for x in board["items"] if x["plan_no"] == PLAN)
    fixed = next(x for x in board2["items"] if x["plan_no"] == PLAN)
    assert row2["plan_status"] == "试切"  # 旧快照不回刷
    assert fixed["openable"] is True
    assert fixed["reject_reasons"] == []
    assert gem_gate.rough_openable(STONE)["openable"] is True


def test_plan_status_lamp_matches_record(tmp_path, monkeypatch):
    """定档灯：规划页读出的状态必须与底账一致，试切就是试切。"""
    monkeypatch.setenv("GEMFACET_DATA", str(tmp_path))
    _seed()
    plan_row = next(p for p in plan_svc.list_items() if p["plan_no"] == PLAN)
    assert plan_row["status"] == "试切"
    summary = plan_svc.summarize()
    assert summary["by_status"].get("试切", 0) >= 1
    assert summary["by_status"].get("正式切向", 0) == 0
