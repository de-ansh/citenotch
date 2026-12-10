import base64
import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from claimcheck import Corpus
from claimcheck.accounts import Accounts
from claimcheck.audit import AuditLog
from claimcheck.oauth import OAuth, OAuthError, Provider
from claimcheck.web import make_server

from test_web import PASSWORD, Site


class FakeIdP:
    """Discovery and a token endpoint that hands back whatever claims the test sets."""

    def __init__(self):
        self.claims, self.seen = {}, []
        idp = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send(json.dumps({"issuer": idp.url, "authorization_endpoint": idp.url + "/auth", "token_endpoint": idp.url + "/token"}))

            def do_POST(self):
                idp.seen.append(urllib.parse.parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode()))
                body = json.dumps(idp.claims).encode()
                self.send(json.dumps({"id_token": "x." + base64.urlsafe_b64encode(body).decode().rstrip("=") + ".sig"}))

            def send(self, text):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(text.encode())

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"


@pytest.fixture
def idp():
    i = FakeIdP()
    yield i
    i.server.shutdown()


@pytest.fixture
def site(tmp_path, idp):
    s = Site(tmp_path)  # its accounts; its password-only server is replaced
    s.server.shutdown()
    s.server.server_close()

    provider = Provider.discover("google", "client-1", "secret-1", base=idp.url)
    s.oauth = OAuth({"google": provider}, "https://claimcheck.example")
    s.server = make_server(("127.0.0.1", 0), Corpus([]), s.accounts, AuditLog(s.log), oauth=s.oauth)
    threading.Thread(target=s.server.serve_forever, daemon=True).start()
    s.url = f"http://127.0.0.1:{s.server.server_port}"
    yield s
    s.server.shutdown()


def begin(site):
    code, _, headers = site.call("/login/google")
    assert code == 303
    to = urllib.parse.urlsplit(headers["Location"])
    q = dict(urllib.parse.parse_qsl(to.query))
    cookie = headers["Set-Cookie"].split(";")[0]
    assert cookie.startswith("__Host-claimcheck-signin=") and "HttpOnly" in headers["Set-Cookie"]
    assert q["redirect_uri"] == "https://claimcheck.example/oauth/callback" and q["code_challenge_method"] == "S256"
    return q, cookie


def claims(idp, q, **over):
    base = {"iss": idp.url, "aud": "client-1", "sub": "g-123", "email": "boss@firm.in", "email_verified": True,
            "exp": time.time() + 300, "iat": time.time(), "nonce": q["nonce"]}
    idp.claims = {k: v for k, v in {**base, **over}.items() if v is not None}


def back(site, q, cookie, **extra):
    query = urllib.parse.urlencode({"state": q["state"], "code": "the-code", **extra})
    return site.call("/oauth/callback?" + query, cookie=cookie)


def test_login_page_offers_the_provider(site):
    assert 'href="/login/google"' in site.call("/login")[1]


def test_a_known_user_signs_in_and_later_address_changes_do_not_matter(site, idp):
    q, c = begin(site)
    claims(idp, q)
    code, _, headers = back(site, q, c)
    session = headers["Set-Cookie"].split(";")[0]
    assert code == 303 and session.startswith("__Host-claimcheck=") and site.call("/", cookie=session)[0] == 200
    sent = idp.seen[-1]
    assert sent["client_secret"] == ["secret-1"] and sent["code_verifier"][0] and sent["code"] == ["the-code"]
    q, c = begin(site)
    claims(idp, q, email="renamed@gmail.com")  # same Google account, new address: still the same person here
    assert back(site, q, c)[0] == 303
    assert '"method": "google"' in site.log.read_text()


def test_strangers_are_refused_and_invitations_are_accepted(site, idp):
    q, c = begin(site)
    claims(idp, q, sub="g-9", email="stranger@gmail.com")
    code, body, _ = back(site, q, c)
    assert code == 403 and "no CiteNotch account" in body and len(site.accounts.users()) == 2
    site.accounts.make_link("new@firm.in", admin=True)
    q, c = begin(site)
    claims(idp, q, sub="g-10", email="New@Firm.in")
    assert back(site, q, c)[0] == 303
    new = [u for u in site.accounts.users() if u.email == "new@firm.in"][0]
    assert new.admin and site.accounts.pending() == []
    assert site.accounts.sign_in("new@firm.in", "", "1") is None  # has no password


@pytest.mark.parametrize("bad", [
    {"email_verified": None}, {"email_verified": False}, {"email_verified": "true"}, {"iss": "https://evil.example"},
    {"aud": "someone-else"}, {"aud": ["client-1", "x"]}, {"exp": time.time() - 3600}, {"exp": None},
    {"iat": time.time() + 3600}, {"nonce": "replayed"}, {"sub": ""}, {"email": None},
])
def test_bad_tokens_are_refused(site, idp, bad):
    q, c = begin(site)
    claims(idp, q, **bad)
    code, _, headers = back(site, q, c)
    assert code == 400 and "__Host-claimcheck=" not in headers.get("Set-Cookie", "")


