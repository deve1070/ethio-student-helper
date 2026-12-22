import re

import httpx

from telegram_bot import store as _store
from telegram_bot.config import BACKEND_BASE_URL, BOT_INTERNAL_TOKEN

# Login tokens are kept by telegram_bot/store.py (a file), so a bot restart does not log students out.
# A token that the backend rejects (401) is forgotten at once, so the next command asks for /login.
# Run ONE bot process: the file is not safe to share between several.


class BackendError(Exception):
    def __init__(self, status_code: int, detail):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"{status_code}: {detail}")


def _headers(telegram_user_id: int) -> dict:
    token = _store.get_store().get_token(telegram_user_id)
    if not token:
        raise BackendError(401, "Not logged in")
    return {"Authorization": f"Bearer {token}"}


# backend/auth/dependencies.py's 401 detail when the token is valid but its account no longer exists
ACCOUNT_DELETED_DETAIL = "User not found"


def _detail(response: httpx.Response):
    try:
        return response.json().get("detail")
    except Exception:
        return response.text


_ESCAPED_CHAR = re.compile(r"\\([_%&#])")


def _body(response: httpx.Response):
    """The reply with escaped characters shown plainly: question text carries LaTeX's "\\_\\_\\_" for a printed
    blank, and Telegram messages, polls and buttons have no LaTeX to remove the backslashes. Formulas reach the bot
    as images."""

    def clean(value):
        if isinstance(value, str):
            return _ESCAPED_CHAR.sub(r"\1", value)
        if isinstance(value, list):
            return [clean(v) for v in value]
        return {k: clean(v) for k, v in value.items()} if isinstance(value, dict) else value

    return clean(response.json())


def _raise_for_status(
    response: httpx.Response, telegram_user_id: int | None = None
) -> None:
    if response.status_code == 401 and telegram_user_id is not None:
        if _detail(response) == ACCOUNT_DELETED_DETAIL:
            _store.get_store().forget_user(telegram_user_id)  # the account is gone, not just the login
        else:
            _store.get_store().drop_token(telegram_user_id)
    if response.status_code >= 400:
        raise BackendError(response.status_code, _detail(response))


def is_logged_in(telegram_user_id: int) -> bool:
    return _store.get_store().get_token(telegram_user_id) is not None


def logout(telegram_user_id: int) -> None:
    _store.get_store().drop_token(telegram_user_id)


def link_account(telegram_user_id: int, identifier: str, password: str) -> dict:
    """Links this Telegram account and saves the login. The reply's trial_ends_at is set when this
    first link started the free trial."""
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/auth/telegram-link",
        json={
            "telegram_user_id": telegram_user_id,
            "identifier": identifier,
            "password": password,
        },
        timeout=15,
    )
    _raise_for_status(response)
    body = _body(response)
    _store.get_store().set_token(telegram_user_id, body["access_token"])
    return body


def link_account_by_code(telegram_user_id: int, code: str) -> dict:
    """The one-tap link from the app's Connect Telegram button (/start link_<code>); saves the login like link_account."""
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/auth/telegram-link-by-code",
        json={"telegram_user_id": telegram_user_id, "code": code},
        headers=_bot_headers(),
        timeout=15,
    )
    _raise_for_status(response)
    body = _body(response)
    _store.get_store().set_token(telegram_user_id, body["access_token"])
    return body


def explain(telegram_user_id: int, grade: int, subject: str, question: str) -> dict:
    # 180s, not 60s - same reasoning as esslce_elaborate below: llm/retry.py can legitimately
    # retry a rate-limit/connection error for ~2 minutes before this even succeeds.
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/explain",
        json={"grade": grade, "subject": subject, "question": question},
        headers=_headers(telegram_user_id),
        timeout=180,
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


