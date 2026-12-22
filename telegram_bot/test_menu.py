"""Test of telegram_bot/menu.py, the button interface: which keyboard each user gets, that a tapped button runs
its action and cancels any typed input the bot was waiting for, and the guided admin and receipt flows.
Fake Telegram objects and a fake backend; no network.
Run from the repo root:   TELEGRAM_BOT_TOKEN=x python telegram_bot/test_menu.py"""

import asyncio
import os
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "123:abc")

from telegram.ext import ApplicationHandlerStop  # noqa: E402

from telegram_bot import api_client, menu  # noqa: E402
from telegram_bot import store as S  # noqa: E402
from telegram_bot.handlers import payment_handler  # noqa: E402
from telegram_bot.handlers.auth_handler import LOGIN_FLOW_KEY  # noqa: E402

S.set_store(S.Store(Path(tempfile.mkdtemp()) / "state.json"))
failures = 0


def check(name, cond):
    global failures
    if not cond:
        failures += 1
        print("FAIL:", name)


def run(coro):
    try:
        asyncio.run(coro)
        return False
    except ApplicationHandlerStop:
        return True


class Msg:
    def __init__(self, text=""):
        self.text, self.sent, self.markups = text, [], []

    async def reply_text(self, text, reply_markup=None):
        self.sent.append(text)
        self.markups.append(reply_markup)


_update_ids = iter(range(1, 10**6))


def upd(text="", uid=7, chat_type="private"):
    msg = Msg(text)
    return types.SimpleNamespace(
        update_id=next(_update_ids),
        effective_user=types.SimpleNamespace(id=uid),
        effective_chat=types.SimpleNamespace(id=uid, type=chat_type, send_message=msg.reply_text),
        message=msg, effective_message=msg, callback_query=None,
    )


def ctx(**user_data):
    return types.SimpleNamespace(args=None, user_data=dict(user_data), application=None)


def labels(markup):
    return [[b.text for b in row] for row in markup.keyboard]


# ---- fake backend: user 7 is a logged-in admin, 8 a logged-in student, 9 logged out
state = {"granted": [], "schools": [{"id": 3, "name": "Menelik II"}], "ambassador": None}
api_client.is_logged_in = lambda uid: uid in (7, 8)
api_client.profile = lambda uid: {"is_admin": uid == 7}
api_client.schools_overview = lambda uid: {"schools": state["schools"]}


async def fake_grant(update, identifiers, days):
    state["granted"].append((identifiers, days))
menu.grant_access = fake_grant


async def fake_ambassador(update, identifier, school):
    state["ambassador"] = (identifier, school)
menu.make_ambassador = fake_ambassador

calls = []
for action in ("practice", "login", "explain"):
    async def record(update, context, _a=action):
        calls.append((_a, context.args))
    menu.ACTIONS[action] = record

# ---- keyboards
check("logged out: log in, create account and help",
      labels(menu.keyboard_for(False, False)) == [["🔐 Log in", "✨ Create account"], ["🆘 Help"]])
student = labels(menu.keyboard_for(True, False))
check("student: no admin row", ["🛠 Admin"] not in student and ["📝 Practice", "🎓 Grade 12 exams"] in student)
check("student: a Premium button next to Account", ["👤 Account", "⭐ Premium", "🆘 Help"] in student
      and menu.LABEL_ACTIONS["⭐ Premium"] == "subscribe")
check("admin: the student rows plus admin", labels(menu.keyboard_for(True, True)) == student + [["🛠 Admin"]])
check("labels map to their actions", menu.LABEL_ACTIONS["📝 Practice"] == "practice" and menu.LABEL_ACTIONS["🛠 Admin"] == "admin")

u, c = upd(), ctx()
run(menu.send_keyboard(u, c, "hi"))
check("send_keyboard reads the role", c.user_data[menu.ROLE_KEY] is True and labels(u.message.markups[0])[-1] == ["🛠 Admin"])
u = upd(uid=8, chat_type="group")
run(menu.send_keyboard(u, ctx(), "hi"))
check("no keyboard in a group", u.message.markups == [None])

