"""auth/email_notify.py: how Resend's answers map to sent / busy / failed / unavailable, with httpx.post replaced
(no network). Run from backend/:   python test/test_email_notify.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx

import auth.email_notify as E
from config.settings import settings

calls = []


def fake_post(status, raise_error=False):
    def post(url, headers, json, timeout):
        calls.append((url, headers, json))
        if raise_error:
            raise httpx.ConnectError("no route")
        return httpx.Response(status, text='{"name":"daily_quota_exceeded"}' if status == 429 else "{}")
    return post


# without a key and a sender nothing is attempted
settings.RESEND_API_KEY, settings.EMAIL_FROM = "", ""
E.httpx.post = fake_post(200)
assert E.send_email("a@example.com", "s", "t") == "unavailable" and calls == []

settings.RESEND_API_KEY, settings.EMAIL_FROM = "re_test", "ESH <no-reply@example.org>"
settings.EMAIL_REPLY_TO = "help@example.org"
assert E.send_email("a@example.com", "Subject", "Body 123456") == "sent"
url, headers, body = calls[-1]
assert url == E.RESEND_URL and headers["Authorization"] == "Bearer re_test"
assert body == {"from": "ESH <no-reply@example.org>", "to": ["a@example.com"], "subject": "Subject", "text": "Body 123456",
                "reply_to": "help@example.org"}

# an empty reply-to sends no header at all
settings.EMAIL_REPLY_TO = ""
assert E.send_email("a@example.com", "Subject", "Body") == "sent" and "reply_to" not in calls[-1][2]

E.httpx.post = fake_post(429)
assert E.send_email("a@example.com", "s", "t") == "busy"
E.httpx.post = fake_post(422)
assert E.send_email("a@example.com", "s", "t") == "failed"
E.httpx.post = fake_post(0, raise_error=True)
assert E.send_email("a@example.com", "s", "t") == "failed"

# the recipient's address never reaches the log
logged = []
E.logger.warning = lambda msg: logged.append(msg)
E.httpx.post = fake_post(500)
E.send_email("private.student@example.com", "s", "t")
assert logged and not any("private.student" in m for m in logged), logged

print("EMAIL NOTIFY TESTS PASSED")