def exam_solve(
    telegram_user_id: int,
    grade: int,
    subject: str,
    question_text: str | None = None,
    image_base64: str | None = None,
    exam_year: int | None = None,
) -> dict:
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/exam/solve",
        json={
            "grade": grade,
            "subject": subject,
            "exam_year": exam_year,
            "question_text": question_text,
            "image_base64": image_base64,
        },
        headers=_headers(telegram_user_id),
        timeout=180,  # OCR + a possible LLM call can be slow - same rate-limit-retry margin as
        # esslce_elaborate above
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


def account_exists(telegram_user_id: int) -> bool:
    """False only when the backend says this login's account was deleted (any other failure, such as
    the backend being briefly down, counts as existing, so a reminder is never cancelled by mistake)."""
    try:
        response = httpx.get(f"{BACKEND_BASE_URL}/v1/auth/me", headers=_headers(telegram_user_id), timeout=15)
    except (httpx.HTTPError, BackendError):
        return True
    if response.status_code == 401 and _detail(response) == ACCOUNT_DELETED_DETAIL:
        _store.get_store().forget_user(telegram_user_id)
        return False
    return True


def public_config() -> dict:
    """Price, payment accounts and public links; no login needed."""
    try:
        response = httpx.get(f"{BACKEND_BASE_URL}/v1/auth/public-config", timeout=15)
    except httpx.HTTPError as e:
        raise BackendError(503, str(e))
    _raise_for_status(response)
    return _body(response)


def get_entitlement(telegram_user_id: int) -> dict:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/me/entitlement",
        headers=_headers(telegram_user_id),
        timeout=15,
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


def submit_receipt(telegram_user_id: int, transaction_id: str, photo_bytes: bytes) -> dict:
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/payments/submit-receipt",
        data={"plan": "yearly", "transaction_id": transaction_id},
        files={"receipt": ("receipt.jpg", photo_bytes, "image/jpeg")},
        headers=_headers(telegram_user_id),
        timeout=30,  # the backend runs a vision call before replying
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


def list_pending_payments(telegram_user_id: int) -> list:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/payments/pending",
        headers=_headers(telegram_user_id),
        timeout=15,
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


def approve_payment(telegram_user_id: int, payment_id: str) -> dict:
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/payments/{payment_id}/approve",
        headers=_headers(telegram_user_id),
        timeout=15,
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


def reject_payment(telegram_user_id: int, payment_id: str) -> dict:
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/payments/{payment_id}/reject",
        headers=_headers(telegram_user_id),
        timeout=15,
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


def grant_subscription(telegram_user_id: int, identifier: str, days: int) -> dict:
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/payments/grant",
        json={"identifier": identifier, "days": days},
        headers=_headers(telegram_user_id),
        timeout=15,
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


def list_pending_payouts(telegram_user_id: int) -> list:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/referrals/payouts/pending",
        headers=_headers(telegram_user_id),
        timeout=15,
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


def review_payout(telegram_user_id: int, payout_id: str, action: str) -> dict:
    """action: 'paid' or 'reject'."""
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/referrals/payouts/{payout_id}/{action}",
        headers=_headers(telegram_user_id),
        timeout=15,
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