# ---- a tapped button runs its action, cancels pending input, and stops the update
c = ctx(**{LOGIN_FLOW_KEY: {"step": "password"}, menu.AWAIT_KEY: {"kind": "school_name"}})
stopped = run(menu.menu_text_handler(upd("📝 Practice"), c))
check("button runs its action with no arguments", calls[-1] == ("practice", []) and stopped)
check("pending login and guided input cancelled", LOGIN_FLOW_KEY not in c.user_data and menu.AWAIT_KEY not in c.user_data)
c = ctx(**{LOGIN_FLOW_KEY: {"step": "password"}})
stopped = run(menu.menu_text_handler(upd("my secret password"), c))
check("other text passes through untouched", not stopped and LOGIN_FLOW_KEY in c.user_data)
u = upd("🔐 Login", uid=9)
stopped = run(menu.menu_text_handler(u, ctx()))
check("an old label still works and brings the new keyboard",
      stopped and calls[-1] == ("login", []) and labels(u.message.markups[0])[0] == ["🔐 Log in", "✨ Create account"])

# ---- signup, welcome and help: link buttons, never bare links
from telegram_bot import keyboards  # noqa: E402

keyboards._web_app_url[:] = ["https://app.example"]
u = upd(uid=9)
run(menu.signup_command(u, ctx()))
check("create account opens the website's signup page",
      u.message.markups[0].inline_keyboard[0][0].url == "https://app.example/signup?src=telegram_bot")
keyboards.TELEGRAM_CHANNEL_URL = "https://t.me/esh_channel"
u = upd(uid=9)
run(menu.start_command(u, ctx()))
check("welcome tells a visitor how to start, with the channel button",
      "✨ Create account" in u.message.sent[0] and u.message.markups[1].inline_keyboard[0][0].url == "https://t.me/esh_channel")
api_client.profile = lambda uid: {"is_admin": uid == 7, "private_group_url": "https://t.me/+group"}
u = upd(uid=8)
run(menu.help_command(u, ctx()))
urls = [row[0].url for row in u.message.markups[0].inline_keyboard]
check("help explains every button and links channel and group",
      "⭐ Premium" in u.message.sent[0] and "https://" not in u.message.sent[0] and urls == ["https://t.me/esh_channel", "https://t.me/+group"])
api_client.profile = lambda uid: {"is_admin": uid == 7}

# ---- admin menu: refused to a student
u = upd(uid=8)
run(menu.admin_menu(u, ctx()))
check("admin menu refused to a student", u.message.sent == ["This menu is for admins only."])
u = upd(uid=7)
run(menu.admin_menu(u, ctx()))
check("admin menu shown to an admin", u.message.sent == ["Admin tools:"])

# ---- grant flow: ids typed, then days tapped
c = ctx()
run(menu.grant_start(upd(uid=7), c))
u = upd("0911111111, 0922222222\nkid@example.com", uid=7)
run(menu.awaiting_text_handler(u, c))
check("grant: three students, day buttons", c.user_data["grant_ids"] == ["0911111111", "0922222222", "kid@example.com"]
      and "3 student(s)" in u.message.sent[0])


class Query:
    def __init__(self, data):
        self.data, self.edited = data, []

    async def answer(self, *a, **k):
        pass

    async def edit_message_reply_markup(self, reply_markup=None):
        self.edited.append(reply_markup)

    async def edit_message_text(self, text):
        self.edited.append(text)


u = upd(uid=7)
u.callback_query = Query("m|grant_days|180")
run(menu.menu_callback(u, c))
check("grant: tapped days grants them all", state["granted"] == [(["0911111111", "0922222222", "kid@example.com"], 180)])
u.callback_query = Query("m|grant_days|180")
run(menu.menu_callback(u, c))
check("grant: a second tap does nothing", len(state["granted"]) == 1 and "expired" in u.callback_query.edited[0])

