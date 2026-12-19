import uuid
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from app.core.config import settings
from app.core.security import decode_token
from app.main import app

URL = "/api/v1/employees"


def forge(claims, secret=None):
    return jwt.encode(claims, secret or settings.secret_key, algorithm=settings.algorithm)


def claims(**over):
    base = {
        "org_id": str(uuid.uuid4()),
        "sub": str(uuid.uuid4()),
        "role": "admin",
        "exp": datetime.utcnow() + timedelta(minutes=5),
    }
    base.update(over)
    return base


def get(token):
    return TestClient(app).get(URL, headers={"Authorization": f"Bearer {token}"})


def test_expired_token_is_401():
    assert get(forge(claims(exp=datetime.utcnow() - timedelta(minutes=1)))).status_code == 401


@pytest.mark.parametrize("bad", [None, "", "not-a-uuid", 12345])
def test_bad_org_id_is_401(bad):
    assert get(forge(claims(org_id=bad))).status_code == 401


def test_missing_org_id_is_401():
    c = claims()
    c.pop("org_id")
    assert get(forge(c)).status_code == 401


def test_dangling_org_and_unknown_user_is_401():
    assert get(forge(claims())).status_code == 401


def test_unknown_user_in_real_org_is_401(pair):
    client, me, other = pair
    org_id = decode_token(me.headers["Authorization"].split(" ", 1)[1])["org_id"]
    assert get(forge(claims(org_id=org_id))).status_code == 401


def test_user_from_another_org_is_401(pair):
    client, me, other = pair
    mine = decode_token(me.headers["Authorization"].split(" ", 1)[1])
    theirs = decode_token(other.headers["Authorization"].split(" ", 1)[1])
    swapped = claims(org_id=theirs["org_id"], sub=mine["sub"])
    assert get(forge(swapped)).status_code == 401


def test_wrong_secret_is_401():
    assert get(forge(claims(), secret="x" * 32)).status_code == 401


def test_garbage_and_missing_token_are_401():
    assert get("garbage").status_code == 401
    assert TestClient(app).get(URL).status_code == 401


def test_decode_token_rejects_non_uuid_claims():
    with pytest.raises(ValueError):
        decode_token(forge(claims(org_id="nope")))
    with pytest.raises(ValueError):
        decode_token(forge(claims(sub="nope")))


def test_valid_token_still_works(pair):
    client, me, other = pair
    assert client.get(URL, headers=me.headers).status_code == 200
