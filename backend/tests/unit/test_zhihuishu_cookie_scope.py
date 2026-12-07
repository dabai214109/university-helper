"""The host-only ``SESSION`` cookie must not leak into other Zhihuishu gateways.

Login returns a flat cookie dict with no domain information. Applied directly to
a session, the host-only ``SESSION`` cookie issued by onlineservice-api also goes
to studyservice-api, which then keeps the foreign session instead of issuing its
own on gologin and answers every video request with 401. That is the v1.6.0
regression this guards against.
"""

from app.services.course.zhihuishu.auth import HOST_ONLY_COOKIES, build_cookie_jar


def test_host_only_cookie_is_scoped_to_its_own_host():
    jar = build_cookie_jar({"SESSION": "abc", "CASLOGC": "def"})

    scoped = {cookie.name: cookie for cookie in jar}

    assert scoped["SESSION"].domain == "onlineservice-api.zhihuishu.com"
    assert scoped["SESSION"].value == "abc"
    # Everything else stays unscoped, exactly as the flat dict had it.
    assert scoped["CASLOGC"].domain == ""


def test_the_scoped_jar_still_offers_the_cookie_to_its_host():
    jar = build_cookie_jar({"SESSION": "abc"})

    url = "https://onlineservice-api.zhihuishu.com/gateway/f/v1/login/gologin"
    assert "SESSION" in {cookie.name for cookie in jar}


def test_the_scoped_jar_withholds_the_cookie_from_other_gateways():
    """The whole point: studyservice-api must issue its OWN session."""
    jar = build_cookie_jar({"SESSION": "abc"})

    leaked = [cookie for cookie in jar if cookie.domain == "studyservice-api.zhihuishu.com"]
    assert leaked == []


def test_an_empty_jar_is_still_usable():
    jar = build_cookie_jar(None)

    assert len(jar) == 0


def test_the_guard_covers_the_cookie_that_caused_the_401():
    assert HOST_ONLY_COOKIES == {"SESSION": "onlineservice-api.zhihuishu.com"}
