"""Checks an email and password against the company ERP.

Fails closed: anything that is not clearly a successful login is refused.
"""
import logging
from dataclasses import dataclass

import httpx

log = logging.getLogger("printguard.erp")

OK, INVALID, UNAVAILABLE = "ok", "invalid", "unavailable"


@dataclass
class Result:
    status: str
    name: str = ""


def _lookup(data, dotted):
    for key in dotted.split("."):
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data


def send(cfg, email, password):
    fields = {cfg.email_field: email, cfg.password_field: password}
    body = {"json": fields} if cfg.format == "json" else {"data": fields}
    return httpx.post(
        cfg.url, headers={"Accept": "application/json", **cfg.headers},
        timeout=cfg.timeout_seconds, follow_redirects=False, **body)


def verify(cfg, email, password):
    try:
        resp = send(cfg, email, password)
    except Exception as e:      # network, certificate or address problem: block, never allow
        log.error("ERP not reachable: %s", type(e).__name__)
        return Result(UNAVAILABLE)
    return judge(cfg, resp)


def judge(cfg, resp):
    if resp.status_code in (400, 401, 403, 422):
        return Result(INVALID)
    if not 200 <= resp.status_code < 300:
        log.error("ERP login returned HTTP %s; check erp.url", resp.status_code)
        return Result(UNAVAILABLE)

    try:
        data = resp.json()
    except ValueError:
        data = None
    if not cfg.success_by_status_only:
        if data is None:
            log.error("ERP login did not return JSON; check erp.url")
            return Result(UNAVAILABLE)
        value = _lookup(data, cfg.success_field)
        if cfg.has_success_value:
            # Type matters: True must not match 1 or "true".
            good = type(value) is type(cfg.success_value) and value == cfg.success_value
        else:
            good = bool(value)
        if not good:
            return Result(INVALID)
    name = _lookup(data, cfg.name_field) if cfg.name_field else ""
    return Result(OK, str(name or ""))


def shape(value):
    """Keep field names, true/false and types. Hide everything else."""
    if isinstance(value, dict):
        return {k: shape(v) for k, v in value.items()}
    if isinstance(value, list):
        return [shape(v) for v in value[:1]]
    if value is None or isinstance(value, bool):
        return value
    return f"<{'text' if isinstance(value, str) else 'number'}>"