def test_state_must_match_this_browser_and_works_once(site, idp):
    q, c = begin(site)
    claims(idp, q)
    assert back(site, q, "__Host-claimcheck-signin=other")[0] == 400  # login CSRF: started in another browser
    q, c = begin(site)
    claims(idp, q)
    assert back(site, q, c)[0] == 303
    assert back(site, q, c)[0] == 400  # replay
    assert site.call("/oauth/callback?code=x", cookie=c)[0] == 400
    q, c = begin(site)
    assert back(site, q, c, error="access_denied")[0] == 400


def test_deactivated_users_cannot_sign_in_with_a_provider(site, idp):
    q, c = begin(site)
    claims(idp, q, sub="g-2", email="junior@firm.in")
    assert back(site, q, c)[0] == 303
    site.accounts.update(2, active=False)
    q, c = begin(site)
    claims(idp, q, sub="g-2", email="junior@firm.in")
    assert back(site, q, c)[0] == 403


def test_microsoft_needs_its_verified_address_claim_and_tenant_issuer():
    p = Provider("microsoft", "Microsoft", "https://login.microsoftonline.com/{tenantid}/v2.0", "c", "s", "a", "t")
    good = {"iss": "https://login.microsoftonline.com/t1/v2.0", "tid": "t1", "aud": "c", "sub": "m", "email": "a@b.in",
            "xms_edov": True, "exp": time.time() + 60, "nonce": "n"}
    assert p.check(good, "n", time.time()) == "a@b.in"
    for bad in ({"xms_edov": None}, {"tid": "t2"}, {"tid": None}):
        with pytest.raises(OAuthError):
            p.check({k: v for k, v in {**good, **bad}.items() if v is not None}, "n", time.time())


def test_settings(monkeypatch):
    assert OAuth.from_env({}) is None
    with pytest.raises(ValueError):
        OAuth.from_env({"CLAIMCHECK_GOOGLE_CLIENT_ID": "x", "CLAIMCHECK_GOOGLE_CLIENT_SECRET": "y", "CLAIMCHECK_PUBLIC_URL": "http://x"})
    monkeypatch.setattr("claimcheck.oauth.Provider.discover", lambda *a: (_ for _ in ()).throw(OAuthError("down")))
    said = []
    assert OAuth.from_env({"CLAIMCHECK_GOOGLE_CLIENT_ID": "x", "CLAIMCHECK_GOOGLE_CLIENT_SECRET": "y",
                           "CLAIMCHECK_PUBLIC_URL": "https://x"}, log=said.append) is None and "off" in said[0]


def test_password_free_user_can_set_a_first_password(tmp_path):
    a = Accounts(tmp_path / "a.db")
    a.make_link("x@firm.in")
    user, _ = a.sign_in_external("iss", "sub", "x@firm.in")
    a.change_password(user, "", PASSWORD, "1")
    assert a.sign_in("x@firm.in", PASSWORD, "1")
    with pytest.raises(Exception):
        a.change_password(user, "", "another good phrase", "1")  # now the old one is needed


class Outbox:
    def __init__(self):
        self.sent = []

    reply_to = ""

    def send(self, to, subject, body):
        self.sent.append((to, body))


def serve(site, **kw):
    site.server.shutdown()
    site.server.server_close()
    site.server = make_server(("127.0.0.1", 0), Corpus([]), site.accounts, AuditLog(site.log), **kw)
    threading.Thread(target=site.server.serve_forever, daemon=True).start()
    site.url = f"http://127.0.0.1:{site.server.server_port}"


@pytest.fixture
def mailsite(tmp_path):
    s = Site(tmp_path)
    s.outbox = Outbox()
    serve(s, mailer=s.outbox, public_url="https://claimcheck.example", open_signup=True)
    yield s
    s.server.shutdown()


def link_in(body):
    assert body.startswith("Open this link") and "https://claimcheck.example/set-password?token=" in body
    return "/set-password?token=" + body.split("token=")[1].split()[0]


def test_anyone_can_sign_up_but_only_from_their_own_inbox(mailsite):
    s = mailsite
    assert "Create an account" in s.call("/login")[1]
    code, body, _ = s.call("/signup", {"email": "New@Gmail.com"}, Host="evil.example")
    assert code == 200 and "Check your email" in body and s.accounts.users()[-1].email != "new@gmail.com"
    to, mail = s.outbox.sent[-1]
    path = link_in(mail)  # the public address, never the Host header
    assert to == "new@gmail.com"
    token = path.split("=")[1]
    assert s.call("/set-password", {"token": token, "password": "my own good phrase", "repeat": "my own good phrase"})[0] == 303
    user = [u for u in s.accounts.users() if u.email == "new@gmail.com"][0]
    assert not user.admin and s.sign_in("new@gmail.com", "my own good phrase")


