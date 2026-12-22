import pytest
from conftest import erp_cfg

from printguard import erp
from printguard.config import ErpConfig


@pytest.mark.parametrize("code,body,want", [
    (200, {"success": True, "user": {"name": "Mary"}}, erp.OK),
    (200, {"success": False}, erp.INVALID),
    (200, {"success": "true"}, erp.INVALID),
    (200, {"success": 1}, erp.INVALID),
    (200, {}, erp.INVALID),
    (200, "<html>login page</html>", erp.UNAVAILABLE),
    (401, {}, erp.INVALID), (422, {}, erp.INVALID),
    (302, {}, erp.UNAVAILABLE), (404, {}, erp.UNAVAILABLE), (500, {"success": True}, erp.UNAVAILABLE),
])
def test_erp_answers(fake_erp, code, body, want):
    fake_erp.update(code=code, body=body)
    assert erp.verify(erp_cfg(fake_erp), "a@b.c", "pw").status == want


def test_erp_timeout_and_down_block(fake_erp):
    fake_erp["delay"] = 1
    assert erp.verify(erp_cfg(fake_erp), "a@b.c", "pw").status == erp.UNAVAILABLE
    assert erp.verify(erp_cfg(fake_erp, url="http://127.0.0.1:1/"), "a", "b").status == erp.UNAVAILABLE


def test_unsafe_config_refused():
    with pytest.raises(ValueError):
        ErpConfig(url="http://erp/login", success_field="x")
    with pytest.raises(ValueError):
        ErpConfig(url="https://erp/login")


def test_erp_checker_hides_values():
    assert erp.shape({"ok": True, "token": "abc", "user": {"id": 5, "roles": ["x", "y"]}}) == \
        {"ok": True, "token": "<text>", "user": {"id": "<number>", "roles": ["<text>"]}}
