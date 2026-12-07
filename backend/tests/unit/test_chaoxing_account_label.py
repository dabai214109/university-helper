"""The signed-in account label must be a NAME, not a numeric uid.

`login_with_cookies` resolves the display name from passport2 (`messageName`) and
returns it as ``data.name``. The QR callback used to read ``result["nickname"]``
instead — the value the phone sends during the scan, which is normally empty — so
the vault stored an empty nickname and the page fell back to the numeric uid
(``用户：2410532220``). Two accounts then looked identical.
"""

from app.services.course.chaoxing.signin import ChaoxingSigninClient


def _client():
    client = ChaoxingSigninClient()
    client.session.cookies.set("_uid", "2410532220")
    client.session.cookies.set("fid", "354614326")
    return client


class _Probe:
    status_code = 200
    text = "<html><body>course list markup</body></html>"


def test_cookie_login_reports_the_resolved_name_under_data_name(monkeypatch):
    client = _client()
    monkeypatch.setattr(client.session, "post", lambda *a, **k: _Probe())
    monkeypatch.setattr(client, "_fetch_account_name", lambda: "张三")

    result = client.login_with_cookies({"_uid": "2410532220", "fid": "354614326"})

    assert result["status"] is True
    # This is the exact key the API layer must read.
    assert result["data"]["name"] == "张三"
    assert "nickname" not in result["data"], "接口层不该去读这个不存在的键"


def test_cookie_login_falls_back_to_the_uid_when_no_name_is_available(monkeypatch):
    """A markup change must not cost us the session, only the pretty label."""
    client = _client()
    monkeypatch.setattr(client.session, "post", lambda *a, **k: _Probe())
    monkeypatch.setattr(client, "_fetch_account_name", lambda: "")

    result = client.login_with_cookies({"_uid": "2410532220", "fid": "354614326"})

    assert result["status"] is True
    assert result["data"]["name"] == client.username or result["data"]["name"] == "2410532220"


def test_two_different_accounts_resolve_different_labels(monkeypatch):
    """The reported symptom: both accounts showed the same numeric id."""
    labels = []
    for uid, name in (("2410532220", "张三"), ("2410532221", "李四")):
        client = ChaoxingSigninClient()
        client.session.cookies.set("_uid", uid)
        client.session.cookies.set("fid", "354614326")
        monkeypatch.setattr(client.session, "post", lambda *a, **k: _Probe())
        monkeypatch.setattr(client, "_fetch_account_name", lambda n=name: n)

        result = client.login_with_cookies({"_uid": uid, "fid": "354614326"})
        labels.append(result["data"]["name"])

    assert labels == ["张三", "李四"], "两个账号必须能区分开"


# ── API layer: the name actually stored on the session ───────────────────────
#
# Extracted so this decision is testable without spinning a QR worker; the
# original bug lived exactly here (reading result["nickname"], which is empty).


def _resolve():
    from app.services.course.chaoxing.account_label import resolve_account_label

    return resolve_account_label


def test_the_api_prefers_the_name_resolved_by_the_signin_client():
    name, uid = _resolve()(
        {"nickname": "", "uid": ""},
        {"status": True, "data": {"name": "张三", "uid": "2410532220"}},
    )

    assert name == "张三", "扫码 payload 没昵称时，必须用登录客户端解析出来的名字"
    assert uid == "2410532220"


def test_the_api_falls_back_to_the_qr_nickname_when_the_client_has_none():
    name, _uid = _resolve()(
        {"nickname": "手机上的昵称", "uid": "1"},
        {"status": True, "data": {"name": ""}},
    )

    assert name == "手机上的昵称"


def test_the_api_never_invents_a_name_when_nothing_is_available():
    name, uid = _resolve()({"nickname": "", "uid": "2410532220"}, {"status": False})

    assert name == ""
    assert uid == "2410532220"


# ── both sign-in paths must persist the jar ─────────────────────────────────
#
# A password login used to live only in memory, so a task started afterwards
# failed with "Missing credentials": the payload carries no password and the
# vault was empty. Only the QR path ever wrote the vault.
#
# The endpoint module needs FastAPI, which this machine cannot install, so these
# assert on the source instead of importing it. tools/check_undefined_names.py
# covers the import-level mistakes that a source check cannot.

import inspect
from pathlib import Path

_API_SRC = (
    Path(__file__).resolve().parents[2] / "app" / "api" / "v1" / "chaoxing.py"
).read_text(encoding="utf-8")


def test_the_password_login_path_stores_the_session():
    body = _API_SRC[_API_SRC.index("async def chaoxing_login("):]
    body = body[: body.index("@router.get(\"/courses\")")]

    assert "_store_session_after_login(user_id, result)" in body, (
        "密码登录成功后必须把 cookie 落进 vault，否则任务会报 Missing credentials"
    )


def test_the_shared_helper_writes_cookies_name_and_uid():
    body = _API_SRC[_API_SRC.index("def _store_session_after_login("):]
    body = body[: body.index("_qr_sessions: dict")]

    assert "chaoxing_cookie_vault.set(" in body
    assert "nickname=name" in body
    assert "uid=uid" in body
    assert "except Exception" in body, "存储失败不能把登录变成失败"


def test_the_qr_path_still_stores_the_session():
    body = _API_SRC[_API_SRC.index("def login_worker("):]
    body = body[: body.index("Only now is the session usable")]

    assert "chaoxing_cookie_vault.set(" in body