# ---- practice mode (questions served from the approved question bank; no AI call, no credits) ----------------
def _get(telegram_user_id: int, path: str, params: dict, timeout: int = 20) -> dict:
    response = httpx.get(
        f"{BACKEND_BASE_URL}{path}",
        params=params,
        headers=_headers(telegram_user_id),
        timeout=timeout,
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


def _post(telegram_user_id: int, path: str, body: dict, timeout: int = 20) -> dict:
    response = httpx.post(
        f"{BACKEND_BASE_URL}{path}",
        json=body,
        headers=_headers(telegram_user_id),
        timeout=timeout,
    )
    _raise_for_status(response, telegram_user_id)
    return _body(response)


def practice_subjects(telegram_user_id: int, grade: int) -> dict:
    return _get(telegram_user_id, "/v1/practice/subjects", {"grade": grade})


def practice_units(telegram_user_id: int, grade: int, subject: str) -> dict:
    return _get(
        telegram_user_id, "/v1/practice/units", {"grade": grade, "subject": subject}
    )


def practice_next(
    telegram_user_id: int,
    grade: int,
    subject: str,
    units: list[str] | None = None,
    count: int = 5,
) -> dict:
    body = {"grade": grade, "subject": subject, "count": count}
    if units:
        body["units"] = units
    return _post(telegram_user_id, "/v1/practice/next", body)


def practice_answer(telegram_user_id: int, question_id: str, chosen_index: int) -> dict:
    return _post(
        telegram_user_id,
        "/v1/practice/answer",
        {"question_id": question_id, "chosen_index": chosen_index},
    )


def practice_why_wrong(telegram_user_id: int, question_id: str, chosen_index: int) -> dict:
    # a first request for a question is one LLM call; the backend gives up after a short retry budget
    return _post(
        telegram_user_id,
        "/v1/practice/why-wrong",
        {"question_id": question_id, "chosen_index": chosen_index},
        timeout=90,
    )


def practice_progress(telegram_user_id: int, grade: int, subject: str) -> dict:
    return _get(
        telegram_user_id, "/v1/practice/progress", {"grade": grade, "subject": subject}
    )


def practice_report(
    telegram_user_id: int, question_id: str, reason: str | None = None
) -> dict:
    return _post(
        telegram_user_id,
        "/v1/practice/report",
        {"question_id": question_id, "reason": reason},
    )


# ---- Grade-12 exam bank: ESSLCE (national), model and pilot exams -------------------------------------------
# Every read names its section, kind = "national" | "model" | "pilot", so the three are never mixed.
def esslce_subjects(telegram_user_id: int, kind: str) -> dict:
    return _get(telegram_user_id, "/v1/esslce/subjects", {"kind": kind})


def esslce_papers(telegram_user_id: int, kind: str, subject: str) -> dict:
    return _get(telegram_user_id, "/v1/esslce/papers", {"kind": kind, "subject": subject})


def esslce_units(telegram_user_id: int, kind: str, subject: str) -> dict:
    return _get(telegram_user_id, "/v1/esslce/units", {"kind": kind, "subject": subject})


def esslce_skills(telegram_user_id: int, kind: str, subject: str) -> dict:
    return _get(telegram_user_id, "/v1/esslce/skills", {"kind": kind, "subject": subject})


def esslce_progress(telegram_user_id: int, kind: str, subject: str) -> dict:
    return _get(telegram_user_id, "/v1/esslce/progress", {"kind": kind, "subject": subject})


def esslce_diagnostic(telegram_user_id: int, kind: str, subject: str, count: int = 15) -> dict:
    return _post(
        telegram_user_id, "/v1/esslce/diagnostic", {"kind": kind, "subject": subject, "count": count}
    )


def esslce_next(
    telegram_user_id: int,
    kind: str,
    subject: str,
    paper_id: int | None = None,
    unit: str | None = None,
    grade: int | None = None,
    skill: str | None = None,
    incorrect_only: bool = False,
    review_due: bool = False,
    count: int = 5,
) -> dict:
    body = {"kind": kind, "subject": subject, "count": count}
    if paper_id is not None:
        body["paper_id"] = paper_id
    if unit is not None:
        body["unit"] = unit
        body["grade"] = grade
    if skill is not None:
        body["skill"] = skill
    if incorrect_only:
        body["incorrect_only"] = True
    if review_due:
        body["review_due"] = True
    return _post(telegram_user_id, "/v1/esslce/next", body)


def esslce_answer(
    telegram_user_id: int, question_id: int, chosen_index: int, mode: str = "practice"
) -> dict:
    return _post(
        telegram_user_id,
        "/v1/esslce/answer",
        {"question_id": question_id, "chosen_index": chosen_index, "mode": mode},
    )


def esslce_why_wrong(telegram_user_id: int, question_id: int, chosen_index: int) -> dict:
    return _post(
        telegram_user_id,
        "/v1/esslce/why-wrong",
        {"question_id": question_id, "chosen_index": chosen_index},
        timeout=90,
    )


def esslce_exam_summary(telegram_user_id: int, paper_id: int) -> dict:
    return _post(telegram_user_id, "/v1/esslce/exam-summary", {"paper_id": paper_id})


def esslce_elaborate(telegram_user_id: int, question_id: int) -> dict:
    # a cache miss means a live LLM call (grounding retrieval, or a generated+verified example) -
    # llm/retry.py retries a rate-limit/connection error up to 5 times with backoff capped at 30s
    # per attempt, so ONE call can legitimately take ~2 minutes under real provider rate-limiting
    # before it even succeeds (confirmed directly: a connection-error retry was observed live in
    # this same session). 60s was too tight - it made the bot's own request time out well before
    # the backend gave up, silently stranding "Working it out..." on screen (see
    # handlers/esslce_handler.py's UNEXPECTED_ERROR, the backstop for whenever this still isn't
    # enough).
    return _post(
        telegram_user_id, "/v1/esslce/elaborate", {"question_id": question_id}, timeout=180
    )


def esslce_ask(telegram_user_id: int, question_id: int, message: str, history: list) -> dict:
    # NEVER cached server-side (unlike elaborate) - every call is a fresh LLM call, and the backend
    # route makes TWO of them (the same elaboration grounding call above, then the ask itself) - a
    # wider margin than esslce_elaborate's for the same rate-limit-retry reason.
    return _post(
        telegram_user_id,
        "/v1/esslce/ask",
        {"question_id": question_id, "message": message, "history": history},
        timeout=240,
    )


# ---- mass-practice event (daily subscriber-only group challenge) ---------------------------------------------
def _bot_headers() -> dict:
    return {"Authorization": f"Bearer {BOT_INTERNAL_TOKEN}"}


def channel_question_of_the_day() -> dict:
    """A past-exam question that fits a Telegram quiz poll; the backend marks it posted."""
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/channel/question-of-the-day", headers=_bot_headers(), timeout=30
    )
    _raise_for_status(response)
    return _body(response)