def test_the_answer_never_reveals_who_has_an_account(mailsite):
    s = mailsite
    s.accounts.update(2, active=False)
    pages = [s.call("/signup", {"email": e})[1] for e in ("boss@firm.in", "nobody@firm.in", "junior@firm.in", "not an address")]
    assert len(set(pages)) == 1
    assert [t for t, _ in s.outbox.sent] == ["boss@firm.in", "nobody@firm.in"]  # a reset, a sign-up; none for the deactivated


def test_email_is_rate_limited(mailsite):
    s = mailsite
    codes = [s.call("/signup", {"email": "boss@firm.in"})[0] for _ in range(3)]
    assert codes == [200, 200, 429] and len(s.outbox.sent) == 2
    codes = [s.call("/signup", {"email": f"u{i}@firm.in"})[0] for i in range(6)]
    assert codes[-1] == 429


def test_invite_only_still_allows_resets(tmp_path):
    s = Site(tmp_path)
    s.outbox = Outbox()
    serve(s, mailer=s.outbox, public_url="https://claimcheck.example")
    body = s.call("/login")[1]
    assert "Forgot your password" in body and "Create an account" not in body
    s.call("/signup", {"email": "stranger@gmail.com"})
    s.call("/signup", {"email": "junior@firm.in"})
    assert [t for t, _ in s.outbox.sent] == ["junior@firm.in"]
    s.server.shutdown()


def test_without_email_there_is_no_public_form(tmp_path):
    s = Site(tmp_path)
    assert s.call("/signup")[0] == 303 and s.call("/signup", {"email": "a@b.in"})[0] == 404
    with pytest.raises(ValueError):
        serve(s, mailer=Outbox(), public_url="http://plain.example")
    s.server.shutdown()


def test_open_signup_with_a_provider(site, idp):
    serve(site, oauth=site.oauth, mailer=Outbox(), public_url="https://claimcheck.example", open_signup=True)
    q, c = begin(site)
    claims(idp, q, sub="g-77", email="walkin@gmail.com")
    assert back(site, q, c)[0] == 303
    assert not [u for u in site.accounts.users() if u.email == "walkin@gmail.com"][0].admin


def test_checks_per_user_are_limited(tmp_path):
    s = Site(tmp_path)
    c = s.sign_in("junior@firm.in")
    codes = [s.call("/check", b"Mamman Khan v. State of Haryana, 2025 INSC 1113.", cookie=c)[0] for _ in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429
    assert s.call("/check", b"Mamman Khan v. State of Haryana, 2025 INSC 1113.", cookie=s.sign_in("boss@firm.in"))[0] == 200
    s.server.shutdown()


def test_mailer_settings():
    from claimcheck.mail import Mailer

    assert Mailer.from_env({}) is None
    with pytest.raises(ValueError):
        Mailer.from_env({"CLAIMCHECK_SMTP_HOST": "smtp.x"})
    m = Mailer.from_env({"CLAIMCHECK_SMTP_HOST": "smtp.x", "CLAIMCHECK_SMTP_USER": "u", "CLAIMCHECK_SMTP_PASSWORD": "p",
                         "CLAIMCHECK_MAIL_FROM": "claimcheck <no-reply@x.in>", "CLAIMCHECK_SMTP_PORT": "465"})
    assert m.port == 465


def test_mail_is_sent_over_tls(monkeypatch):
    from claimcheck import mail

    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout, **kw):
            calls.append(("open", host, port, "context" in kw))

        def starttls(self, context):
            calls.append(("starttls", context.verify_mode == mail.ssl.CERT_REQUIRED))

        def login(self, u, p):
            calls.append(("login", u))

        def send_message(self, msg):
            calls.append(("send", msg["To"], msg["Subject"]))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    monkeypatch.setattr(mail.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", FakeSMTP)
    m = mail.Mailer("smtp.x", 587, "u", "p", "c <n@x.in>")
    m._deliver(__import__("email.message").message.EmailMessage())
    assert calls[:3] == [("open", "smtp.x", 587, False), ("starttls", True), ("login", "u")]
    calls.clear()
    mail.Mailer("smtp.x", 465, "u", "p", "c <n@x.in>")._deliver(__import__("email.message").message.EmailMessage())
    assert calls[0] == ("open", "smtp.x", 465, True)


def test_reply_to_is_set_when_configured(monkeypatch):
    from claimcheck import mail

    env = {"CLAIMCHECK_SMTP_HOST": "h", "CLAIMCHECK_SMTP_USER": "u", "CLAIMCHECK_SMTP_PASSWORD": "p", "CLAIMCHECK_MAIL_FROM": "c <a@x.in>"}
    sent = []
    monkeypatch.setattr(mail.threading, "Thread", lambda target, args, daemon: type("T", (), {"start": lambda self: sent.append(args[0])})())
    mail.Mailer.from_env(env).send("to@x.in", "s", "b")
    mail.Mailer.from_env({**env, "CLAIMCHECK_MAIL_REPLY_TO": "help@x.in"}).send("to@x.in", "s", "b")
    assert sent[0]["Reply-To"] is None and sent[1]["Reply-To"] == "help@x.in"