# ---- ambassador flow: identifier typed, school tapped
c = ctx()
run(menu.ambassador_start(upd(uid=7), c))
u = upd("0933333333", uid=7)
run(menu.awaiting_text_handler(u, c))
check("ambassador: school buttons", u.message.markups[0].inline_keyboard[0][0].callback_data == "m|ambassador_school|3")
u.callback_query = Query("m|ambassador_school|3")
run(menu.menu_callback(u, c))
check("ambassador: made for the tapped school", state["ambassador"] == ("0933333333", "3"))

# ---- delete account: email typed, the account shown, deleted only on the Delete tap
from telegram_bot.handlers import account_admin_handler as D  # noqa: E402

deleted = []
ACCOUNT = {"user_id": "u-1", "full_name": "Abel", "email": "abel@example.com", "phone_number": None, "grade_level": 12,
           "created_at": "2026-12-01T10:00:00", "has_active_subscription": True}


def fake_find(uid, email):
    if email != "abel@example.com":
        raise api_client.BackendError(404, "No account with that email.")
    return ACCOUNT


api_client.find_account = fake_find
api_client.delete_account = lambda uid, email, user_id: deleted.append((uid, email, user_id))


def tap(c, data):
    u = upd(uid=7)
    u.callback_query = Query(data)
    run(D.delete_account_callback(u, c))
    return u.callback_query.edited[-1]


def typed_email(text):
    c = ctx()
    run(menu.delete_account_start(upd(uid=7), c))
    u = upd(text, uid=7)
    run(menu.awaiting_text_handler(u, c))
    return u, c


u, c = typed_email("nobody@example.com")
check("delete: an unknown email is reported", u.message.sent == ["No account with that email."] and D.DELETE_KEY not in c.user_data)
u, c = typed_email("abel@example.com")
buttons = [b.callback_data for b in u.message.markups[0].inline_keyboard[0]]
check("delete: the account is shown first, nothing deleted yet", "Abel" in u.message.sent[0] and "ACTIVE" in u.message.sent[0] and not deleted and buttons == ["DA|u-1", "DA|cancel"])
check("delete: cancel deletes nothing", "Nothing was deleted" in tap(c, "DA|cancel") and not deleted)
check("delete: a tap after cancelling does nothing", "expired" in tap(c, "DA|u-1") and not deleted)
u, c = typed_email("abel@example.com")
check("delete: another account's old button does nothing", "expired" in tap(c, "DA|u-9") and not deleted)
check("delete: the Delete tap deletes that account once", "Deleted" in tap(c, "DA|u-1") and "expired" in tap(c, "DA|u-1") and deleted == [(7, "abel@example.com", "u-1")])

# ---- /start link_<code> from the app's Connect Telegram button links with no typing
from telegram_bot.handlers import auth_handler  # noqa: E402

linked_codes = []
api_client.link_account_by_code = lambda uid, code: linked_codes.append((uid, code)) or {"access_token": "t"}
welcomed = []
real_welcome_linked = auth_handler.welcome_linked


async def fake_welcome(update, context, linked):
    welcomed.append(linked)
auth_handler.welcome_linked = fake_welcome
c = ctx()
c.args = ["link_abc123"]
run(menu.start_command(upd(uid=9), c))
check("start link_<code> links by code", linked_codes == [(9, "abc123")] and welcomed == [{"access_token": "t"}])


def expired(uid, code):
    raise api_client.BackendError(401, "This link has expired. Tap Connect Telegram in the app again.")
api_client.link_account_by_code = expired
u = upd(uid=9)
c.args = ["link_old"]
run(menu.start_command(u, c))
check("an expired link says so", u.message.sent == ["This link has expired. Tap Connect Telegram in the app again."])

