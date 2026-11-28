"""失败测乙：互证按齐边误判占用，再红；占用读口必须拆开。

读集合改道：台上占用改读含边轨，恒零轨单独读，不得混用。
"""
import os
import tempfile
from pathlib import Path

os.environ.setdefault("数据目录", tempfile.mkdtemp())
os.environ.setdefault("夹具目录", str(Path(__file__).resolve().parents[2] / "fixtures"))

from fastapi.testclient import TestClient

from app import seed
from app.db import 连接
from app.factory import create_app
from app.services import 资源, 租约, 互证

池 = "pool-edge-b"


def setup_module():
    seed.初始化库()
    try:
        资源.登记({"池键": 池, "名称": "边表乙池", "容量": 8})
    except ValueError:
        pass
    租约.申领(
        {"池键": 池, "租户": "edge-team-b", "租约号": "ls-edge-b-1", "立即生效": True}
    )


def test_乙_占用读口拆开且互证校验边账():
    client = TestClient(create_app())
    r = client.post("/api/登录", json={"账号": "admin", "密码": "123456"})
    assert r.status_code == 200

    # 读口拆开：含边轨与恒零轨必须分开暴露
    r2 = client.get("/api/占用/双轨")
    assert r2.status_code == 200, "占用读口未拆开（含边轨/恒零轨）"
    body = r2.json()
    assert "含边轨" in body and "恒零轨" in body, "双轨读口缺失"

    pool_b = next(x for x in body["含边轨"] if x["池键"] == 池)
    assert pool_b["含边轨"] == 1, "含边轨必须读边表行"
    assert pool_b["恒零轨"] == 0, "恒零轨是旧读口，单独保留"

    # 造一条无边影子租约：申领主表落成但边行丢失
    conn = 连接()
    try:
        conn.execute(
            """INSERT INTO 租约(租约号,池键,租户,状态,申领时,生效时,到期时刻,续约次数,更新时)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                "ls-edge-b-miss",
                池,
                "edge-team-b",
                "生效中",
                "2026-01-01T00:00:00Z",
                "2026-01-01T00:00:00Z",
                "2030-01-01T00:00:00Z",
                0,
                "2026-01-01T00:00:00Z",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    # 互证不得按“齐边灯亮”误判占用，必须点出无边租约
    rep = 互证.跑一次()
    assert rep["是否全部对齐"] is False
    assert "边" in rep["差异摘要"], "互证未校验边账，按齐边误判占用"
