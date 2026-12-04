"""Small web page for checking one brief at a time, for invited users. Standard library only; run it behind TLS.

    python -m claimcheck.web --corpus data/insc.db --accounts accounts/accounts.db --audit audit/web.jsonl

Make the first administrator with `python -m claimcheck.accounts`.

Briefs are held in memory for one request and never written to disk.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import os
import sqlite3
import sys
import threading
import zipfile
from html import escape
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

from .mail import Mailer
from .oauth import OAuth, OAuthError
from .accounts import ABSOLUTE, AccountError, Accounts, Busy, Throttled, User
from .audit import AuditLog
from .corpus import Corpus
from .models import Report, Status
from .verify import Verifier

MAX_UPLOAD = 5_000_000
MAX_TEXT = 400_000  # characters, roughly a 130-page brief
MAX_FORM = 10_000
COOKIE = "__Host-claimcheck"
STATE_COOKIE = "__Host-claimcheck-signin"
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

SCRIPT = """
const form = document.getElementById('brief'), out = document.getElementById('out'), button = form.querySelector('button');
form.addEventListener('submit', async e => {
  e.preventDefault();
  const file = form.file.files[0];
  if (file && file.size > 5e6) { out.textContent = 'The file is too large (limit 5 MB).'; return; }
  button.disabled = true; out.textContent = 'Checking\\u2026';
  try {
    const r = await fetch('/check', {method: 'POST', body: file || form.text.value,
      headers: {'Content-Type': 'application/octet-stream'}});
    if (r.status === 401) { location.href = '/login'; return; }
    const body = await r.text();
    if (r.ok) out.innerHTML = body; else out.textContent = body;
  } catch (err) { out.textContent = 'Could not reach the server. Please try again.'; }
  button.disabled = false;
});
"""
STYLE = """
body{font:16px/1.5 system-ui,sans-serif;max-width:52rem;margin:2rem auto;padding:0 1rem;color:#1b1b1b;background:#fff}
nav{display:flex;gap:1rem;flex-wrap:wrap;align-items:center}nav form{margin:0}nav button,td button{margin:0}
input:not([type=file]):not([type=checkbox]){width:100%;max-width:26rem;box-sizing:border-box;padding:.4rem;font:inherit}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.4rem;border-bottom:1px solid #8886}td form{display:inline}
.wide{overflow-x:auto}.link{overflow-wrap:anywhere}[role=alert]{border-left:5px solid #b3261e;padding-left:1rem}
textarea{width:100%;box-sizing:border-box;min-height:12rem;font:inherit}label{display:block;margin:.8rem 0 .2rem;font-weight:600}
a.button{display:inline-block;padding:.5rem 1.2rem;border:1px solid;border-radius:4px;text-decoration:none}
button{margin:1rem 0;padding:.5rem 1.2rem;font:inherit}article{border-left:5px solid;padding:.1rem 1rem;margin:1rem 0}
.ok{border-color:#1a7f37}.review{border-color:#9a6700}.flag{border-color:#b3261e}blockquote{margin:.4rem 0;color:#444}
@media(prefers-color-scheme:dark){body{background:#161616;color:#eee}blockquote{color:#bbb}}
"""
_CSP = "default-src 'none'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; " + "; ".join(
    f"{kind}-src 'sha256-{base64.b64encode(hashlib.sha256(code.encode()).digest()).decode()}'"
    for kind, code in (("script", SCRIPT), ("style", STYLE))
)


def page(title: str, body: str, user: User | None = None, script: bool = False) -> str:
    nav = ""
    if user:
        admin = '<a href="/admin">Users</a>' if user.admin else ""
        nav = (f'<nav><a href="/">Check a brief</a>{admin}<a href="/account">{escape(user.email)}</a>'
               '<form method="post" action="/logout"><button>Sign out</button></form></nav>')
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)} - claimcheck</title><style>{STYLE}</style></head><body>{nav}<h1>{escape(title)}</h1>{body}"
        + (f"<script>{SCRIPT}</script>" if script else "") + "</body></html>"
    )


def _alert(message: str) -> str:
    return f'<p role="alert">{escape(message)}</p>' if message else ""


def _field(label: str, name: str, kind: str = "password", complete: str = "new-password", value: str = "", required: bool = True) -> str:
    return (f'<label for="{name}">{label}</label><input id="{name}" name="{name}" type="{kind}" autocomplete="{complete}" '
            f'value="{escape(value)}"{" required" if required else ""}>')


def home_page(user: User, cases: int) -> str:
    return page("claimcheck", f"""<p>Checks the cases a brief cites against {cases} judgments. It is an aid, not legal advice: read the authority yourself.</p>
<form id="brief"><label for="text">Paste the brief</label><textarea id="text" name="text"></textarea>
<label for="file">or choose a .txt or .docx file</label><input type="file" id="file" name="file" accept=".txt,.docx">
<div><button>Check</button></div></form><main id="out" aria-live="polite"></main>""", user, script=True)


def login_page(error: str = "", email: str = "", note: str = "", providers: tuple[tuple[str, str], ...] = (), mail: str = "") -> str:
    """mail: "" (no email), "reset" (email only resets passwords) or "open" (anyone may also sign up)."""
    buttons = "".join(f'<p><a class="button" href="/login/{name}">Sign in with {escape(label)}</a></p>' for name, label in providers)
    if buttons:
        buttons += "<p>or with a password:</p>"
    return page("Sign in", f"""{_alert(error)}<p role="status">{escape(note)}</p>{buttons}<form method="post" action="/login">
{_field("Email", "email", "email", "username", email)}{_field("Password", "password", complete="current-password")}
<div><button>Sign in</button></div></form>{_LOGIN_FOOT[mail]}""")


_LOGIN_FOOT = {
    "": "<p>Accounts are by invitation. If you forgot your password, ask your administrator for a reset link.</p>",
    "reset": '<p>Accounts are by invitation. <a href="/signup">Forgot your password?</a></p>',
    "open": '<p><a href="/signup">Create an account</a> &middot; <a href="/signup">Forgot your password?</a></p>',
}


def signup_page(error: str = "", sent: bool = False) -> str:
    if sent:
        return page("Check your email", "<p>If that address can use claimcheck, a link is on its way. It works once, for 72 hours, "
                    "and lets you choose your password. Nothing arrived? Check spam, or try again in a few minutes.</p>")
    return page("Choose a password", f"""{_alert(error)}<p>We will email you a link to choose your password.
That proves the address is yours, so nobody can sign up as you.</p><form method="post" action="/signup">{_field("Email", "email", "email", "email")}
<div><button>Email me a link</button></div></form><p><a href="/login">Back to sign in</a></p>""")


def set_password_page(token: str, email: str, error: str = "") -> str:
    return page("Set your password", f"""{_alert(error)}<p>For {escape(email)}. Use at least 12 characters.</p>
<form method="post" action="/set-password"><input type="hidden" name="token" value="{escape(token)}">
{_field("New password", "password")}{_field("Repeat it", "repeat")}<div><button>Save</button></div></form>""")


def account_page(user: User, error: str = "") -> str:
    return page("Your account", f"""{_alert(error)}<p>Signed in as {escape(user.email)}. Changing the password signs you out on every device.</p>
<form method="post" action="/account">{_field("Current password (empty if you sign in with Google or Microsoft and have none)", "old", complete="current-password", required=False)}
{_field("New password", "password")}{_field("Repeat it", "repeat")}<div><button>Change password</button></div></form>""", user)


def admin_page(user: User, accounts: Accounts, error: str = "", link: str = "", link_for: str = "") -> str:
    def act(action: str, label: str, name: str, value: str) -> str:
        return (f'<form method="post" action="/admin"><input type="hidden" name="{name}" value="{escape(value)}">'
                f'<button name="action" value="{action}">{label}</button></form> ')

    rows = ""
    for u in accounts.users():
        i = str(u.id)
        buttons = act("reset", "Reset link", "email", u.email) if u.active else ""
        if u.id != user.id:
            buttons += act("member", "Remove admin", "id", i) if u.admin else act("admin", "Make admin", "id", i)
            buttons += act("deactivate", "Deactivate", "id", i) if u.active else act("activate", "Reactivate", "id", i)
        state = ("admin" if u.admin else "member") + ("" if u.active else ", deactivated")
        rows += f"<tr><td>{i}</td><td>{escape(u.email)}</td><td>{state}</td><td>{buttons}</td></tr>"
    for email in accounts.pending():
        rows += f'<tr><td></td><td>{escape(email)}</td><td>invited</td><td>{act("cancel", "Cancel invitation", "email", email)}</td></tr>'
    shown = ""
    if link:
        shown = (f'<p role="status">Send this link privately to {escape(link_for)}. It works once, for 72 hours, and is not shown again:</p>'
                 f'<p class="link"><code>{escape(link)}</code></p>')
    return page("Users", f"""{_alert(error)}{shown}<div class="wide"><table><thead><tr><th>ID</th><th>Email</th><th>Role</th><th>Actions</th></tr></thead>
<tbody>{rows}</tbody></table></div><h2>Invite someone</h2><form method="post" action="/admin">{_field("Email", "email", "email", "off")}
<label><input type="checkbox" name="make_admin" value="1"> Administrator</label>
<div><button name="action" value="invite">Create invitation link</button></div></form>""", user)


class BadInput(ValueError):
    """A problem with the upload that the user can fix."""


def read_document(data: bytes) -> str:
    if data[:4] == b"PK\x03\x04":
        text = _docx_text(data)
    elif data[:5] == b"%PDF-":
        raise BadInput("PDF is not supported yet. Please save the brief as .docx or .txt.")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise BadInput("This file is not UTF-8 text or .docx.") from None
    if not text.strip():
        raise BadInput("There is no text to check.")
    if len(text) > MAX_TEXT:
        raise BadInput(f"The brief is too long (limit {MAX_TEXT:,} characters).")
    return text


def _docx_text(data: bytes) -> str:
    """Body, then footnotes and endnotes, where briefs often put their citations."""
    out: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = set(z.namelist())
            if "word/document.xml" not in names:
                raise BadInput("This is not a .docx file.")
            for part in ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml"):
                if part not in names:
                    continue
                with z.open(part) as fh:
                    xml = fh.read(20_000_001)  # read, not the declared size: a zip bomb can lie about it
                if len(xml) > 20_000_000 or b"<!DOCTYPE" in xml:
                    raise BadInput("This .docx file cannot be read safely.")
                for p in ElementTree.fromstring(xml).iter(f"{_W}p"):
                    bits = {f"{_W}t": None, f"{_W}tab": " ", f"{_W}br": "\n"}
                    out.append("".join((e.text or "") if bits[e.tag] is None else bits[e.tag] for e in p.iter() if e.tag in bits))
    except (zipfile.BadZipFile, ElementTree.ParseError, RuntimeError, NotImplementedError, EOFError, OSError) as e:
        raise BadInput("This .docx file is damaged or encrypted.") from e
    return "\n\n".join(out)


def render_html(report: Report) -> str:
    css = {Status.VERIFIED: "ok", Status.CITATION_EXISTS: "review", Status.NEEDS_REVIEW: "review"}
    bad = sum(f.status is not Status.VERIFIED for f in report.findings)
    out = [f"<h2>{len(report.findings)} citations checked, {bad} need attention</h2>"]
    for f in report.findings:
        out.append(f'<article class="{css.get(f.status, "flag")}"><h3>{escape(f.status.value.replace("_", " "))}: ')
        out.append(f"{escape(f.claim.citation.raw)}</h3><p>{escape(f.reason)}</p>")
        out += [f"<blockquote>{escape(e)}</blockquote>" for e in f.evidence[:2]]
        out.append("</article>")
    if report.unchecked:
        items = "".join(f"<li>{escape(u)}</li>" for u in report.unchecked)
        out.append(f'<article class="review"><h3>Not checked: read these yourself</h3><ul>{items}</ul></article>')
    out.append(f"<p>{escape(report.corpus_note)}</p>")
    return "".join(out)


def make_server(
    address: tuple[str, int], corpus: Corpus, accounts: Accounts, audit: AuditLog | None = None, behind_proxy: bool = False,
    oauth: OAuth | None = None, mailer: Mailer | None = None, public_url: str = "", open_signup: bool = False,
) -> ThreadingHTTPServer:
    if mailer and not public_url.startswith("https://"):
        raise ValueError("CLAIMCHECK_PUBLIC_URL must be the site's https:// address when email is set")  # emailed links never trust the Host header
    open_signup = open_signup and mailer is not None
    mail_mode = "open" if open_signup else "reset" if mailer else ""
    providers = tuple((p.name, p.label) for p in oauth.providers.values()) if oauth else ()
    busy = threading.Lock()  # one check at a time: bounds memory

    def record(event: str, **data) -> None:
        if audit:
            audit.append(event, data)  # user ids, not addresses: the log cannot be edited later

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version = "claimcheck", ""
        timeout = 30

        # -- plumbing ---------------------------------------------------------------------------
        def reply(self, code: int, body: str, kind: str = "text/plain", **headers: str) -> None:
            raw = body.encode()
            self.send_response(code)
            for k, v in {
                "Content-Type": f"{kind}; charset=utf-8", "Content-Length": str(len(raw)), "Cache-Control": "no-store",
                "Content-Security-Policy": _CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin",
                **{k.replace("_", "-"): v for k, v in headers.items()},
            }.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def html(self, body: str, code: int = 200) -> None:
            self.reply(code, body, "text/html")

        def go(self, to: str, token: str | None = None) -> None:
            """Redirect; a token starts a session and an empty one ends it."""
            extra = {}
            if token is not None:
                life = ABSOLUTE if token else 0
                extra["Set_Cookie"] = f"{COOKIE}={token}; Path=/; Max-Age={life}; Secure; HttpOnly; SameSite=Lax"
            self.reply(303, "", Location=to, **extra)

        def cookie(self, name: str) -> str:
            try:
                morsel = SimpleCookie(self.headers.get("Cookie", "")).get(name)
            except CookieError:
                return ""
            return morsel.value if morsel else ""

        @property
        def token(self) -> str:
            return self.cookie(COOKIE)

        @property
        def ip(self) -> str:
            # The last address is the one our own proxy saw; earlier ones are whatever the client sent.
            forwarded = self.headers.get("X-Forwarded-For", "") if behind_proxy else ""
            return forwarded.split(",")[-1].strip() or self.client_address[0]

        def same_site(self) -> bool:
            site = self.headers.get("Sec-Fetch-Site")
            if site is not None:
                return site == "same-origin"
            origin = self.headers.get("Origin")
            return origin is None or urlsplit(origin).netloc == self.headers.get("Host", "")

        def body(self, limit: int, too_big: str) -> bytes | None:
            length = self.headers.get("Content-Length", "")
            if not (length.isascii() and length.isdigit()):
                self.reply(411, "Length required.")
            elif len(length) > 12 or int(length) > limit:
                self.close_connection = True
                self.reply(413, too_big)
            else:
                return self.rfile.read(int(length))
            return None

        # -- pages ------------------------------------------------------------------------------
        def do_GET(self) -> None:
            url = urlsplit(self.path)
            if url.path == "/health":
                return self.reply(200, "ok")
            if url.path == "/set-password":
                token = parse_qs(url.query).get("token", [""])[0]
                email = accounts.link_email(token)
                if email is None:
                    return self.html(page("Link not valid", "<p>This link has expired or was already used. Ask your administrator for a new one.</p>"), 404)
                return self.html(set_password_page(token, email))
            if oauth and url.path.startswith("/login/") and url.path[7:] in oauth.providers:
                try:
                    state, to = oauth.start(url.path[7:])
                except OAuthError as e:
                    return self.html(login_page(str(e), providers=providers), 503)
                return self.reply(303, "", Location=to, Set_Cookie=f"{STATE_COOKIE}={state}; Path=/; Max-Age=600; Secure; HttpOnly; SameSite=Lax")
            if oauth and url.path == "/oauth/callback":
                return self.callback(parse_qs(url.query))
            if url.path == "/signup" and mailer:
                return self.html(signup_page())
            user = accounts.session_user(self.token)
            if url.path == "/login":
                note = "Password saved. Please sign in." if url.query == "saved" else ""
                return self.go("/") if user else self.html(login_page(note=note, providers=providers, mail=mail_mode))
            if user is None:
                return self.go("/login")
            if url.path == "/":
                return self.html(home_page(user, len(corpus)))
            if url.path == "/account":
                return self.html(account_page(user))
            if url.path == "/admin" and user.admin:
                return self.html(admin_page(user, accounts))
            self.reply(404, "Not found.")

        def do_POST(self) -> None:
            if not self.same_site():
                return self.reply(403, "Cross-site requests are not allowed.")
            path = urlsplit(self.path).path
            user = accounts.session_user(self.token)
            if path not in ("/login", "/set-password", "/signup") and user is None:
                return self.reply(401, "Please sign in again.")
            if path == "/check":
                return self.check(user)
            action = {"/signup": self.signup if mailer else None, "/login": self.login, "/set-password": self.set_password, "/logout": self.logout, "/account": self.account}.get(path)
            if path == "/admin" and user.admin:
                action = self.admin
            if action is None:
                return self.reply(404, "Not found.")
            raw = self.body(MAX_FORM, "The form is too large.")
            if raw is None:
                return
            try:
                form = {k: v[0] for k, v in parse_qs(raw.decode(), keep_blank_values=True, max_num_fields=20).items()}
            except ValueError:
                return self.reply(400, "The form could not be read.")
            action(user, form)

        def signup(self, user: User | None, form: dict) -> None:
            try:
                found = accounts.request_link(form.get("email", ""), self.ip, open_signup)
            except Throttled:
                return self.html(signup_page("Too many requests. Please wait 15 minutes."), 429)
            except AccountError as e:
                return self.html(signup_page(str(e)), 400)
            if found:
                email, token = found
                mailer.send(email, "Your claimcheck link", f"Open this link to choose your claimcheck password:\n\n"
                            f"{public_url.rstrip('/')}/set-password?token={token}\n\nIt works once, for 72 hours. "
                            "If you did not ask for it, ignore this email: nothing changes until the link is used.")
                record("link_emailed", ip=self.ip)
            self.html(signup_page(sent=True))

        def callback(self, query: dict) -> None:
            def refuse(message: str, code: int = 400) -> None:
                self.reply(code, login_page(message, providers=providers), "text/html",
                           Set_Cookie=f"{STATE_COOKIE}=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Lax")

            try:
                provider, subject, email = oauth.finish({k: v[0] for k, v in query.items()}, self.cookie(STATE_COOKIE))
            except OAuthError as e:
                return refuse(str(e))
            done = accounts.sign_in_external(provider.issuer, subject, email, open_signup)
            if done is None:
                record("sign_in_refused", provider=provider.name, ip=self.ip)  # no address: it may be a stranger's
                return refuse(f"There is no claimcheck account for {email}. Ask your administrator for an invitation.", 403)
            if self.token:
                accounts.sign_out(self.token)
            record("signed_in", user=done[0].id, ip=self.ip, method=provider.name)
            self.go("/", done[1])

        def login(self, user: User | None, form: dict) -> None:
            email = form.get("email", "")
            try:
                done = accounts.sign_in(email, form.get("password", ""), self.ip)
            except Throttled as e:
                return self.html(login_page(str(e), email, providers=providers), 429)
            except Busy as e:
                return self.html(login_page(str(e), email, providers=providers), 503)
            if done is None:
                record("sign_in_failed", ip=self.ip)
                return self.html(login_page("The email or password is wrong.", email, providers=providers), 401)
            if self.token:
                accounts.sign_out(self.token)
            record("signed_in", user=done[0].id, ip=self.ip)
            self.go("/", done[1])

        def logout(self, user: User, form: dict) -> None:
            accounts.sign_out(self.token)
            record("signed_out", user=user.id)
            self.go("/login", "")

        def set_password(self, user: User | None, form: dict) -> None:
            token = form.get("token", "")
            try:
                if form.get("password", "") != form.get("repeat", ""):
                    raise AccountError("The two passwords are not the same.")
                saved = accounts.use_link(token, form.get("password", ""))
            except AccountError as e:
                email = accounts.link_email(token)
                body = set_password_page(token, email, str(e)) if email else page("Link not valid", _alert(str(e)))
                return self.html(body, 400)
            record("password_set_by_link", user=saved.id, ip=self.ip)
            self.go("/login?saved", "")

        def account(self, user: User, form: dict) -> None:
            try:
                if form.get("password", "") != form.get("repeat", ""):
                    raise AccountError("The two passwords are not the same.")
                accounts.change_password(user, form.get("old", ""), form.get("password", ""), self.ip)
            except AccountError as e:
                return self.html(account_page(user, str(e)), 400)
            record("password_changed", user=user.id)
            self.go("/login?saved", "")

        def admin(self, user: User, form: dict) -> None:
            what, email, uid = form.get("action", ""), form.get("email", ""), form.get("id", "")
            changes = {"admin": {"admin": True}, "member": {"admin": False}, "activate": {"active": True}, "deactivate": {"active": False}}
            link = ""
            try:
                if what == "invite" and email.strip().lower() in {u.email for u in accounts.users()}:
                    raise AccountError("That person already has an account. Use Reset link instead.")
                if what == "reset" and email not in {u.email for u in accounts.users()}:
                    raise AccountError("No such user.")
                if what in ("invite", "reset"):
                    token = accounts.make_link(email, what == "invite" and form.get("make_admin") == "1")
                    link = f"https://{self.headers.get('Host', '')}/set-password?token={token}"
                    record(f"{what}_link_made", by=user.id, **({"user": next(u.id for u in accounts.users() if u.email == email)} if what == "reset" else {}))
                elif what == "cancel":
                    accounts.cancel_invite(email)
                    record("invitation_cancelled", by=user.id)
                elif what in changes and uid.isascii() and uid.isdigit() and len(uid) < 10:
                    if int(uid) == user.id:
                        raise AccountError("You cannot change your own role or status.")
                    accounts.update(int(uid), **changes[what])
                    record(f"user_{what}", by=user.id, user=int(uid))
                else:
                    raise AccountError("Unknown action.")
            except AccountError as e:
                return self.html(admin_page(user, accounts, str(e)), 400)
            self.html(admin_page(user, accounts, link=link, link_for=email))

        def check(self, user: User) -> None:
            raw = self.body(MAX_UPLOAD, "The file is too large (limit 5 MB).")
            if raw is None:
                return
            try:
                text = read_document(raw)
            except BadInput as e:
                return self.reply(400, str(e))
            try:
                accounts.limit(("checks", user.id))
            except Throttled:
                return self.reply(429, "You have checked many briefs in the last 15 minutes. Please wait a little.")
            if not busy.acquire(timeout=20):
                return self.reply(503, "Another brief is being checked. Please try again shortly.")
            try:
                record("check_requested", user=user.id, doc_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest())
                report = Verifier(corpus, audit=audit).check_text(text)
            except Exception as e:  # say nothing of the brief in logs
                print(f"check failed: {type(e).__name__}", file=sys.stderr)
                return self.reply(500, "The check failed. Nothing was verified.")
            finally:
                for c in corpus.cases:  # caches would otherwise grow until every case is held twice
                    c.clear_caches()
                busy.release()
            self.html(render_html(report))

        def log_message(self, *args) -> None:
            pass

    server = ThreadingHTTPServer(address, Handler)
    server.daemon_threads = True
    return server


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", default="data/insc")
    ap.add_argument("--audit", help="audit log of its own; never share one with the command line tool")
    ap.add_argument("--accounts", default="accounts/accounts.db")
    ap.add_argument("--behind-proxy", action="store_true", help="take the client address from X-Forwarded-For; only when a proxy sets it")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    try:
        corpus = Corpus.open(args.corpus)
        if not len(corpus):
            raise ValueError(f"no cases found in {args.corpus}")
        audit = AuditLog(args.audit) if args.audit else None
        server = make_server((args.host, args.port), corpus, Accounts(args.accounts), audit, args.behind_proxy,
                             OAuth.from_env(dict(os.environ), log=lambda m: print(m, file=sys.stderr)),
                             Mailer.from_env(dict(os.environ)), os.environ.get("CLAIMCHECK_PUBLIC_URL", ""),
                             os.environ.get("CLAIMCHECK_SIGNUP") == "open")
    except (OSError, ValueError, sqlite3.Error) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
