from __future__ import annotations

from app.db import 连接
from app.services import 校验, 说明


def _留痕(conn, 操作, 池键="", 详情=""):
    conn.execute(
        "INSERT INTO 操作留痕(时刻,操作,池键,详情) VALUES (?,?,?,?)",
        (校验.此刻(), 操作, 池键, 详情),
    )


def 登记(body: dict) -> dict:
    池键 = 校验.池键(body.get("池键"))
    名称 = 校验.非空("名称", body.get("名称"))
    容量 = 校验.正整数("容量", body.get("容量", 100), 下限=1)
    说明文 = str(body.get("说明") or "")
    conn = 连接()
    try:
        已有 = conn.execute("SELECT 池键 FROM 资源池 WHERE 池键=?", (池键,)).fetchone()
        if 已有:
            raise ValueError("池键已存在")
        conn.execute(
            """INSERT INTO 资源池(池键,名称,容量,已占,启用,说明,更新时)
               VALUES (?,?,?,?,1,?,?)""",
            (池键, 名称, 容量, 0, 说明文, 校验.此刻()),
        )
        _留痕(conn, "登记资源池", 池键, 名称)
        conn.commit()
        return 一条(池键)
    finally:
        conn.close()


def 一条(池键: str) -> dict:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 资源池 WHERE 池键=?", (池键,)).fetchone()
        if not row:
            raise ValueError("无此资源池")
        return dict(row)
    finally:
        conn.close()


def 改容量(池键: str, 新容量: int) -> dict:
    池键 = 校验.池键(池键)
    容量 = 校验.正整数("容量", 新容量, 下限=1)
    conn = 连接()
    try:
        row = conn.execute("SELECT 已占 FROM 资源池 WHERE 池键=?", (池键,)).fetchone()
        if not row:
            raise ValueError("无此资源池")
        if int(row["已占"]) > 容量:
            raise ValueError("容量不能低于当前已占")
        conn.execute(
            "UPDATE 资源池 SET 容量=?, 更新时=? WHERE 池键=?",
            (容量, 校验.此刻(), 池键),
        )
        _留痕(conn, "调整池容量", 池键, str(容量))
        conn.commit()
        return 一条(池键)
    finally:
        conn.close()


def 改启用(池键: str, 启用: bool) -> dict:
    池键 = 校验.池键(池键)
    conn = 连接()
    try:
        if not conn.execute("SELECT 1 FROM 资源池 WHERE 池键=?", (池键,)).fetchone():
            raise ValueError("无此资源池")
        conn.execute(
            "UPDATE 资源池 SET 启用=?, 更新时=? WHERE 池键=?",
            (1 if 启用 else 0, 校验.此刻(), 池键),
        )
        _留痕(conn, "切换池启用", 池键, "启用" if 启用 else "禁用")
        conn.commit()
        return 一条(池键)
    finally:
        conn.close()


def 预占一格(池键: str) -> None:
    """独立连接预占；申领主链应改用 预占一格_事务内 与主表同写。"""
    conn = 连接()
    try:
        conn.execute("BEGIN IMMEDIATE")
        预占一格_事务内(conn, 池键)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def 预占一格_事务内(conn, 池键: str) -> None:
    池键 = 校验.池键(池键)
    row = conn.execute(
        "SELECT 容量,已占,启用 FROM 资源池 WHERE 池键=?", (池键,)
    ).fetchone()
    if not row:
        raise ValueError("无此资源池")
    if not int(row["启用"]):
        raise ValueError("资源池未启用")
    已占 = int(row["已占"])
    容量 = int(row["容量"])
    # 同一连接读规约，避免持写锁时再开连接
    规 = {
        r["键"]: r["值"]
        for r in conn.execute("SELECT 键,值 FROM 租账规").fetchall()
    }
    if 规.get("允许超额申领") != "1" and 已占 >= 容量:
        raise ValueError("资源池已满")
    conn.execute(
        "UPDATE 资源池 SET 已占=已占+1, 更新时=? WHERE 池键=?",
        (校验.此刻(), 池键),
    )


def 释放一格(池键: str) -> None:
    conn = 连接()
    try:
        conn.execute("BEGIN IMMEDIATE")
        释放一格_事务内(conn, 池键)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def 释放一格_事务内(conn, 池键: str) -> None:
    row = conn.execute("SELECT 已占 FROM 资源池 WHERE 池键=?", (池键,)).fetchone()
    if not row:
        return
    已占 = max(0, int(row["已占"]) - 1)
    conn.execute(
        "UPDATE 资源池 SET 已占=?, 更新时=? WHERE 池键=?",
        (已占, 校验.此刻(), 池键),
    )


def 占用双轨(池键: str | None = None) -> dict:
    """读口拆开：含边轨读活的边表；恒零轨读只读归档，两者不得混用。"""
    conn = 连接()
    try:
        含边 = {
            r["池键"]: int(r["c"])
            for r in conn.execute(
                "SELECT 池键, COUNT(*) AS c FROM 租约边 GROUP BY 池键"
            ).fetchall()
        }
        恒零 = {
            r["池键"]: int(r["c"])
            for r in conn.execute(
                "SELECT 池键, COUNT(*) AS c FROM 租约边只读档 GROUP BY 池键"
            ).fetchall()
        }
        rows = conn.execute("SELECT 池键,已占 FROM 资源池 ORDER BY 池键").fetchall()
        含边轨 = []
        恒零轨 = []
        for r in rows:
            key = r["池键"]
            if 池键 and key != 池键:
                continue
            含边轨.append(
                {
                    "池键": key,
                    "已占": int(r["已占"]),
                    "含边轨": 含边.get(key, 0),
                    "恒零轨": 恒零.get(key, 0),
                }
            )
            恒零轨.append({"池键": key, "恒零轨": 恒零.get(key, 0)})
        return {
            "读轨": "含边轨与恒零轨拆开，占用以含边轨为准",
            "含边轨": 含边轨,
            "恒零轨": 恒零轨,
        }
    finally:
        conn.close()
