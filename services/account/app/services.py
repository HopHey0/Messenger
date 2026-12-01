import hashlib
import hmac
import logging
import secrets
from datetime import timedelta

import jwt

from libs.messenger_common.events import EventEnvelope, Outbox
from libs.messenger_common.models import Account, view
from libs.messenger_common.web import ApiError, new_id, now, timestamp


class ConsoleMail:
    def send(self, email, code):
        # The console identifies the delivery attempt. Codes are read via the
        # configured development code or through the injected memory backend.
        logging.getLogger(__name__).info("verification_email_enqueued")


class MemoryMail:
    def __init__(self):
        self.messages = {}

    def send(self, email, code):
        self.messages[email] = code


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()


def code_hash(secret, code):
    return hmac.digest(secret.encode(), code.encode(), "sha256").hex()


def register(ctx, body, mail):
    code = ctx.settings.dev_fixed_verification_code or f"{secrets.randbelow(1_000_000):06}"
    salt = secrets.token_hex(16)
    account = {"id": new_id(), "email": body.email, "email_verified": False, "created_at": timestamp(),
               "salt": salt, "password_hash": password_hash(body.password, salt)}
    with ctx.repo.transaction() as tx:
        if tx.get("accounts", body.email):
            raise ApiError(409)
        tx.put("accounts", body.email, account)
        tx.put("profiles", account["id"], {"user_id": account["id"], "display_name": "", "avatar_file_id": None, "bio": ""})
        tx.put("verification", body.email, {
            "code": code_hash(ctx.settings.jwt_secret, code), "attempts": 0,
            "expires": (now() + timedelta(minutes=10)).timestamp(),
        })
        mail.send(body.email, code)
    return view(Account, account)


def verify(ctx, body):
    email = body.email.casefold()
    failed = False
    with ctx.repo.transaction() as tx:
        account = tx.get("accounts", email)
        challenge = tx.get("verification", email)
        if account and account["email_verified"]:
            raise ApiError(409)
        if not challenge or challenge["expires"] <= now().timestamp() or challenge["attempts"] >= 5:
            raise ApiError(400, "Код недействителен")
        if not hmac.compare_digest(challenge["code"], code_hash(ctx.settings.jwt_secret, body.code)):
            challenge["attempts"] += 1
            tx.put("verification", email, challenge)
            failed = True
        else:
            account["email_verified"] = True
            tx.put("accounts", email, account)
            tx.delete("verification", email)
    if failed:
        raise ApiError(400, "Код недействителен")
    return view(Account, account)


def login(ctx, body):
    with ctx.repo.transaction() as tx:
        account = tx.get("accounts", body.email)
        salt = account["salt"] if account else "00" * 16
        actual = password_hash(body.password, salt)
        if not account or not hmac.compare_digest(actual, account["password_hash"]):
            raise ApiError(401)
        if not account["email_verified"]:
            raise ApiError(403)
        sid = new_id()
        expires = now() + timedelta(hours=1)
        token = jwt.encode({"sub": account["id"], "sid": sid, "exp": expires}, ctx.settings.jwt_secret, algorithm="HS256")
        tx.put("sessions", sid, {"user_id": account["id"], "expires": expires.isoformat()})
        Outbox.enqueue(tx, EventEnvelope.create("account.login.succeeded", user_id=account["id"], state="online"))
        return {"id": sid, "access_token": token, "token_type": "Bearer", "expires_in": 3600}
