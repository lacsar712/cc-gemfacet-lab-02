# -*- coding: utf-8 -*-
"""GF-F02-W · 红测甲：试切偷开粗磨。

夹具：PL-COL-06 仍处「试切」时，粗磨台开磨写口必须拒；
粗磨现行行不增、拒因卡在粗磨芯片、切向仍试切、同号粗磨单轨。
另以 PL-COL-06 为轴翻五页：粗磨台→切向规划→原石入库→净度鉴级→克拉复称。
"""
from pathlib import Path
import sys

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from db import ensure_db  # noqa: E402
from services import (  # noqa: E402
    carat_svc,
    clarity_svc,
    plan_svc,
    rough_svc,
    stone_svc,
)

STONE = "ST-COL-06"
PLAN = "PL-COL-06"


def _seed_trial_chain():
    """造一条「原石已点收、切向仍试切」的夹具，不含任何粗磨行。"""
    ensure_db()
    stone_svc.create_item(
        {"stone_no": STONE, "origin": "哥伦比亚夹具矿", "carat_raw": 5.6, "status": "已点收"},
        "fixture",
    )
    plan_svc.create_item(
        {"plan_no": PLAN, "stone_no": STONE, "cut_style": "祖母绿", "status": "试切"},
        "fixture",
    )


def _rough_payload(rough_no):
    return {
        "rough_no": rough_no,
        "stone_no": STONE,
        "plan_no": PLAN,
        "grit": 320.0,
        "status": "粗磨中",
    }


def test_trial_plan_cannot_open_rough(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMFACET_DATA", str(tmp_path))
    _seed_trial_chain()
    before = len(rough_svc.list_items())

    with pytest.raises(ValueError) as exc:
        rough_svc.create_item(_rough_payload("RG-COL-06-W"), "grinder")

    # 拒因须卡在粗磨芯片（粗磨台自己的对账口径里可读到），且语义只拦试切。
    assert "试切" in str(exc.value)
    board = rough_svc.open_board()
    mine = next(x for x in board["items"] if x["plan_no"] == PLAN)
    assert mine["openable"] is False
    assert any("试切" in r for r in mine["reject_reasons"])

    # 粗磨现行行不增；切向页核对仍为试切。
    assert len(rough_svc.list_items()) == before
    plan = next(p for p in plan_svc.list_items() if p["plan_no"] == PLAN)
    assert plan["status"] == "试切"


def test_trial_reject_reason_pinned_on_rough_chip(tmp_path, monkeypatch):
    """拒因卡在粗磨芯片：粗磨台页束里须带逐项拒因，不允许只在页面静默。"""
    monkeypatch.setenv("GEMFACET_DATA", str(tmp_path))
    _seed_trial_chain()
    chip = rough_svc.open_board()
    row = next(x for x in chip["items"] if x["plan_no"] == PLAN)
    assert row["plan_status"] == "试切"
    assert row["openable"] is False
    assert row["reject_reasons"], "试切规划必须给出可读拒因"


def test_formal_plan_can_open_and_single_rail(tmp_path, monkeypatch):
    """只拦试切、不拦定档：正式切向后可开，且同规划只有一条粗磨现行轨。"""
    monkeypatch.setenv("GEMFACET_DATA", str(tmp_path))
    _seed_trial_chain()
    plan_row = next(p for p in plan_svc.list_items() if p["plan_no"] == PLAN)
    plan_svc.update_status(plan_row["id"], "正式切向", "fixture")

    item = rough_svc.create_item(_rough_payload("RG-COL-06-OK"), "grinder")
    assert item["plan_no"] == PLAN

    board = rough_svc.open_board()
    mine = next(x for x in board["items"] if x["plan_no"] == PLAN)
    assert mine["openable"] is False  # 已占轨，不能再开第二条
    assert any("粗磨" in r for r in mine["reject_reasons"])
    active = [r for r in rough_svc.list_items()
              if r["plan_no"] == PLAN and r["status"] in ("待开磨", "粗磨中")]
    assert len(active) == 1


def test_five_page_chain_around_col06(tmp_path, monkeypatch):
    """以 PL-COL-06 为轴：粗磨台→切向规划→原石入库→净度鉴级→克拉复称联查。

    试切阶段粗磨写口必拒；定档并完工后，下游鉴级、复称才能顺着同一原石落账，
    账实联查跨表同事务读到同一规划号，影子对照无并行粗磨轨。
    """
    monkeypatch.setenv("GEMFACET_DATA", str(tmp_path))
    _seed_trial_chain()

    # 页一·粗磨台：试切开磨被拒。
    with pytest.raises(ValueError):
        rough_svc.create_item(_rough_payload("RG-COL-06-S1"), "grinder")

    # 页二·切向规划：定档。
    plan_row = next(p for p in plan_svc.list_items() if p["plan_no"] == PLAN)
    plan_svc.update_status(plan_row["id"], "正式切向", "fixture")

    # 页一回切：定档后开磨并完工（同号单轨）。
    rough = rough_svc.create_item(_rough_payload("RG-COL-06-S2"), "grinder")
    rough_svc.update_status(rough["id"], "粗磨完工", "grinder")

    # 页三·原石入库：原石仍是同一颗已点收石。
    stone = next(s for s in stone_svc.list_items() if s["stone_no"] == STONE)
    assert stone["status"] == "已点收"

    # 页四·净度鉴级。
    clarity_svc.create_item(
        {"clarity_no": "CL-COL-06", "stone_no": STONE, "grade": 88.0,
         "rank": "VS", "status": "净度已过"},
        "grader",
    )
    # 页五·克拉复称。
    carat_svc.create_item(
        {"weigh_no": "CW-COL-06", "stone_no": STONE, "carat_final": 5.42,
         "status": "已复称"},
        "weigher",
    )

    snap = rough_svc.stone_snapshot(STONE)
    assert snap["plan"]["plan_no"] == PLAN
    assert snap["plan"]["status"] == "正式切向"
    assert snap["rough"]["status"] == "粗磨完工"
    assert snap["clarity"]["status"] == "净度已过"
    assert snap["carat"]["status"] == "已复称"
    rails = [r for r in rough_svc.list_items() if r["plan_no"] == PLAN]
    assert len(rails) == 1


def test_formal_plan_cannot_revert_to_trial_with_rail(tmp_path, monkeypatch):
    """定档灯：已挂粗磨现行轨的正式规划禁回退试切，防止试切影与粗磨中并排。"""
    monkeypatch.setenv("GEMFACET_DATA", str(tmp_path))
    _seed_trial_chain()
    plan_row = next(p for p in plan_svc.list_items() if p["plan_no"] == PLAN)
    plan_svc.update_status(plan_row["id"], "正式切向", "fixture")
    rough = rough_svc.create_item(_rough_payload("RG-COL-06-REV"), "grinder")

    plan_row = next(p for p in plan_svc.list_items() if p["plan_no"] == PLAN)
    with pytest.raises(ValueError):
        plan_svc.update_status(plan_row["id"], "试切", "fixture")

    # 粗磨完工归档后回退亦无意义：现行轨结清才允许改档。
    rough_svc.update_status(rough["id"], "粗磨完工", "grinder")
    plan_svc.update_status(plan_row["id"], "试切", "fixture")
    assert next(p for p in plan_svc.list_items() if p["plan_no"] == PLAN)["status"] == "试切"
