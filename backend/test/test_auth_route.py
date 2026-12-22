"""Test of the auth endpoints (/v1/auth/*): signup/login/telegram-link, email validation, and the
slowapi rate limit on credential-checking routes. Real (SQLite) database, no stubs needed - nothing in
this path calls an LLM or external service. Run from backend/:   python test/test_auth_route.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db.models as M
from sqlalchemy import ARRAY, JSON, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

for t in M.Base.metadata.tables.values():
    for c in t.columns:
        if isinstance(c.type, (JSONB, ARRAY)):
            c.type = JSON()
engine = create_engine(
    "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
)
M.Base.metadata.create_all(engine)
Session = sessionmaker(bind=engine, autoflush=False)

import api.routes_auth as R
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _db():
    s = Session()
    try:
        yield s
    finally:
        s.close()


app = FastAPI()
app.include_router(R.router)
app.dependency_overrides[R.get_db] = _db
c = TestClient(app)

# ---- 1. signup: happy path, duplicate rejected, bad email rejected, weak password rejected --------------------
r = c.post(
    "/v1/auth/signup",
    json={"email": "alice@example.com", "password": "correcthorsebattery"},
)
assert r.status_code == 200 and r.json()["access_token"], r.text
token = r.json()["access_token"]

r = c.post(
    "/v1/auth/signup",
    json={"email": "alice@example.com", "password": "anotherlongpassword"},
)
assert r.status_code == 409, r.text  # same email twice

r = c.post("/v1/auth/signup", json={"email": "not-an-email", "password": "longenough123"})
assert r.status_code == 422 and "email" in str(r.json()["detail"]), r.text

r = c.post("/v1/auth/signup", json={"email": "bob@example.com", "password": "abc"})
assert r.status_code == 422, r.text  # 3 characters: under PASSWORD_MIN_LENGTH

# an email is required: a phone number alone cannot receive a password-reset code
r = c.post("/v1/auth/signup", json={"phone_number": "0911223344", "password": "longenough123"})
assert r.status_code == 422, r.text

# ---- 2. login: happy path, wrong password rejected -------------------------------------------------------------
r = c.post(
    "/v1/auth/login", json={"identifier": "alice@example.com", "password": "correcthorsebattery"}
)
assert r.status_code == 200 and r.json()["access_token"], r.text

r = c.post("/v1/auth/login", json={"identifier": "alice@example.com", "password": "wrong"})
assert r.status_code == 401 and r.json()["detail"].startswith("Wrong email or password."), r.text

# ---- 3. telegram-link: same credential check, links a telegram_user_id to the account --------------------------
r = c.post(
    "/v1/auth/telegram-link",
    json={"telegram_user_id": 999, "identifier": "alice@example.com", "password": "correcthorsebattery"},
)
assert r.status_code == 200, r.text

# ---- 3b. /streams: the static natural/social/common partition ---------------------------------------------------
r = c.get("/v1/auth/streams")
b = r.json()
assert set(b["natural_only"]) == {"biology", "chemistry", "physics"}
assert set(b["social_only"]) == {"economics", "geography", "history"}
assert set(b["common"]) == {"english", "scholastic_aptitude_test", "mathematics"}

# ---- 3b2. subject_visible: the shared stream-filtering rule ESSLCE/Practice/Notes/Progress all read ------------
from config.constants import subject_visible

assert subject_visible("biology", "natural_science") is True
assert subject_visible("history", "natural_science") is False  # social-only, hidden from a natural student
assert subject_visible("history", "social_science") is True
assert subject_visible("biology", "social_science") is False  # natural-only, hidden from a social student
assert subject_visible("mathematics", "natural_science") is True  # common to both streams
assert subject_visible("mathematics", "social_science") is True
assert subject_visible("biology", None) is True  # no stream yet (grade 9-10): nothing is filtered
assert subject_visible("history", None) is True
# a subject outside the ESSLCE stream partition entirely (grade 9-10 Practice-only subjects) is never
# hidden, regardless of stream - stream filtering has no opinion about it
assert subject_visible("information_technology", "natural_science") is True
assert subject_visible("information_technology", "social_science") is True

# ---- 3c. /me (GET/PATCH): real bearer-token auth, no stub - onboarding profile fields ------------------------------
auth_headers = {"Authorization": f"Bearer {token}"}
r = c.get("/v1/auth/me", headers=auth_headers)
assert r.status_code == 200 and r.json()["onboarding_completed"] is False, r.text
assert r.json()["is_admin"] is False, r.text  # the bot shows its Admin menu only when this is true

r = c.get("/v1/auth/me")  # no header at all
assert r.status_code in (401, 403), r.text  # HTTPBearer itself rejects a missing credential

r = c.patch("/v1/auth/me", json={"grade_level": 12, "stream": "natural_science"}, headers=auth_headers)
b = r.json()
assert r.status_code == 200 and b["grade_level"] == 12 and b["stream"] == "natural_science"
assert b["onboarding_completed"] is True  # any call here marks it seen

# a social-only subject is rejected once a natural_science stream is set
r = c.patch("/v1/auth/me", json={"subjects_selected": ["physics", "history"]}, headers=auth_headers)
assert r.status_code == 400 and "history" in r.json()["detail"], r.text

r = c.patch("/v1/auth/me", json={"subjects_selected": ["physics", "mathematics"]}, headers=auth_headers)
b = r.json()
assert r.status_code == 200 and set(b["subjects_selected"]) == {"physics", "mathematics"}

# moving to the other stream drops the subjects only the old one has, and what is left can be saved again
r = c.patch("/v1/auth/me", json={"stream": "social_science"}, headers=auth_headers)
assert r.status_code == 200 and r.json()["subjects_selected"] == ["mathematics"], r.text
r = c.patch("/v1/auth/me", json={"subjects_selected": ["mathematics", "history"]}, headers=auth_headers)
assert r.status_code == 200, r.text
r = c.patch("/v1/auth/me", json={"stream": "natural_science", "subjects_selected": ["physics", "mathematics"]}, headers=auth_headers)
assert r.status_code == 200 and set(r.json()["subjects_selected"]) == {"physics", "mathematics"}, r.text

r = c.patch("/v1/auth/me", json={"exam_date": "2026-11-30", "daily_goal_minutes": 60}, headers=auth_headers)
b = r.json()
assert r.status_code == 200 and b["exam_date"] == "2026-11-30" and b["daily_goal_minutes"] == 60

# ---- 3d. referral codes: every signup gets one; an optional code at signup links the two accounts ----
assert len(b["referral_code"]) == 8 and b["referral_code"].isupper()

r = c.post("/v1/auth/signup", json={"email": "carol@example.com", "password": "abcd"})
assert r.status_code == 200, r.text  # 4 characters are enough
carol_token, carol_id = r.json()["access_token"], r.json()["user_id"]
carol_me = c.get("/v1/auth/me", headers={"Authorization": f"Bearer {carol_token}"}).json()
carol_code = carol_me["referral_code"]

# carol's invite link is the signup page carrying her code; dave signs up from it (the web page sends the
# ref and src query values as referral_code and signup_source)
from urllib.parse import parse_qs, urlparse

invite = urlparse(carol_me["invite_link"])
assert invite.path == "/signup", carol_me["invite_link"]
query = {k: v[0] for k, v in parse_qs(invite.query).items()}
assert query == {"ref": carol_code, "src": "invite"}, query
r = c.post(
    "/v1/auth/signup",
    json={"email": "dave@example.com", "password": "longenough123", "referral_code": query["ref"],
          "signup_source": query["src"]},
)
assert r.status_code == 200, r.text

# an unknown code blocks signup outright - no account is created
r = c.post(
    "/v1/auth/signup",
    json={"email": "erin@example.com", "password": "longenough123", "referral_code": "NOTREAL1"},
)
assert r.status_code == 400 and "referral code" in r.json()["detail"].lower(), r.text

db2 = Session()
assert db2.query(M.User).filter(M.User.email == "erin@example.com").one_or_none() is None
dave = db2.query(M.User).filter(M.User.email == "dave@example.com").one()
assert str(dave.referred_by_user_id) == carol_id, (dave.referred_by_user_id, carol_id)
assert dave.signup_source == "invite"

# ---- 3e. password reset: the code goes to the account's email and its linked Telegram chat. Both pushes are
# stubbed (no network), capturing the real 6-digit code the endpoint generated. This section makes more requests
# than the 5/minute IP limit allows, so the limiter is paused here and switched back on for section 4 ----------
import re as _re

from config.settings import settings as _settings

R.limiter.enabled = False
sent_codes: dict[str, str] = {}  # Telegram, by user id
emailed: dict[str, list[str]] = {}  # email, by address
email_mode = {"result": "sent"}


def _code_in(text):
    m = _re.search(r"\b(\d{6})\b", text)
    return m.group(1) if m else None


def _fake_send_text(db, user, text):
    # Mirrors auth/telegram_notify.py's own "no linked chat -> nothing sent" check (the real reason
    # to stub is only to avoid a live network call to Telegram, not to skip that check).
    if db.query(M.TelegramLink).filter(M.TelegramLink.user_id == user.id).first() is None:
        return False
    sent_codes[str(user.id)] = _code_in(text)
    return True


def _fake_send_email(to, subject, text):
    if email_mode["result"] == "sent":
        emailed.setdefault(to, []).append(_code_in(text))
    return email_mode["result"]


R.send_text = _fake_send_text
R.send_email = _fake_send_email


def _request(identifier):
    r = c.post("/v1/auth/password-reset/request", json={"identifier": identifier})
    assert r.status_code == 200, r.text
    return r.json()


def _confirm(identifier, code, new_password="newlongpassword1"):
    return c.post("/v1/auth/password-reset/confirm",
                  json={"identifier": identifier, "code": code, "new_password": new_password})


# alice has an email and a linked Telegram chat: the same code reaches both
assert _request("alice@example.com") == {"status": "code_sent", "channels": ["email", "telegram"]}
alice = db2.query(M.User).filter(M.User.email == "alice@example.com").one()
code = sent_codes[str(alice.id)]
assert code and len(code) == 6 and emailed["alice@example.com"] == [code], (sent_codes, emailed)

# asking again straight away sends nothing new and points to where the code already went
assert _request("alice@example.com") == {"status": "code_sent", "channels": ["email", "telegram"]}
assert emailed["alice@example.com"] == [code], "a repeat tap must not send another email"

assert _confirm("alice@example.com", "000000").status_code == 401  # wrong code
r = _confirm("alice@example.com", code)
assert r.status_code == 200 and r.json()["access_token"], r.text  # right code logs the student in

# confirm the password actually changed - checked directly (not via /login, which has its own
# separately-tracked rate limit the next section's exact counting depends on)
from auth.security import verify_password

db2.expire_all()
alice = db2.query(M.User).filter(M.User.email == "alice@example.com").one()
assert not verify_password("correcthorsebattery", alice.password_hash)  # old password no longer works
assert verify_password("newlongpassword1", alice.password_hash)  # new password does
assert _confirm("alice@example.com", code, "yetanotherpw2").status_code == 401  # single-use: no replay

# carol never linked Telegram: email alone is enough now
assert _request("carol@example.com") == {"status": "code_sent", "channels": ["email"]}
assert carol_id not in sent_codes and len(emailed["carol@example.com"]) == 1

# a code is spent after PASSWORD_RESET_MAX_ATTEMPTS wrong guesses, even if the right code comes next
carol_code = emailed["carol@example.com"][0]
for _ in range(_settings.PASSWORD_RESET_MAX_ATTEMPTS):
    assert _confirm("carol@example.com", "999999" if carol_code != "999999" else "111111").status_code == 401
assert _confirm("carol@example.com", carol_code).status_code == 401, "a guessed-out code must stay spent"

# at most PASSWORD_RESET_MAX_PER_HOUR codes per account per hour (the repeat window is shortened to 0 here)
_settings.PASSWORD_RESET_RESEND_SECONDS = 0
for _ in range(_settings.PASSWORD_RESET_MAX_PER_HOUR - 1):
    assert _request("carol@example.com")["status"] == "code_sent"
assert _request("carol@example.com") == {"status": "too_many", "channels": []}
_settings.PASSWORD_RESET_RESEND_SECONDS = 120

# when the email provider's limit is reached and there is no Telegram, the student is told email is busy
email_mode["result"] = "busy"
assert _request("dave@example.com") == {"status": "email_busy", "channels": []}
# ... but a linked Telegram still delivers the code
assert _request("alice@example.com") == {"status": "code_sent", "channels": ["telegram"]}
email_mode["result"] = "sent"

# no account, or an account with no email and no Telegram: the same answer, so existence is not confirmed
db2.add(M.User(phone_number="+251911000999", password_hash="x"))
db2.commit()
assert _request("+251911000999") == {"status": "no_channel", "channels": []}
assert _request("nosuchuser@example.com") == {"status": "no_channel", "channels": []}
R.limiter.enabled = True

# ---- 3f. one-tap Telegram link: the app gets a bot link, the bot (and only the bot) exchanges its code ----------
from auth.telegram_link_code import LINK_CODE_SECONDS, make_link_code, read_link_code

r = c.post("/v1/auth/telegram-link-code", headers=auth_headers)
url = r.json()["url"]
code = url.split("?start=link_")[1]
assert r.status_code == 200 and url.startswith(_settings.TELEGRAM_BOT_URL) and len("link_" + code) <= 64, r.text
bot = {"Authorization": f"Bearer {_settings.BOT_INTERNAL_TOKEN}"}
assert c.post("/v1/auth/telegram-link-by-code", json={"telegram_user_id": 4242, "code": code}, headers=auth_headers).status_code == 401
r = c.post("/v1/auth/telegram-link-by-code", json={"telegram_user_id": 4242, "code": code}, headers=bot)
assert r.status_code == 200 and r.json()["access_token"], r.text
db2.expire_all()
me_id = c.get("/v1/auth/me", headers=auth_headers).json()["user_id"]
assert str(db2.get(M.TelegramLink, 4242).user_id) == me_id
tampered = code[:-2] + ("AA" if code[-2:] != "AA" else "BB")
assert c.post("/v1/auth/telegram-link-by-code", json={"telegram_user_id": 4243, "code": tampered}, headers=bot).status_code == 401
import time as _time
import uuid as _uuid

uid = _uuid.uuid4()
assert read_link_code(make_link_code(uid)) == uid
assert read_link_code(make_link_code(uid, now=_time.time() - LINK_CODE_SECONDS - 1)) is None  # expired
assert read_link_code("not a code") is None

# ---- 4. rate limiting: /login allows 5 attempts per minute per IP, then 429 (burns remaining capacity, do last) -
# section 2 already spent 2 of the 5 (one success, one failure) - 3 more get through before 429 kicks in
codes = []
for _ in range(7):
    r = c.post("/v1/auth/login", json={"identifier": "alice@example.com", "password": "wrong"})
    codes.append(r.status_code)
assert codes == [401, 401, 401, 429, 429, 429, 429], codes

print("AUTH ROUTE TESTS PASSED")