def profile(telegram_user_id: int) -> dict:
    return _get(telegram_user_id, "/v1/auth/me", {})


# ---- growth: nudges, share cards, inline questions, schools (backend api/routes_growth.py,
# routes_channel.py, routes_schools.py) ---------------------------------------------------------------------
def due_nudges() -> list:
    response = httpx.post(f"{BACKEND_BASE_URL}/v1/growth/nudges", headers=_bot_headers(), timeout=120)
    _raise_for_status(response)
    return _body(response)["nudges"]


def set_nudges_off(telegram_user_id: int, off: bool) -> dict:
    return _post(telegram_user_id, "/v1/growth/nudges-setting", {"off": off})


def share_card(telegram_user_id: int, kind: str, challenge_id: int | None = None) -> dict:
    params = {"kind": kind, **({"challenge_id": challenge_id} if challenge_id else {})}
    return _get(telegram_user_id, "/v1/growth/share", params)


def inline_questions(text: str) -> list:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/channel/inline-questions", params={"q": text}, headers=_bot_headers(), timeout=8
    )
    _raise_for_status(response)
    return _body(response)


def answer_key(question_id: int) -> dict:
    response = httpx.get(f"{BACKEND_BASE_URL}/v1/channel/answer-key/{question_id}", headers=_bot_headers(), timeout=10)
    _raise_for_status(response)
    return _body(response)


def school_ranking() -> list:
    response = httpx.get(f"{BACKEND_BASE_URL}/v1/schools/weekly-ranking", headers=_bot_headers(), timeout=30)
    _raise_for_status(response)
    return _body(response)["schools"]


def add_school(telegram_user_id: int, name: str) -> dict:
    return _post(telegram_user_id, "/v1/schools", {"name": name})


def make_ambassador(telegram_user_id: int, identifier: str, school: str) -> dict:
    return _post(telegram_user_id, "/v1/schools/ambassador", {"identifier": identifier, "school": school})


def schools_overview(telegram_user_id: int) -> dict:
    return _get(telegram_user_id, "/v1/schools/overview", {})


