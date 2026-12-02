from uuid import uuid4

import pytest

from libs.messenger_common.models import Account, Profile, Session
from test_support.http import check, error, unauthenticated

pytestmark = pytest.mark.component


def test_registration_verification_login_profile(component):
    client, auth = component
    credentials = {"email": f"student-{uuid4().hex}@example.invalid", "password": "test-password"}
    registration = "/api/accounts"
    verification = "/api/accounts:verifyEmail"
    session = "/api/sessions"
    profile = "/api/profile"
    unauthenticated(client, [("GET", profile, {}), ("PATCH", profile, {"json":{"bio":"demo"}})])
    error(client.post(registration, json={"email":"bad", "password":"demo"}), 422)
    account = check(client.post(registration, json=credentials), 201, Account)
    assert account["email_verified"] is False
    error(client.post(registration, json=credentials), 409)
    error(client.post(session, json=credentials), 403)
    error(client.post(verification, json={"email": credentials["email"], "code":"wrong"}), 400)
    error(client.post(verification, json={"code":"314159"}), 422)
    verified = check(client.post(verification, json={"email": credentials["email"], "code":"314159"}), 200, Account)
    assert verified["email_verified"] is True
    error(client.post(session, json={"email":credentials["email"], "password":"wrong"}), 401)
    error(client.post(session, json={"email":credentials["email"]}), 422)
    token = check(client.post(session, json=credentials), 201, Session)["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert check(client.get(profile, headers=headers), 200, Profile)["user_id"] == account["id"]
    error(client.get(profile, headers=auth()), 403)
    error(client.patch(profile, headers=headers, json={}), 422)
    error(client.patch(profile, headers=auth(), json={"bio":"demo"}), 403)
    assert check(client.patch(profile, headers=headers, json={"bio":"demo"}), 200, Profile)["bio"] == "demo"
