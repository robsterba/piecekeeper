"""Workspace scoping: isolation between users, owner/superuser invite rights.

User A must never see workspace B's data or manage its invites unless they are
its owner (or the superuser). These paths are the scoping core the plan wants
at 100% coverage.
"""

import uuid

import pytest

from tests.conftest import bearer, create_invite, make_user, personal_workspace

BOB_PASSWORD = "bobpassword123"
CAROL_PASSWORD = "carolpassword123"
DAVE_PASSWORD = "davepassword123"


def _email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"


@pytest.fixture(scope="session")
async def cast(api, admin):
    """admin (superuser) + bob (member of admin's ws) + carol (member of bob's
    personal ws) + dave (member of admin's ws)."""
    admin_ws = await personal_workspace(api, admin["tokens"])

    bob_invite = await create_invite(api, admin["tokens"], admin_ws["id"])
    bob = await make_user(api, _email("bob"), BOB_PASSWORD, bob_invite["token"])
    bob_ws = await personal_workspace(api, bob["tokens"])

    carol_invite = await create_invite(api, bob["tokens"], bob_ws["id"])
    carol = await make_user(api, _email("carol"), CAROL_PASSWORD, carol_invite["token"])

    dave_invite = await create_invite(api, admin["tokens"], admin_ws["id"])
    dave = await make_user(api, _email("dave"), DAVE_PASSWORD, dave_invite["token"])

    return {
        "admin": admin,
        "bob": bob,
        "carol": carol,
        "dave": dave,
        "admin_ws": admin_ws,
        "bob_ws": bob_ws,
    }


async def _workspace_ids(api, tokens) -> list[str]:
    response = await api.get("/api/v1/workspaces", headers=bearer(tokens))
    assert response.status_code == 200
    return [w["id"] for w in response.json()]


async def test_bob_sees_only_his_workspaces(api, cast):
    ids = await _workspace_ids(api, cast["bob"]["tokens"])
    assert set(ids) == {cast["admin_ws"]["id"], cast["bob_ws"]["id"]}


async def test_dave_cannot_see_bobs_workspace(api, cast):
    """Scoping: dave is not a member of bob's workspace, so it never appears."""
    ids = await _workspace_ids(api, cast["dave"]["tokens"])
    assert cast["bob_ws"]["id"] not in ids
    assert cast["admin_ws"]["id"] in ids


async def test_unauthenticated_workspaces_rejected(api, cast):
    response = await api.get("/api/v1/workspaces")
    assert response.status_code == 401


async def test_member_cannot_create_invites(api, cast):
    response = await api.post(
        "/api/v1/invites",
        headers=bearer(cast["bob"]["tokens"]),
        json={"workspace_id": cast["admin_ws"]["id"]},
    )
    assert response.status_code == 403


async def test_nonmember_cannot_list_invites(api, cast):
    response = await api.get(
        "/api/v1/invites",
        headers=bearer(cast["carol"]["tokens"]),
        params={"workspace_id": cast["admin_ws"]["id"]},
    )
    assert response.status_code == 403


async def test_owner_and_superuser_can_list_invites(api, cast):
    owner_response = await api.get(
        "/api/v1/invites",
        headers=bearer(cast["bob"]["tokens"]),
        params={"workspace_id": cast["bob_ws"]["id"]},
    )
    assert owner_response.status_code == 200
    assert len(owner_response.json()) >= 1  # carol's used invite

    superuser_response = await api.get(
        "/api/v1/invites",
        headers=bearer(cast["admin"]["tokens"]),
        params={"workspace_id": cast["bob_ws"]["id"]},
    )
    assert superuser_response.status_code == 200


async def test_member_of_other_workspace_cannot_manage_invites(api, cast):
    response = await api.get(
        "/api/v1/invites",
        headers=bearer(cast["dave"]["tokens"]),
        params={"workspace_id": cast["bob_ws"]["id"]},
    )
    assert response.status_code == 403


async def test_invite_can_only_grant_member_role(api, cast):
    response = await api.post(
        "/api/v1/invites",
        headers=bearer(cast["bob"]["tokens"]),
        json={"workspace_id": cast["bob_ws"]["id"], "role": "owner"},
    )
    assert response.status_code == 422


async def test_revoke_invite_and_token_becomes_invalid(api, cast):
    invite = await create_invite(api, cast["bob"]["tokens"], cast["bob_ws"]["id"])

    revoked = await api.delete(
        f"/api/v1/invites/{invite['id']}", headers=bearer(cast["bob"]["tokens"])
    )
    assert revoked.status_code == 204

    gone = await api.delete(
        f"/api/v1/invites/{invite['id']}", headers=bearer(cast["bob"]["tokens"])
    )
    assert gone.status_code == 404

    from tests.conftest import register_user

    response = await register_user(
        api, _email("revoked"), "password123", invite_token=invite["token"]
    )
    assert response.status_code == 403


async def test_member_cannot_revoke_invites(api, cast):
    invite = await create_invite(api, cast["bob"]["tokens"], cast["bob_ws"]["id"])
    response = await api.delete(
        f"/api/v1/invites/{invite['id']}", headers=bearer(cast["carol"]["tokens"])
    )
    assert response.status_code == 403
