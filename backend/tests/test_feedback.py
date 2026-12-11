"""Feedback box: any user submits, superusers review and clean up.

The mechanism is deliberately self-hosted: rows live in the instance DB —
no external service, no email.
"""

import uuid

from tests.conftest import bearer, invited_user, login


async def test_user_submits_feedback(api, admin):
    user = await invited_user(api, admin, "feedback", "password123")

    response = await api.post(
        "/api/v1/feedback",
        headers=bearer(user["tokens"]),
        json={"kind": "idea", "message": "A pieces filter in the collection would help"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["kind"] == "idea"
    assert body["message"] == "A pieces filter in the collection would help"
    assert body["user"]["email"] == user["user"]["email"]


async def test_feedback_validation(api, admin):
    user = await invited_user(api, admin, "fbval", "password123")

    # Empty message and unknown kinds are rejected.
    empty = await api.post("/api/v1/feedback", headers=bearer(user["tokens"]), json={"message": ""})
    assert empty.status_code == 422
    bad_kind = await api.post(
        "/api/v1/feedback", headers=bearer(user["tokens"]), json={"kind": "rant", "message": "x"}
    )
    assert bad_kind.status_code == 422
    too_long = await api.post(
        "/api/v1/feedback",
        headers=bearer(user["tokens"]),
        json={"message": "x" * 2001},
    )
    assert too_long.status_code == 422


async def test_regular_users_cannot_review_feedback(api, admin):
    user = await invited_user(api, admin, "fbpriv", "password123")

    listing = await api.get("/api/v1/feedback", headers=bearer(user["tokens"]))
    assert listing.status_code == 403
    deleted = await api.delete(f"/api/v1/feedback/{uuid.uuid4()}", headers=bearer(user["tokens"]))
    assert deleted.status_code == 403


async def test_superuser_lists_and_deletes_feedback(api, admin):
    user = await invited_user(api, admin, "fbadmin", "password123")
    await api.post(
        "/api/v1/feedback",
        headers=bearer(user["tokens"]),
        json={"kind": "bug", "message": "Timer keeps running after reload"},
    )
    await api.post(
        "/api/v1/feedback",
        headers=bearer(admin["tokens"]),
        json={"kind": "question", "message": "Can we export stats?"},
    )

    listing = await api.get("/api/v1/feedback", headers=bearer(admin["tokens"]))
    assert listing.status_code == 200
    entries = listing.json()
    assert len(entries) >= 2
    kinds = {entry["kind"] for entry in entries}
    assert {"bug", "question"} <= kinds
    # Newest first, with the author identified for follow-up.
    assert entries[0]["message"] == "Can we export stats?"
    assert entries[0]["user"]["email"] == admin["email"]

    feedback_id = entries[0]["id"]
    deleted = await api.delete(f"/api/v1/feedback/{feedback_id}", headers=bearer(admin["tokens"]))
    assert deleted.status_code == 204
    missing = await api.delete(f"/api/v1/feedback/{feedback_id}", headers=bearer(admin["tokens"]))
    assert missing.status_code == 404

    listing = await api.get("/api/v1/feedback", headers=bearer(admin["tokens"]))
    assert all(entry["id"] != feedback_id for entry in listing.json())


async def test_feedback_requires_auth(api):
    response = await api.post("/api/v1/feedback", json={"message": "anonymous"})
    assert response.status_code == 401


async def test_login_still_works_after_feedback_module_added(api, admin):
    # Guard: the new router must not disturb the auth wiring.
    tokens = await login(api, admin["email"], admin["password"])
    assert "access_token" in tokens
