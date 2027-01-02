import uuid

import pytest

API = "/api/v1"


def _new_unit(client, headers, **extra):
    r = client.post(
        f"{API}/org-units",
        json={"name": f"Geo {uuid.uuid4().hex[:8]}", "unit_type": "department", **extra},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_admin_can_set_coordinates_and_radius(tenants):
    client, a = tenants.client, tenants.a
    unit = _new_unit(client, a.headers)
    assert unit["latitude"] is None and unit["allowed_radius_meters"] == 150

    r = client.patch(
        f"{API}/org-units/{unit['id']}",
        json={"latitude": 9.03, "longitude": 38.74, "allowed_radius_meters": 200},
        headers=a.headers,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["latitude"] == pytest.approx(9.03)
    assert body["longitude"] == pytest.approx(38.74)
    assert body["allowed_radius_meters"] == 200

    listed = client.get(f"{API}/org-units", headers=a.headers).json()
    mine = next(u for u in listed if u["id"] == unit["id"])
    assert mine["latitude"] == pytest.approx(9.03)


def test_unit_can_be_created_with_coordinates(tenants):
    client, a = tenants.client, tenants.a
    unit = _new_unit(client, a.headers, latitude=9.01, longitude=38.75)
    assert unit["latitude"] == pytest.approx(9.01)
    assert unit["longitude"] == pytest.approx(38.75)
    assert unit["allowed_radius_meters"] == 150  # default kept


def test_coordinates_can_be_cleared(tenants):
    client, a = tenants.client, tenants.a
    unit = _new_unit(client, a.headers, latitude=9.0, longitude=38.0)
    r = client.patch(
        f"{API}/org-units/{unit['id']}",
        json={"latitude": None, "longitude": None},
        headers=a.headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["latitude"] is None and r.json()["longitude"] is None


@pytest.mark.parametrize(
    "bad",
    [
        {"latitude": 91, "longitude": 38},
        {"latitude": 9, "longitude": -181},
        {"latitude": 9, "longitude": 38, "allowed_radius_meters": 0},
        {"latitude": 9, "longitude": 38, "allowed_radius_meters": 10001},
    ],
)
def test_invalid_values_are_rejected(tenants, bad):
    client, a = tenants.client, tenants.a
    unit = _new_unit(client, a.headers)
    r = client.patch(f"{API}/org-units/{unit['id']}", json=bad, headers=a.headers)
    assert r.status_code == 422


def test_latitude_and_longitude_must_come_together(tenants):
    client, a = tenants.client, tenants.a
    unit = _new_unit(client, a.headers)
    r = client.patch(f"{API}/org-units/{unit['id']}", json={"latitude": 9.0}, headers=a.headers)
    assert r.status_code == 422
    r = client.post(
        f"{API}/org-units",
        json={"name": "Half", "unit_type": "department", "longitude": 38.0},
        headers=a.headers,
    )
    assert r.status_code == 422
    # the failed update must not have changed anything
    listed = client.get(f"{API}/org-units", headers=a.headers).json()
    assert next(u for u in listed if u["id"] == unit["id"])["latitude"] is None


def test_other_org_cannot_change_my_units_coordinates(pair):
    client, me, other = pair
    r = client.patch(
        f"{API}/org-units/{me.unit_id}",
        json={"latitude": 1.0, "longitude": 1.0},
        headers=other.headers,
    )
    assert r.status_code == 404
