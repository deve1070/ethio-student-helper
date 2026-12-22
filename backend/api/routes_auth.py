import re
import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from accounts.deletion import DeletionBlocked, check_can_delete, delete_account, referral_money_waiting
from api.rate_limit import limiter
from auth.dependencies import get_current_user, require_admin, require_bot_internal_token
from auth.identifiers import normalize_email, normalize_identifier
from auth.referral import generate_referral_code
from auth.security import create_access_token, hash_password, verify_password
from auth.email_notify import send_email
from auth.telegram_notify import send_text
from growth.share import signup_link
from auth.telegram_link_code import LINK_CODE_SECONDS, make_link_code, read_link_code
from growth.trial import start_trial_if_eligible
from payments.entitlement import has_active_subscription
from config.constants import (
    COMMON_SUBJECTS,
    NATURAL_ONLY_SUBJECTS,
    PASSWORD_MIN_LENGTH,
    SOCIAL_ONLY_SUBJECTS,
    subject_visible,
)
from config.settings import settings
from db.models import PasswordResetCode, School, TelegramLink, User
from db.session import get_db

router = APIRouter(prefix="/v1/auth", tags=["auth"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: UUID


class SignupRequest(BaseModel):
    # An email is required, because password-reset codes are sent to it. Accounts made earlier with a phone number keep
    # it and still log in with it (_find_user_by_identifier).
    email: EmailStr
    password: str = Field(..., min_length=PASSWORD_MIN_LENGTH)
    full_name: str | None = None
    grade_level: int | None = Field(None, ge=9, le=12)
    referral_code: str | None = Field(None, max_length=16)
    # the ?src= tag of the link the student arrived by; a malformed one is dropped, never an error
    signup_source: str | None = Field(None, max_length=64)


@router.post("/signup", response_model=TokenResponse)
@limiter.limit("5/hour")  # a low ceiling on account creation deters signup/spam abuse
def signup(request: Request, body: SignupRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email = normalize_email(body.email)
    if db.query(User).filter(User.email == email).one_or_none() is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    referred_by_user_id = None
    referrer_school = None
    if body.referral_code:
        referrer = (
            db.query(User)
            .filter(User.referral_code == body.referral_code.strip().upper())
            .one_or_none()
        )
        if referrer is None:
            raise HTTPException(status_code=400, detail="That referral code doesn't exist.")
        referred_by_user_id = referrer.id
        referrer_school = referrer.school_id if referrer.is_ambassador else None

    user = User(
        email=email,
        full_name=body.full_name,
        grade_level=body.grade_level,
        password_hash=hash_password(body.password),
        referral_code=generate_referral_code(db),
        referred_by_user_id=referred_by_user_id,
        signup_source=clean_signup_source(body.signup_source),
        school_id=referrer_school,  # an ambassador's code brings the student into their school
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return TokenResponse(access_token=create_access_token(user.id), user_id=user.id)


class LoginRequest(BaseModel):
    identifier: str
    password: str


def _find_user_by_identifier(db: Session, identifier: str) -> User | None:
    identifier = normalize_identifier(identifier)
    return (
        db.query(User)
        .filter((User.email == identifier) | (User.phone_number == identifier))
        .one_or_none()
    )


# Shown as-is by the web app, the Android app and the bot, so it says plainly what is wrong and what to do.
WRONG_LOGIN = "Wrong email or password. Check them and try again, or tap Forgot password."


@router.post("/login", response_model=TokenResponse)
@limiter.limit("5/minute")  # throttles password-guessing; a real user mistyping a few times is unaffected
def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = _find_user_by_identifier(db, body.identifier)
    if (
        user is None
        or user.password_hash is None
        or not verify_password(body.password, user.password_hash)
    ):
        raise HTTPException(status_code=401, detail=WRONG_LOGIN)

    return TokenResponse(access_token=create_access_token(user.id), user_id=user.id)


class TelegramLinkRequest(BaseModel):
    telegram_user_id: int

    identifier: str
    password: str


class TelegramLinkResponse(TokenResponse):
    trial_ends_at: datetime | None = None  # set only when this link started the free trial
    private_group_url: str | None = None  # with a new trial: the evening practice group to join


@router.post("/telegram-link", response_model=TelegramLinkResponse)
@limiter.limit("5/minute")  # same credential check as /login, same brute-force exposure
def telegram_link(
    request: Request, body: TelegramLinkRequest, db: Session = Depends(get_db)
) -> TelegramLinkResponse:
    user = _find_user_by_identifier(db, body.identifier)
    if (
        user is None
        or user.password_hash is None
        or not verify_password(body.password, user.password_hash)
    ):
        raise HTTPException(status_code=401, detail=WRONG_LOGIN)
    return _link_telegram(db, user, body.telegram_user_id)


def _link_telegram(db: Session, user: User, telegram_user_id: int) -> TelegramLinkResponse:
    link = db.get(TelegramLink, telegram_user_id)
    if link is None:
        db.add(TelegramLink(telegram_user_id=telegram_user_id, user_id=user.id))
    else:
        link.user_id = user.id  # re-linking to a different account overwrites, doesn't duplicate
    trial_ends = start_trial_if_eligible(db, user, telegram_user_id)
    db.commit()

    return TelegramLinkResponse(
        access_token=create_access_token(user.id),
        user_id=user.id,
        trial_ends_at=trial_ends,
        private_group_url=(settings.TELEGRAM_PRIVATE_GROUP_URL or None) if trial_ends else None,
    )


class TelegramLinkCodeResponse(BaseModel):
    url: str  # opens the bot, which links this account with no typing
    expires_in_seconds: int


@router.post("/telegram-link-code", response_model=TelegramLinkCodeResponse)
def telegram_link_code(user: User = Depends(get_current_user)) -> TelegramLinkCodeResponse:
    """The "Connect Telegram" button: a link to the bot that logs this account in there (auth/telegram_link_code.py)."""
    if not settings.TELEGRAM_BOT_URL:
        raise HTTPException(status_code=503, detail="The Telegram bot is not set up.")
    return TelegramLinkCodeResponse(
        url=f"{settings.TELEGRAM_BOT_URL}?start=link_{make_link_code(user.id)}",
        expires_in_seconds=LINK_CODE_SECONDS,
    )


class TelegramLinkByCodeRequest(BaseModel):
    telegram_user_id: int
    code: str = Field(..., max_length=64)


@router.post("/telegram-link-by-code", response_model=TelegramLinkResponse)
def telegram_link_by_code(
    body: TelegramLinkByCodeRequest, db: Session = Depends(get_db), _bot: None = Depends(require_bot_internal_token)
) -> TelegramLinkResponse:
    """Bot only: the Telegram account the bot saw tap the link is the one linked, so it can't be named by anyone else."""
    user_id = read_link_code(body.code)
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(status_code=401, detail="This link has expired. Tap Connect Telegram in the app again.")
    return _link_telegram(db, user, body.telegram_user_id)


class PasswordResetRequestBody(BaseModel):
    identifier: str


class PasswordResetRequestResponse(BaseModel):
    # code_sent: a code reached the channels listed. no_channel: nothing could be sent - no such account, or an
    # account with no email and no linked Telegram (the same answer for both, so this does not confirm that an
    # account exists). email_busy: email is the only channel and the provider's sending limit is reached.
    # too_many: this account already received PASSWORD_RESET_MAX_PER_HOUR codes in the last hour.
    status: Literal["code_sent", "no_channel", "email_busy", "too_many"]
    channels: list[Literal["email", "telegram"]] = []


def _utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


@router.post("/password-reset/request", response_model=PasswordResetRequestResponse)
@limiter.limit("5/minute")  # same brute-force exposure class as /login
def request_password_reset(
    request: Request, body: PasswordResetRequestBody, db: Session = Depends(get_db)
) -> PasswordResetRequestResponse:
    """Send a 6-digit reset code to the account's email (auth/email_notify.py) and to its linked Telegram
    chat (auth/telegram_notify.py), whichever it has; the response names the channels the code reached, and
    a channel that failed is never claimed. A second request within PASSWORD_RESET_RESEND_SECONDS of a code
    that is still valid sends nothing new and points to the same channels, so repeated taps do not use up
    the email provider's daily limit; a new code invalidates the previous one."""
    user = _find_user_by_identifier(db, body.identifier)
    if user is None:
        return PasswordResetRequestResponse(status="no_channel")

    now = datetime.now(timezone.utc)
    recent = [
        r
        for r in db.query(PasswordResetCode)
        .filter(PasswordResetCode.user_id == user.id)
        .order_by(PasswordResetCode.created_at.desc())
        .limit(settings.PASSWORD_RESET_MAX_PER_HOUR + 1)
        if _utc(r.created_at) > now - timedelta(hours=1)
    ]
    latest = recent[0] if recent else None
    if (
        latest is not None
        and latest.used_at is None
        and _utc(latest.expires_at) > now
        and _utc(latest.created_at) > now - timedelta(seconds=settings.PASSWORD_RESET_RESEND_SECONDS)
    ):
        return PasswordResetRequestResponse(status="code_sent", channels=latest.sent_via or [])
    if len(recent) >= settings.PASSWORD_RESET_MAX_PER_HOUR:
        return PasswordResetRequestResponse(status="too_many")

    code = f"{secrets.randbelow(1_000_000):06d}"
    text = (
        f"Your Ethiopian Student Helper password reset code is {code}. It expires in "
        f"{settings.PASSWORD_RESET_CODE_EXPIRE_MINUTES} minutes. If you didn't request this, ignore it."
    )
    sent_via: list[str] = []
    email_result = None
    if user.email:
        email_result = send_email(user.email, "Your password reset code", text)
        if email_result == "sent":
            sent_via.append("email")
    if send_text(db, user, text):
        sent_via.append("telegram")
    if not sent_via:
        return PasswordResetRequestResponse(status="email_busy" if email_result == "busy" else "no_channel")

    # Only one active code at a time - a fresh request invalidates whatever was outstanding, so an
    # old, still-unexpired code can't be used after the student asked for a new one.
    db.query(PasswordResetCode).filter(
        PasswordResetCode.user_id == user.id, PasswordResetCode.used_at.is_(None)
    ).update({"used_at": now})
    db.add(
        PasswordResetCode(
            user_id=user.id,
            code_hash=hash_password(code),
            expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_CODE_EXPIRE_MINUTES),
            sent_via=sent_via,
            created_at=now,
        )
    )
    db.commit()
    return PasswordResetRequestResponse(status="code_sent", channels=sent_via)


class PasswordResetConfirmBody(BaseModel):
    identifier: str
    code: str
    new_password: str = Field(..., min_length=PASSWORD_MIN_LENGTH)


@router.post("/password-reset/confirm", response_model=TokenResponse)
@limiter.limit("5/minute")
def confirm_password_reset(
    request: Request, body: PasswordResetConfirmBody, db: Session = Depends(get_db)
) -> TokenResponse:
    """A wrong code counts against the active code; after PASSWORD_RESET_MAX_ATTEMPTS wrong guesses the code
    is spent and the student asks for a new one, so a 6-digit code cannot be guessed within its lifetime."""
    invalid = HTTPException(status_code=401, detail="Invalid or expired code.")
    user = _find_user_by_identifier(db, body.identifier)
    if user is None:
        raise invalid

    now = datetime.now(timezone.utc)
    reset = (
        db.query(PasswordResetCode)
        .filter(
            PasswordResetCode.user_id == user.id,
            PasswordResetCode.used_at.is_(None),
            PasswordResetCode.expires_at > now,
        )
        .order_by(PasswordResetCode.created_at.desc())
        .first()
    )
    if reset is None:
        raise invalid
    if not verify_password(body.code.strip(), reset.code_hash):
        reset.attempts = (reset.attempts or 0) + 1
        if reset.attempts >= settings.PASSWORD_RESET_MAX_ATTEMPTS:
            reset.used_at = now
        db.commit()
        raise invalid

    reset.used_at = now
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return TokenResponse(access_token=create_access_token(user.id), user_id=user.id)


_SOURCE = re.compile(r"^[a-z0-9_-]{1,32}$")


def clean_signup_source(raw: str | None) -> str | None:
    value = (raw or "").strip().lower()
    return value if _SOURCE.match(value) else None


class SourceCount(BaseModel):
    source: str  # "(none)" for students who arrived without a ?src= tag
    signups: int
    subscribed: int  # of those, how many have an active subscription now


class SignupSourcesResponse(BaseModel):
    days: int
    sources: list[SourceCount]


@router.get("/signup-sources", response_model=SignupSourcesResponse)
def signup_sources(
    days: int = 30, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> SignupSourcesResponse:
    """Admin: signups in the last `days` days by where they came from, and how many now subscribe -
    how the bot's /channel_stats tells whether the channel posts bring students in."""
    days = max(1, min(days, 365))
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.query(User.id, User.signup_source).filter(User.created_at >= since).all()
    counts: dict[str, list[int]] = {}
    for uid, source in rows:
        c = counts.setdefault(source or "(none)", [0, 0])
        c[0] += 1
        c[1] += has_active_subscription(db, uid)
    return SignupSourcesResponse(
        days=days,
        sources=[
            SourceCount(source=s, signups=n, subscribed=paid)
            for s, (n, paid) in sorted(counts.items(), key=lambda kv: -kv[1][0])
        ],
    )


class PublicConfigResponse(BaseModel):
    telegram_channel_url: str | None
    telegram_bot_url: str | None
    web_app_url: str
    subscription_price_etb: float
    referral_reward_etb: float
    payment_telebirr_number: str
    payment_cbe_account: str
    payment_account_name: str
    group_price_etb: float
    group_min_students: int


@router.get("/public-config", response_model=PublicConfigResponse)
def public_config() -> PublicConfigResponse:
    """Unauthenticated: the forgot-password page needs the links before a student has a session, and
    the bot reads the price and payment accounts here so they are set in one place (config/settings.py)."""
    return PublicConfigResponse(
        telegram_channel_url=settings.TELEGRAM_CHANNEL_URL or None,
        telegram_bot_url=settings.TELEGRAM_BOT_URL or None,
        web_app_url=settings.WEB_APP_URL,
        subscription_price_etb=settings.SUBSCRIPTION_PRICE_ETB,
        referral_reward_etb=settings.REFERRAL_REWARD_ETB,
        payment_telebirr_number=settings.PAYMENT_TELEBIRR_NUMBER,
        payment_cbe_account=settings.PAYMENT_CBE_ACCOUNT,
        payment_account_name=settings.PAYMENT_ACCOUNT_NAME,
        group_price_etb=settings.GROUP_PRICE_ETB,
        group_min_students=settings.GROUP_MIN_STUDENTS,
    )


@router.get("/streams")
def streams() -> dict:
    """The static natural/social/common subject partition (config.constants, confirmed directly by the
    user - see memory esh_stream_subject_mapping), so the onboarding wizard's subject picker never needs
    its own hardcoded copy that could drift from this one."""
    return {
        "natural_only": sorted(NATURAL_ONLY_SUBJECTS),
        "social_only": sorted(SOCIAL_ONLY_SUBJECTS),
        "common": sorted(COMMON_SUBJECTS),
    }


class ProfileResponse(BaseModel):
    user_id: UUID
    full_name: str | None
    email: str | None
    phone_number: str | None
    grade_level: int | None
    stream: str | None
    subjects_selected: list[str] | None
    exam_date: date | None
    daily_goal_minutes: int | None
    onboarding_completed: bool
    referral_code: str
    invite_link: str  # the signup page with referral_code filled in (growth/share.py signup_link)
    telegram_channel_url: str | None
    telegram_bot_url: str | None
    private_group_url: str | None  # the subscriber-only practice group; None unless subscribed
    telegram_linked: bool
    school_id: int | None = None
    school_name: str | None = None
    is_ambassador: bool = False
    nudges_off: bool = False
    # The Telegram bot shows admins an extra Admin menu. Showing it changes nothing about access: every
    # admin route still checks the flag itself (auth/dependencies.py).
    is_admin: bool = False


def _profile_response(db: Session, user: User) -> ProfileResponse:
    return ProfileResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone_number=user.phone_number,
        grade_level=user.grade_level,
        stream=user.stream,
        subjects_selected=user.subjects_selected,
        exam_date=user.exam_date,
        daily_goal_minutes=user.daily_goal_minutes,
        onboarding_completed=user.onboarding_completed_at is not None,
        referral_code=user.referral_code,
        invite_link=signup_link(user, "invite"),
        telegram_channel_url=settings.TELEGRAM_CHANNEL_URL or None,
        telegram_bot_url=settings.TELEGRAM_BOT_URL or None,
        private_group_url=(
            settings.TELEGRAM_PRIVATE_GROUP_URL or None if has_active_subscription(db, user.id) else None
        ),
        telegram_linked=db.query(TelegramLink).filter(TelegramLink.user_id == user.id).first() is not None,
        school_id=user.school_id,
        school_name=db.get(School, user.school_id).name if user.school_id else None,
        is_ambassador=user.is_ambassador,
        nudges_off=user.nudges_off,
        is_admin=user.is_admin,
    )


@router.get("/me", response_model=ProfileResponse)
def me(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ProfileResponse:
    return _profile_response(db, user)


class UpdateProfileRequest(BaseModel):
    grade_level: int | None = Field(None, ge=9, le=12)
    stream: Literal["natural_science", "social_science"] | None = None
    subjects_selected: list[str] | None = Field(None, max_length=12)
    exam_date: date | None = None
    daily_goal_minutes: int | None = Field(None, ge=15, le=480)
    school_id: int | None = None  # sent as null to clear; left out to keep


@router.patch("/me", response_model=ProfileResponse)
def update_me(
    body: UpdateProfileRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ProfileResponse:
    """Called incrementally by the onboarding wizard (one step at a time) and later by Profile settings.
    Any call here - including one that only sets fields already set, or none at all (an explicit "skip
    for now") - marks onboarding as seen, so the app never re-prompts a student who already made a choice,
    even the choice to skip."""
    if body.grade_level is not None:
        user.grade_level = body.grade_level
    if body.stream is not None:
        user.stream = body.stream
        # subjects chosen under the other stream (Biology, for a student who moves to Social Science) go with it
        user.subjects_selected = [s for s in user.subjects_selected or [] if subject_visible(s, user.stream)] or None
    if body.subjects_selected is not None:
        bad = [s for s in body.subjects_selected if not subject_visible(s, user.stream)]
        if bad:
            raise HTTPException(
                status_code=400,
                detail=f"Not valid for stream '{user.stream or 'none'}': {', '.join(bad)}.",
            )
        user.subjects_selected = body.subjects_selected
    if body.exam_date is not None:
        user.exam_date = body.exam_date
    if body.daily_goal_minutes is not None:
        user.daily_goal_minutes = body.daily_goal_minutes
    if "school_id" in body.model_fields_set:
        if body.school_id is not None and db.get(School, body.school_id) is None:
            raise HTTPException(status_code=400, detail="That school is not in the list.")
        user.school_id = body.school_id
    if user.onboarding_completed_at is None:
        user.onboarding_completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    return _profile_response(db, user)


class DeleteAccountRequest(BaseModel):
    password: str


@router.post("/me/delete")
@limiter.limit("5/minute")  # it checks a password, so the same guessing limit as /login
def delete_me(
    request: Request,
    body: DeleteAccountRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Permanently deletes the logged-in student's account (accounts/deletion.py says what is kept).
    The password is asked again so a phone left unlocked can't be used to delete someone's account."""
    if user.password_hash is None or not verify_password(body.password, user.password_hash):
        # 403, not 401: the web app treats 401 as an expired login and logs the student out
        raise HTTPException(status_code=403, detail="That password is not correct.")
    try:
        check_can_delete(db, user)
    except DeletionBlocked as e:
        raise HTTPException(status_code=409, detail=str(e))
    delete_account(db, user)
    return {"deleted": True}


class AdminAccountResponse(BaseModel):
    user_id: UUID
    full_name: str | None
    email: str | None
    phone_number: str | None
    grade_level: int | None
    created_at: datetime
    has_active_subscription: bool


def _deletable_student(db: Session, identifier: str) -> User:
    """The student an admin named, or the HTTP error that says why the account can't be deleted."""
    user = _find_user_by_identifier(db, identifier)
    if user is None:
        raise HTTPException(status_code=404, detail="No account with that email.")
    if user.is_admin:
        raise HTTPException(status_code=403, detail="That is an admin account. Admin accounts can't be deleted here.")
    if waiting := referral_money_waiting(db, user):
        raise HTTPException(
            status_code=409,
            detail=f"This student has {waiting:.2f} ETB of referral money that has not been paid out. Pay it out first.",
        )
    return user


@router.get("/admin/account", response_model=AdminAccountResponse)
def admin_find_account(
    identifier: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> AdminAccountResponse:
    """Admin: who an email belongs to, shown for confirmation before the account is deleted."""
    user = _deletable_student(db, identifier)
    return AdminAccountResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone_number=user.phone_number,
        grade_level=user.grade_level,
        created_at=user.created_at,
        has_active_subscription=has_active_subscription(db, user.id),
    )


class AdminDeleteAccountRequest(BaseModel):
    identifier: str
    user_id: UUID  # the account the admin was shown; must still be the one the email belongs to


@router.post("/admin/delete-account")
def admin_delete_account(
    body: AdminDeleteAccountRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    """Admin: permanently deletes a student's account (accounts/deletion.py says what is kept)."""
    user = _deletable_student(db, body.identifier)
    if user.id != body.user_id:
        raise HTTPException(status_code=409, detail="That email now belongs to a different account. Look it up again.")
    delete_account(db, user, requested_by=f"admin {admin.id}")
    return {"deleted": True}
