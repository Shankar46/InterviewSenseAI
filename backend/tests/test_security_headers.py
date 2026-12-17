def test_responses_include_baseline_browser_security_headers(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert response.headers["Permissions-Policy"] == "camera=(self), microphone=(self), geolocation=()"


def test_personal_api_responses_are_not_stored_by_shared_caches(client, make_user):
    headers, _ = make_user()
    response = client.get("/api/v1/profile", headers=headers)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"


def test_null_origin_is_not_allowed_by_default_cors_policy(client):
    response = client.get("/api/health", headers={"Origin": "null"})
    assert response.status_code == 200
    assert "Access-Control-Allow-Origin" not in response.headers
