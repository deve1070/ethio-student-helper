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


def upd(text="", uid=7, chat_type="private"):
    msg = Msg(text)
    return types.SimpleNamespace(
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
check("logged out: only login, help, language",
      labels(menu.keyboard_for(9, False, False)) == [["🔐 Login"], ["🆘 Help", "🌐 Language"]])
student = labels(menu.keyboard_for(8, True, False))
check("student: no admin row", ["🛠 Admin"] not in student and ["📝 Practice", "🎓 ESSLCE past papers"] in student)
check("admin: the student rows plus admin", labels(menu.keyboard_for(7, True, True)) == student + [["🛠 Admin"]])
check("Amharic labels map to the same actions", menu.LABEL_ACTIONS["📝 ልምምድ"] == "practice" and menu.LABEL_ACTIONS["🛠 አስተዳዳሪ"] == "admin")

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

# ---- the keyboard is sent once to someone who has none yet
u, c = upd("hello", uid=8), ctx()
run(menu.first_message_keyboard(u, c))
run(menu.first_message_keyboard(upd("again", uid=8), c))
check("first message gets the keyboard once", len(u.message.sent) == 1 and c.user_data[menu.KEYBOARD_SENT_KEY])

print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)
