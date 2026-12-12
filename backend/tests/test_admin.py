"""Admin area: account management for superusers.

The accounts list and the admin flag exist so an instance owner can see who
signed up and hand out (or take back) admin rights. Two guards keep the
instance sane: nobody flips their own flag, and the last superuser cannot be
demoted.
"""

import uuid

from tests.conftest import ADMIN_EMAIL, bearer, invited_user


async def test_regular_users_are_locked_out(api, admin):
    user = await invited_user(api, admin, "admin", "password123")

    listing = await api.get("/api/v1/admin/users", headers=bearer(user["tokens"]))
    assert listing.status_code == 403
    promote = await api.patch(
        f"/api/v1/admin/users/{uuid.uuid4()}",
        headers=bearer(user["tokens"]),
        json={"is_superuser": True},
    )
    assert promote.status_code == 403


async def test_superuser_lists_accounts(api, admin):
    user = await invited_user(api, admin, "listed", "password123")

    response = await api.get("/api/v1/admin/users", headers=bearer(admin["tokens"]))
    assert response.status_code == 200
    accounts = response.json()
    by_email = {account["email"]: account for account in accounts}

    admin_row = by_email[ADMIN_EMAIL]
    assert admin_row["is_superuser"] is True
    assert admin_row["display_name"] is not None or admin_row["email"] == ADMIN_EMAIL

    user_row = by_email[user["user"]["email"]]
    assert user_row["is_superuser"] is False
    assert user_row["is_active"] is True
    assert "created_at" in user_row
    # Oldest first: the bootstrap owner anchors the list.
    assert accounts[0]["email"] == ADMIN_EMAIL


async def test_superuser_promotes_and_demotes(api, admin):
    user = await invited_user(api, admin, "promoted", "password123")

    promoted = await api.patch(
        f"/api/v1/admin/users/{user['user']['id']}",
        headers=bearer(admin["tokens"]),
        json={"is_superuser": True},
    )
    assert promoted.status_code == 200
    assert promoted.json()["is_superuser"] is True

    demoted = await api.patch(
        f"/api/v1/admin/users/{user['user']['id']}",
        headers=bearer(admin["tokens"]),
        json={"is_superuser": False},
    )
    assert demoted.status_code == 200
    assert demoted.json()["is_superuser"] is False

    # The promoted-then-demoted account can log in normally throughout.
    login = await api.post(
        "/api/v1/auth/login",
        json={"email": user["email"], "password": "password123"},
    )
    assert login.status_code == 200


async def test_cannot_flip_own_admin_flag(api, admin):
    # A second superuser keeps the last-superuser guard out of the way so
    # the self-modification guard is what fires.
    helper = await invited_user(api, admin, "selfguard", "password123")
    promoted = await api.patch(
        f"/api/v1/admin/users/{helper['user']['id']}",
        headers=bearer(admin["tokens"]),
        json={"is_superuser": True},
    )
    assert promoted.status_code == 200

    response = await api.patch(
        f"/api/v1/admin/users/{admin['user']['id']}",
        headers=bearer(admin["tokens"]),
        json={"is_superuser": False},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "ADMIN_SELF_MODIFICATION"

    restore = await api.patch(
        f"/api/v1/admin/users/{helper['user']['id']}",
        headers=bearer(admin["tokens"]),
        json={"is_superuser": False},
    )
    assert restore.status_code == 200


async def test_last_superuser_cannot_be_demoted(api, admin):
    # Promote a helper, demote the original owner — the helper is now the
    # only admin, and demoting them (by anyone, including themselves)
    # would leave the instance unadministered.
    helper = await invited_user(api, admin, "secondadmin", "password123")
    promoted = await api.patch(
        f"/api/v1/admin/users/{helper['user']['id']}",
        headers=bearer(admin["tokens"]),
        json={"is_superuser": True},
    )
    assert promoted.status_code == 200

    demoted = await api.patch(
        f"/api/v1/admin/users/{admin['user']['id']}",
        headers=bearer(helper["tokens"]),
        json={"is_superuser": False},
    )
    assert demoted.status_code == 200

    last = await api.patch(
        f"/api/v1/admin/users/{helper['user']['id']}",
        headers=bearer(helper["tokens"]),
        json={"is_superuser": False},
    )
    assert last.status_code == 403
    assert last.json()["detail"] == "ADMIN_LAST_SUPERUSER"

    # Restore the session owner for the rest of the suite.
    restore = await api.patch(
        f"/api/v1/admin/users/{admin['user']['id']}",
        headers=bearer(helper["tokens"]),
        json={"is_superuser": True},
    )
    assert restore.status_code == 200


async def test_unknown_account_is_404(api, admin):
    response = await api.patch(
        f"/api/v1/admin/users/{uuid.uuid4()}",
        headers=bearer(admin["tokens"]),
        json={"is_superuser": True},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "USER_NOT_FOUND"


async def test_admin_endpoints_require_auth(api):
    listing = await api.get("/api/v1/admin/users")
    assert listing.status_code == 401
