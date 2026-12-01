from fastapi import APIRouter

from libs.messenger_common.models import Account, Profile, Session
from libs.messenger_common.web import ApiError, Ctx, User
from .schemas import Credentials, ProfilePatch, Verification
from .services import ConsoleMail, MemoryMail, login, register, verify

router = APIRouter()
console_mail = ConsoleMail()
memory_mail = MemoryMail()


@router.post("/api/accounts", status_code=201, response_model=Account)
def create(body: Credentials, ctx: Ctx):
    return register(ctx, body, memory_mail if ctx.settings.mail_backend == "memory" else console_mail)


@router.post("/api/accounts:verifyEmail", response_model=Account)
def verify_email(body: Verification, ctx: Ctx):
    return verify(ctx, body)


@router.post("/api/sessions", status_code=201, response_model=Session)
def create_session(body: Credentials, ctx: Ctx):
    return login(ctx, body)


@router.get("/api/profile", response_model=Profile)
def get_profile(ctx: Ctx, user: User):
    with ctx.repo.transaction() as tx:
        profile = tx.get("profiles", user)
        if profile is None:
            raise ApiError(403)
        return profile


@router.patch("/api/profile", response_model=Profile)
def patch_profile(body: ProfilePatch, ctx: Ctx, user: User):
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise ApiError(422)
    with ctx.repo.transaction() as tx:
        profile = tx.get("profiles", user)
        if profile is None:
            raise ApiError(403)
        profile.update(changes)
        tx.put("profiles", user, profile)
        return profile