# ---- escaped blanks in question text reach students as plain underscores
import httpx  # noqa: E402

check("escaped blanks are shown plainly", api_client._body(httpx.Response(200, json={"stem": "A \\_\\_\\_ b", "options": ["5\\%"], "n": 1}))
      == {"stem": "A ___ b", "options": ["5%"], "n": 1})

# ---- receipt flow: transaction id typed, then the photo is taken as the receipt
c = ctx()
run(menu.receipt_start(upd(uid=8), c))
u = upd("TX12345", uid=8)
run(menu.awaiting_text_handler(u, c))
check("receipt: waits for the photo", c.user_data[payment_handler.RECEIPT_KEY] == {"transaction_id": "TX12345"})
submitted = []
api_client.submit_receipt = lambda uid, tx, photo: submitted.append((uid, tx, photo)) or {"message": "ok"}


class File:
    async def download_as_bytearray(self):
        return bytearray(b"jpeg")


class Photo:
    async def get_file(self):
        return File()


u = upd(uid=8)
u.message.caption, u.message.photo, u.message.document = None, [Photo()], None
run(payment_handler.receipt_photo_handler(u, c))
check("receipt: photo submitted with the typed id", submitted == [(8, "TX12345", b"jpeg")] and payment_handler.RECEIPT_KEY not in c.user_data)
u = upd(uid=8)
u.message.caption, u.message.photo = None, [Photo()]
run(payment_handler.receipt_photo_handler(u, c))
check("receipt: a later photo is not a receipt", len(submitted) == 1)

check("receipt: the receipt handler marks its photo as used", c.user_data.get("photo_used") is not None)

# ---- a photo nobody asked for: the bot asks what it is and keeps it
from telegram_bot import photos  # noqa: E402

u, c = upd(uid=8), ctx()
u.message.caption, u.message.photo, u.message.document = None, [types.SimpleNamespace(file_id="F1")], None
run(photos.unused_photo_handler(u, c))
choices = [row[0].callback_data for row in u.message.markups[0].inline_keyboard]
check("unused photo: asks what it is", u.message.sent == ["Got your photo. What is it?"] and choices == ["ph|receipt", "ph|exam"])
u2 = upd(uid=8)
u2.message.caption, u2.message.photo, u2.message.document = None, [types.SimpleNamespace(file_id="F2")], None
c2 = ctx(photo_used=u2.update_id)
run(photos.unused_photo_handler(u2, c2))
check("a photo a handler already used is left alone", u2.message.sent == [])


class Bot:
    async def get_file(self, file_id):
        self.file_id = file_id
        return File()


c.bot = Bot()
u = upd(uid=8)
u.callback_query = Query("ph|receipt")
run(photos.photo_choice_callback(u, c))
check("receipt chosen: only the transaction number is asked", "transaction number" in u.message.sent[0])
u = upd("FT999", uid=8)
run(menu.awaiting_text_handler(u, c))
check("the kept photo is submitted with the typed number", submitted[-1] == (8, "FT999", b"jpeg") and c.bot.file_id == "F1")
u = upd(uid=8)
u.callback_query = Query("ph|receipt")
run(photos.photo_choice_callback(u, c))
check("a second tap does not reuse the photo", "no longer waiting" in u.callback_query.edited[0])

# ---- status and subscribe: a Get Premium button for free students, the plan for subscribers
ENT = {"has_active_subscription": False, "free_actions_used": 3, "free_actions_quota": 5, "subscription_expires_at": None}
api_client.get_entitlement = lambda uid: ENT
u = upd(uid=8)
run(payment_handler.status_command(u, ctx()))
check("free status: free uses and a Get Premium button",
      "3 of 5 free uses" in u.message.sent[0] and u.message.markups[0].inline_keyboard[0][0].callback_data == "m|subscribe")
