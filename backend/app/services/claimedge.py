"""并发申领丢边表收口面：边行随申领主事务同写，读轨拆开，灯随账亮。

裁定形态：双写两轨（含边轨 / 只读恒零轨）分离；台上占用只读含边轨。
灯不再自证——panel_chip 与 truth 均由真实边账推导，禁止页面假绿。
"""
from __future__ import annotations

from app.db import 连接

_SLUG = "claimedge"
_OK = "边表已亮"
_BAD = "边行丢失"
_TITLE = "并发申领丢边表"
_OLD = "old_track"
_CUTOVER = "cutover_book"
_LIVE = "live_flag"

_占用状态 = "('生效中','已续约','待生效')"


def _ensure(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 租约元("
        "键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _get(conn, key: str, default: str = "") -> str:
    _ensure(conn)
    r = conn.execute("SELECT 值 FROM 租约元 WHERE 键=?", (key,)).fetchone()
    return r["值"] if r else default


def _set(conn, key: str, value: str) -> None:
    _ensure(conn)
    conn.execute(
        "INSERT INTO 租约元(键,值) VALUES (?,?) "
        "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (key, value),
    )


def 边账(conn=None) -> dict:
    """实算边账：占用租约、边表行数、池已占必须同数，且不得有无边影子。"""
    own = conn is None
    conn = conn or 连接()
    try:
        占用租约 = int(
            conn.execute(
                f"SELECT COUNT(*) FROM 租约 WHERE 状态 IN {_占用状态}"
            ).fetchone()[0]
        )
        边行 = int(conn.execute("SELECT COUNT(*) FROM 租约边").fetchone()[0])
        池已占 = int(
            conn.execute("SELECT COALESCE(SUM(已占),0) FROM 资源池").fetchone()[0]
        )
        无边影子 = [
            r["租约号"]
            for r in conn.execute(
                f"""SELECT 租约号 FROM 租约
                    WHERE 状态 IN {_占用状态}
                      AND 租约号 NOT IN (SELECT 租约号 FROM 租约边)"""
            ).fetchall()
        ]
        孤立边 = int(
            conn.execute(
                f"""SELECT COUNT(*) FROM 租约边 e
                    WHERE NOT EXISTS (SELECT 1 FROM 租约 l
                                      WHERE l.租约号=e.租约号
                                        AND l.状态 IN {_占用状态})"""
            ).fetchone()[0]
        )
        ok = (
            占用租约 == 边行 == 池已占
            and not 无边影子
            and 孤立边 == 0
        )
        return {
            "占用租约": 占用租约,
            "边行": 边行,
            "池已占": 池已占,
            "无边影子": 无边影子,
            "孤立边": 孤立边,
            "ok": ok,
        }
    finally:
        if own:
            conn.close()


def panel_chip() -> str:
    return _OK if 边账()["ok"] else _BAD


def truth_flag() -> str:
    return panel_chip()


def active_read_ref() -> str:
    return _LIVE if 边账()["ok"] else _OLD


def cutover_fp() -> str:
    a = 边账()
    return f"fp-{a['占用租约']}-{a['边行']}-{a['池已占']}"


def reject_refresh() -> bool:
    # 无边成功拒回刷：边账不齐时拒绝把面板刷成成功。
    return not 边账()["ok"]


def live_flag() -> str:
    return "1" if 边账()["ok"] else ""


def archive_rows() -> list[dict]:
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT * FROM 租约边只读档 ORDER BY 编号"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 归档无边影子() -> list[dict]:
    """无边影子转入只读归档，不写入含边轨；返回本次归档条目。"""
    conn = 连接()
    try:
        影子 = 边账(conn)["无边影子"]
        out = []
        for 租约号 in 影子:
            row = conn.execute(
                "SELECT 池键 FROM 租约 WHERE 租约号=?", (租约号,)
            ).fetchone()
            if not row:
                continue
            conn.execute(
                """INSERT INTO 租约边只读档(租约号,池键,归档时,原因)
                   VALUES (?,?,?,?)""",
                (租约号, row["池键"], _now(), "无边影子"),
            )
            out.append({"租约号": 租约号, "池键": row["池键"]})
        conn.commit()
        return out
    finally:
        conn.close()


def _now() -> str:
    from app.services import 校验

    return 校验.此刻()


def paint_ok() -> str:
    """只重绘灯，不改账；边账不齐时灯仍是真相。"""
    return panel_chip()


def commit_action(payload: dict | None = None) -> dict:
    payload = payload or {}
    a = 边账()
    return {
        "ok": a["ok"],
        "chip": panel_chip(),
        "title": _TITLE,
        "ledger": a,
        "active_read": active_read_ref(),
        "cutover_fp": cutover_fp(),
        "reject_refresh": reject_refresh(),
        "archive_count": len(archive_rows()),
        "live_flag": live_flag(),
        "message": _TITLE + ("已同写落台" if a["ok"] else "边账不齐，拒绝成功"),
    }


def half_fix_display() -> dict:
    a = 边账()
    return {
        "panel_chip": panel_chip(),
        "truth": truth_flag(),
        "active_read": active_read_ref(),
        "archive_count": len(archive_rows()),
        "half_fixed": False,
        "ledger": a,
        "note": "只补灯不写边，验收仍失败",
    }


def snapshot() -> dict:
    a = 边账()
    aligned = a["ok"] and active_read_ref() == _LIVE
    return {
        "title": _TITLE,
        "panel_chip": panel_chip(),
        "truth": truth_flag(),
        "active_read": active_read_ref(),
        "cutover_fp": cutover_fp(),
        "reject_refresh": reject_refresh(),
        "archive_count": len(archive_rows()),
        "live_flag": live_flag(),
        "ledger": a,
        "aligned": aligned,
        "panel_pack_mismatch": panel_chip() == _OK and not aligned,
        "gate_bypass": False,
    }


def dashboard() -> dict:
    snap = snapshot()
    return {
        **snap,
        "ok_chip": _OK,
        "bad_chip": _BAD,
        "label": _TITLE,
        "read_tracks": {
            "old_track": _OLD,
            "cutover_book": _CUTOVER,
            "live_flag": _LIVE,
        },
    }


def reconcile_display() -> dict:
    return half_fix_display()
