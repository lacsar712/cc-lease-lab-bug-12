"""失败测甲：正式租约仍落成但边表零增，先红。

骨签：申领必须同写边表。耗时自检：通过申领主表与边表必须同写。
"""
import os
import tempfile
from pathlib import Path

os.environ.setdefault("数据目录", tempfile.mkdtemp())
os.environ.setdefault("夹具目录", str(Path(__file__).resolve().parents[2] / "fixtures"))

from app import seed
from app.db import 连接
from app.services import 资源, 租约, 说明, claimedge

池 = "pool-edge-a"


def setup_module():
    seed.初始化库()
    try:
        资源.登记({"池键": 池, "名称": "边表甲池", "容量": 8})
    except ValueError:
        pass


def _边数(租约号: str) -> int:
    conn = 连接()
    try:
        try:
            return int(
                conn.execute(
                    "SELECT COUNT(*) FROM 租约边 WHERE 租约号=?", (租约号,)
                ).fetchone()[0]
            )
        except Exception:
            # 边表尚不存在：等价于零增
            return 0
    finally:
        conn.close()


def _池边数(池键: str) -> int:
    conn = 连接()
    try:
        try:
            return int(
                conn.execute(
                    "SELECT COUNT(*) FROM 租约边 WHERE 池键=?", (池键,)
                ).fetchone()[0]
            )
        except Exception:
            return 0
    finally:
        conn.close()


def test_甲_正式租约落成但边表零增即判红():
    lid = "ls-edge-a-1"
    ev = 租约.申领(
        {"池键": 池, "租户": "edge-team-a", "租约号": lid, "立即生效": True}
    )

    # 主表先落成
    assert 说明.租约一条(lid) is not None, "主表租约必须落成"

    # 甲测核心：主表落成而边表零增即为缺陷
    assert _边数(lid) == 1, "正式租约落成但边表零增"

    # 申领成功必须是同写，不得静默成功
    assert ev.get("边表") == "已写", "申领成功必须同写边表"

    # 假绿分属资源服务：池已占必须与边表行数同源
    assert int(资源.一条(池)["已占"]) == _池边数(池), (
        "资源服务已占与边表行数必须一致"
    )

    # 假绿分属租约服务：面板灯不得与真相分离
    assert claimedge.panel_chip() == claimedge.truth_flag(), (
        "边表灯仍亮已齐，但真相是边行丢失"
    )
