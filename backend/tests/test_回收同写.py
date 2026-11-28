"""回归：确认回收必须与主表/边表同事务，不得双连接互锁。

复现：确认回收曾在外层事务未提交时回调 租约.标记回收，后者另开连接等锁，
锁超时后表现为挂死。此测要求回收在正常时限内完成且账仍齐。
"""
import os
import tempfile
import threading
from pathlib import Path

os.environ.setdefault("数据目录", tempfile.mkdtemp())
os.environ.setdefault("夹具目录", str(Path(__file__).resolve().parents[2] / "fixtures"))

from app import seed
from app.db import 连接
from app.services import 回收, 资源, 租约, claimedge

池 = "pool-edge-reclaim"


def setup_module():
    seed.初始化库()
    try:
        资源.登记({"池键": 池, "名称": "回收回归池", "容量": 4})
    except ValueError:
        pass
    租约.申领(
        {"池键": 池, "租户": "reclaim-team", "租约号": "ls-reclaim-1", "立即生效": True}
    )


def test_确认回收同事务且账齐():
    匣 = 回收.入匣({"租约号": "ls-reclaim-1", "原因": "回归"})
    完成 = {}

    def 跑():
        完成["行"] = 回收.确认回收(匣["回收号"])

    t = threading.Thread(target=跑, daemon=True)
    t.start()
    t.join(timeout=10)

    assert not t.is_alive(), "确认回收挂死（双连接互锁）"
    assert 完成["行"]["状态"] == "已回收"

    conn = 连接()
    try:
        边 = conn.execute(
            "SELECT COUNT(*) FROM 租约边 WHERE 租约号=?", ("ls-reclaim-1",)
        ).fetchone()[0]
        池边 = conn.execute(
            "SELECT COUNT(*) FROM 租约边 WHERE 池键=?", (池,)
        ).fetchone()[0]
    finally:
        conn.close()
    assert 边 == 0, "回收后边行应撤下"
    assert 池边 == 0, "本池回收后不应残留边行"
    # 仅对本池断言账齐，避免与其他测试模块共享库时的全局孤儿干扰
    assert claimedge.边账()["孤立边"] == 0, "回收不得留下孤立边"