def find_account(telegram_user_id: int, email: str) -> dict:
    """Admin only: who an email belongs to, or a BackendError saying why that account can't be deleted."""
    return _get(telegram_user_id, "/v1/auth/admin/account", {"identifier": email})


def delete_account(telegram_user_id: int, email: str, user_id: str) -> dict:
    """Admin only: deletes the account find_account returned."""
    return _post(telegram_user_id, "/v1/auth/admin/delete-account", {"identifier": email, "user_id": user_id}, timeout=60)


def signup_sources(telegram_user_id: int, days: int = 30) -> dict:
    """Admin only: signups by where they came from (403 for anyone else)."""
    return _get(telegram_user_id, "/v1/auth/signup-sources", {"days": days})


def mass_challenge_today() -> dict:
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/mass-challenge/today", headers=_bot_headers(), timeout=20
    )
    _raise_for_status(response)
    return _body(response)


def mass_challenge_today_state() -> dict:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/mass-challenge/today-state", headers=_bot_headers(), timeout=20
    )
    _raise_for_status(response)
    return _body(response)


def mass_challenge_question_content(question_id: int) -> dict:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/mass-challenge/question/{question_id}",
        headers=_bot_headers(),
        timeout=15,
    )
    _raise_for_status(response)
    return _body(response)


def mass_challenge_record_poll(challenge_id: int, question_id: int, telegram_poll_id: str) -> None:
    response = httpx.post(
        f"{BACKEND_BASE_URL}/v1/mass-challenge/{challenge_id}/poll",
        json={"question_id": question_id, "telegram_poll_id": telegram_poll_id},
        headers=_bot_headers(),
        timeout=15,
    )
    _raise_for_status(response)


def mass_challenge_lookup_poll(telegram_poll_id: str) -> dict:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/mass-challenge/poll/{telegram_poll_id}",
        headers=_bot_headers(),
        timeout=15,
    )
    _raise_for_status(response)
    return _body(response)


def mass_challenge_answer(telegram_user_id: int, challenge_id: int, question_id: int, chosen_index: int) -> dict:
    return _post(
        telegram_user_id,
        "/v1/mass-challenge/answer",
        {"challenge_id": challenge_id, "question_id": question_id, "chosen_index": chosen_index},
    )


def mass_challenge_remaining(telegram_user_id: int, challenge_id: int) -> dict:
    return _get(telegram_user_id, f"/v1/mass-challenge/{challenge_id}/remaining", {})


def mass_challenge_at_risk() -> list[dict]:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/mass-challenge/at-risk", headers=_bot_headers(), timeout=20
    )
    _raise_for_status(response)
    return _body(response)["students"]


def mass_challenge_leaderboard(challenge_id: int) -> dict:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/mass-challenge/{challenge_id}/leaderboard",
        headers=_bot_headers(),
        timeout=15,
    )
    _raise_for_status(response)
    return _body(response)


def mass_challenge_group_eligibility(telegram_user_id: int) -> bool:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/mass-challenge/group-eligibility/{telegram_user_id}",
        headers=_bot_headers(),
        timeout=15,
    )
    _raise_for_status(response)
    return _body(response)["eligible"]


def mass_challenge_lapsed_memberships() -> list[int]:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/mass-challenge/lapsed-memberships", headers=_bot_headers(), timeout=15
    )
    _raise_for_status(response)
    return [row["telegram_user_id"] for row in _body(response)["lapsed"]]


def weekly_reports() -> list[dict]:
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/progress/weekly-reports", headers=_bot_headers(), timeout=120
    )
    _raise_for_status(response)
    return _body(response)["reports"]


def unit_insight(subject: str, unit: str, grade: int | None) -> dict:
    # first request for a unit runs one LLM call (cached after), hence the long timeout
    params = {"subject": subject, "unit": unit}
    if grade is not None:
        params["grade"] = grade
    response = httpx.get(
        f"{BACKEND_BASE_URL}/v1/esslce/unit-insight", params=params, headers=_bot_headers(), timeout=180
    )
    _raise_for_status(response)
    return _body(response)
