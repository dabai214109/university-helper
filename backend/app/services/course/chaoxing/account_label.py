"""Decide how a freshly established Chaoxing session is labelled in the UI.

Kept separate from the API router so it can be unit-tested without FastAPI: the
original bug (reading ``result["nickname"]``, which the QR scan usually leaves
empty) lived exactly in this decision, and it made two different accounts show
the same numeric uid.
"""

from __future__ import annotations

from typing import Any


def resolve_account_label(
    qr_result: dict[str, Any] | None,
    login_result: Any,
) -> tuple[str, str]:
    """Return ``(display_name, uid)`` for a freshly established QR session.

    ``login_with_cookies`` reads the name from passport2 (``messageName``) and
    reports it as ``data.name``. The QR payload's own ``nickname`` is what the
    phone sent during the scan and is normally empty.
    """
    login_data = login_result.get("data") if isinstance(login_result, dict) else None
    if not isinstance(login_data, dict):
        login_data = {}
    name = str(login_data.get("name") or "").strip()
    if not name:
        name = str((qr_result or {}).get("nickname") or "").strip()
    uid = str((qr_result or {}).get("uid") or login_data.get("uid") or "").strip()
    return name, uid
