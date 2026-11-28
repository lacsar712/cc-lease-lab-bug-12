"""并发申领丢边表切流账册：无边影子归档，读集合改道含边轨。

指纹由实算边账生成；边账不齐时拒绝回刷为成功。
"""
from __future__ import annotations

from app.services import claimedge as core

_SLUG = "claimedge"
_TITLE = "并发申领丢边表"
_OK = "边表已亮"


def append_cutover(ref_id: int, note: str = "") -> dict:
    归档 = core.归档无边影子()
    a = core.边账()
    return {
        "ref_id": ref_id,
        "note": note or _TITLE,
        "panel": core.panel_chip(),
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "cutover_fp": core.cutover_fp(),
        "reject_refresh": core.reject_refresh(),
        "归档": 归档,
        "ledger": a,
        "ok": a["ok"],
    }


def board() -> dict:
    dash = core.dashboard()
    dash["fate"] = "cutover_book"
    return dash
