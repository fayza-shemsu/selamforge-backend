API = "/api/v1"


def test_copilot_query_echoes_for_logged_in_user_only(pair):
    client, me, _ = pair

    ok = client.post(f"{API}/copilot/query", json={"query": "hello"}, headers=me.headers)
    assert ok.status_code == 200, ok.text
    assert ok.json() == {"answer": "You said: hello"}

    anonymous = client.post(f"{API}/copilot/query", json={"query": "hello"})
    assert anonymous.status_code in (401, 403)

    empty = client.post(f"{API}/copilot/query", json={"query": ""}, headers=me.headers)
    assert empty.status_code == 422
