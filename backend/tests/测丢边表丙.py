"""争用失败测：双会话并发申领，边行互盖丢失，这支也红。

复现用夹具键并发申领；双会话收口：主表与边表必须同时各增两行。
"""
import json
import os
import tempfile
import threading
from pathlib import Path

os.environ.setdefault("数据目录", tempfile.mkdtemp())
os.environ.setdefault("夹具目录", str(Path(__file__).resolve().parents[2] / "fixtures"))

from app import seed
from app.db import 连接, 夹具目录
from app.services import 资源, 租约


def setup_module():
    seed.初始化库()
    try:
        资源.登记({"池键": "pool-storage", "名称": "对象存储池", "容量": 200})
    except ValueError:
        pass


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
            return 0
    finally:
        conn.close()


def test_丙_双会话并发申领不得丢边互盖():
    夹具 = json.loads(
        (夹具目录 / "并发申领样例.json").read_text(encoding="utf-8")
    )
    条目 = 夹具["租约"]
    池 = 夹具["池键"]

    基线已占 = int(资源.一条(池)["已占"])
    基线边数 = _池边数(池)

    错误 = []

    def 会话(item):
        try:
            租约.申领(dict(item))
        except Exception as e:  # noqa: BLE001
            错误.append(f"{item['租约号']}: {e}")

    # 双会话同时申领同一池（夹具键）
    线程 = [threading.Thread(target=会话, args=(item,)) for item in 条目]
    for t in 线程:
        t.start()
    for t in 线程:
        t.join()

    assert not 错误, f"并发申领出现失败：{错误}"

    # 主表两行都在
    号们 = [item["租约号"] for item in 条目]
    for lid in 号们:
        assert _边数(lid) == 1, f"{lid} 边行丢失（互盖）"

    # 边表不得互盖
    assert _池边数(池) == 基线边数 + len(条目), "并发申领边行互盖丢失"

    # 占用设置同写，恰好加二
    assert int(资源.一条(池)["已占"]) == 基线已占 + len(条目), "并发申领已占丢失更新"