ENT.update(has_active_subscription=True, subscription_expires_at="2027-12-01T00:00:00")
u = upd(uid=8)
run(payment_handler.subscribe_command(u, ctx()))
check("a subscriber who taps Premium sees the plan, not payment steps", u.message.sent == [
    "⭐ You have Premium: unlimited answers and explanations until 2027-12-01."])

# ---- a kept photo chosen as an exam question: the subject list opens, and the photo is solved once it is picked
from telegram_bot.handlers import exam_handler, explain_handler  # noqa: E402

api_client.practice_subjects = lambda uid, grade: {"subjects": [{"subject": "biology"}]}
api_client.profile = lambda uid: {"is_admin": False, "grade_level": 12}
solved = []
api_client.exam_solve = lambda uid, grade, subject, question_text=None, image_base64=None: solved.append(
    (grade, subject, image_base64)) or {"answer": "B", "citations": [], "source": "generated"}
u, c = upd(uid=8), ctx()
u.message.caption, u.message.photo, u.message.document = None, [types.SimpleNamespace(file_id="Q1")], None
run(photos.unused_photo_handler(u, c))
c.bot = Bot()
u = upd(uid=8)
u.callback_query = Query("ph|exam")
run(photos.photo_choice_callback(u, c))
check("exam chosen: the subjects of the account's grade",
      "Grade 12: which subject?" in u.message.sent[0] and c.user_data[exam_handler.FLOW_KEY]["photo_file_id"] == "Q1")
u = upd(uid=8)
u.callback_query = Query("xs|biology")
u.callback_query.from_user = types.SimpleNamespace(id=8)
exam_handler.format_answer = lambda answer, citations: "answer"
run(exam_handler.exam_callback(u, c))
check("the kept photo is solved after the subject tap", solved == [(12, "biology", "anBlZw==")] and c.bot.file_id == "Q1")


# ---- out of free uses: the reply carries a Get Premium button
def no_quota(*a, **k):
    raise api_client.BackendError(402, {"message": "You have used all 5 free uses.", "code": "quota"})
api_client.explain = no_quota
u, c = upd(uid=8), ctx()
c.args = ["12", "biology", "what", "is", "a", "cell"]
run(explain_handler.explain_command(u, c))
check("402 on Ask: plain words and a Get Premium button", "free uses" in u.message.sent[-1]
      and u.message.markups[-1].inline_keyboard[0][0].callback_data == "m|subscribe")

# ---- log in: a wrong password offers a reset link; a good one sends the channel and group buttons
from telegram_bot.handlers import auth_handler as A  # noqa: E402


def wrong_password(uid, identifier, password):
    raise api_client.BackendError(401, "Wrong email or password.")


async def no_delete():
    pass


api_client.link_account = wrong_password
u = upd(uid=9)
u.message.delete = no_delete
run(A._do_login(u, ctx(), 9, "a@b.et", "pw", delete_message=True))
check("wrong password: a Reset password link button", "Wrong email or password" in u.message.sent[0]
      and u.message.markups[0].inline_keyboard[0][0].url == "https://app.example/forgot-password")
A.welcome_linked = real_welcome_linked
api_client.link_account = lambda uid, identifier, password: {"access_token": "t"}
api_client.profile = lambda uid: {"is_admin": False, "private_group_url": "https://t.me/+group"}
u = upd(uid=8)
u.message.delete = no_delete
run(A._do_login(u, ctx(), 8, "a@b.et", "pw", delete_message=True))
urls = [row[0].url for row in u.message.markups[-1].inline_keyboard]
check("login: channel and group buttons after the menu", urls == ["https://t.me/esh_channel", "https://t.me/+group"])

# ---- the keyboard is sent once to someone who has none yet
u, c = upd("hello", uid=8), ctx()
run(menu.first_message_keyboard(u, c))
run(menu.first_message_keyboard(upd("again", uid=8), c))
check("first message gets the keyboard once", len(u.message.sent) == 1 and c.user_data[menu.KEYBOARD_SENT_KEY])

print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)
