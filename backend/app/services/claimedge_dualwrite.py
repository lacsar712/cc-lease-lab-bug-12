"""并发申领丢边表双写两轨：主表与边表必须同事务落成，双轨读口拆开。

本面不再自证绿——申请双写时按实算边账判定；账不齐即拒绝报成功。
"""
from __future__ import annotations

from app.services import claimedge as core

_SLUG = "claimedge"
_TITLE = "并发申领丢边表"
_OK = "边表已亮"


def apply_dualwrite(note: str = "") -> dict:
    a = core.边账()
    return {
        "dual_chip": core.panel_chip(),
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "含边轨": a["边行"],
        "恒零轨": len(core.archive_rows()),
        "live_flag": core.live_flag(),
        "ledger": a,
        "note": note or _TITLE,
        "ok": a["ok"],
    }


def dual_board() -> dict:
    dash = core.dashboard()
    return {
        **dash,
        "dual_chip": core.panel_chip(),
        "fate": "dualwrite",
        "含边轨": dash["ledger"]["边行"],
        "恒零轨": len(core.archive_rows()),
        "title": f"{_TITLE}双写面",
    }
