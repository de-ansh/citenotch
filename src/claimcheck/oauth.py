"""Sign in with Google or Microsoft (OpenID Connect, authorization code flow with PKCE).

The ID token comes straight from the provider's token endpoint over TLS, so its signature is not checked
(OpenID Connect Core 3.1.3.7); its issuer, audience, expiry and nonce are. Only a verified email address is
trusted, and only to find an account or invitation that already exists: signing in never creates access.

Configure with environment variables, for each provider wanted:
    CLAIMCHECK_PUBLIC_URL=https://claimcheck.example
    CLAIMCHECK_GOOGLE_CLIENT_ID=...       CLAIMCHECK_GOOGLE_CLIENT_SECRET=...
    CLAIMCHECK_MICROSOFT_CLIENT_ID=...    CLAIMCHECK_MICROSOFT_CLIENT_SECRET=...
The redirect URI to register with each provider is <public URL>/oauth/callback.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass

STATE_LIFE = 600
SKEW = 120  # seconds of clock difference allowed
KNOWN = {
    "google": ("Google", "https://accounts.google.com"),
    # Work and school accounts of any organisation; the issuer names the tenant.
    "microsoft": ("Microsoft", "https://login.microsoftonline.com/organizations/v2.0"),
}


class OAuthError(ValueError):
    """Sign-in did not succeed; the message can be shown."""


def _get_json(url: str, data: dict | None = None) -> dict:
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read(1_000_000))
    except (OSError, ValueError) as e:
        raise OAuthError("The sign-in service could not be reached. Please try again.") from e


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def claims_of(id_token: str) -> dict:
    try:
        payload = id_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError) as e:
        raise OAuthError("The sign-in service sent an unreadable answer.") from e


@dataclass
class Provider:
    name: str
    label: str
    issuer: str  # may contain {tenantid}
    client_id: str
    client_secret: str
    authorize_url: str
    token_url: str

    @classmethod
    def discover(cls, name: str, client_id: str, client_secret: str, base: str | None = None) -> "Provider":
        label, default = KNOWN[name]
        doc = _get_json((base or default).rstrip("/") + "/.well-known/openid-configuration")
        try:
            return cls(name, label, doc["issuer"], client_id, client_secret, doc["authorization_endpoint"], doc["token_endpoint"])
        except KeyError as e:
            raise OAuthError(f"{label}'s configuration lacks {e}") from e

    def check(self, claims: dict, nonce: str, now: float) -> str:
        """The verified email address in these claims."""
        issuer = self.issuer.replace("{tenantid}", str(claims.get("tid", "")))
        aud = claims.get("aud")
        if claims.get("iss") != issuer or "{tenantid}" in issuer and not claims.get("tid"):
            raise OAuthError("The sign-in answer came from the wrong issuer.")
        if aud != self.client_id and not (isinstance(aud, list) and self.client_id in aud and claims.get("azp") == self.client_id):
            raise OAuthError("The sign-in answer was meant for another application.")
        if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] < now - SKEW or claims.get("iat", 0) > now + SKEW:
            raise OAuthError("The sign-in answer has expired. Please try again.")
        if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
            raise OAuthError("The sign-in answer does not belong to this attempt. Please try again.")
        # Microsoft says an address is verified with xms_edov, an optional claim the app registration must request.
        if not isinstance(claims.get("email"), str) or not (claims.get("email_verified") is True or claims.get("xms_edov") in (True, "1", 1)):
            raise OAuthError(f"{self.label} did not confirm an email address for this account.")
        if not isinstance(claims.get("sub"), str) or not claims["sub"]:
            raise OAuthError("The sign-in answer has no account id.")
        return claims["email"]


@dataclass
class Attempt:
    provider: str
    nonce: str
    verifier: str
    expires: float


class OAuth:
    def __init__(self, providers: dict[str, Provider], public_url: str):
        self.providers, self.redirect_uri = providers, public_url.rstrip("/") + "/oauth/callback"
        # shortcut: attempts live in memory, so a restart cancels sign-ins in progress; fine for one process
        self._attempts: dict[str, Attempt] = {}
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls, env: dict, log=print) -> "OAuth | None":
        public, found = env.get("CLAIMCHECK_PUBLIC_URL", ""), {}
        for name in KNOWN:
            cid, secret = env.get(f"CLAIMCHECK_{name.upper()}_CLIENT_ID"), env.get(f"CLAIMCHECK_{name.upper()}_CLIENT_SECRET")
            if not (cid and secret):
                continue
            if not public.startswith("https://"):
                raise ValueError("CLAIMCHECK_PUBLIC_URL must be the site's https:// address when sign-in providers are set")
            try:
                found[name] = Provider.discover(name, cid, secret)
            except OAuthError as e:  # the site still works with passwords
                log(f"warning: {KNOWN[name][0]} sign-in is off: {e}")
        return cls(found, public) if found else None

    def start(self, name: str) -> tuple[str, str]:
        """(state, URL to send the browser to). The state also goes in a cookie, so a callback only completes in the browser that started it."""
        p = self.providers[name]
        state, nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        now = time.time()
        with self._lock:
            self._attempts = {k: a for k, a in self._attempts.items() if a.expires > now}
            if len(self._attempts) > 10_000:
                raise OAuthError("Too many sign-ins in progress. Please try again shortly.")
            self._attempts[state] = Attempt(name, nonce, verifier, now + STATE_LIFE)
        query = {
            "client_id": p.client_id, "response_type": "code", "scope": "openid email profile", "redirect_uri": self.redirect_uri,
            "state": state, "nonce": nonce, "prompt": "select_account",
            "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest()), "code_challenge_method": "S256",
        }
        return state, f"{p.authorize_url}?{urllib.parse.urlencode(query)}"

    def finish(self, query: dict, cookie_state: str) -> tuple[Provider, str, str]:
        """The provider, the account's id there, and its verified email address."""
        state = query.get("state", "")
        with self._lock:
            attempt = self._attempts.pop(state, None) if state else None
        if attempt is None or attempt.expires < time.time() or not secrets.compare_digest(state, cookie_state):
            raise OAuthError("This sign-in attempt expired or was started elsewhere. Please try again.")
        p = self.providers[attempt.provider]
        if "error" in query or not query.get("code"):
            raise OAuthError(f"{p.label} sign-in was cancelled or refused.")
        tokens = _get_json(p.token_url, {
            "grant_type": "authorization_code", "code": query["code"], "redirect_uri": self.redirect_uri,
            "client_id": p.client_id, "client_secret": p.client_secret, "code_verifier": attempt.verifier,
        })
        if not isinstance(tokens.get("id_token"), str):
            raise OAuthError(f"{p.label} did not complete the sign-in.")
        claims = claims_of(tokens["id_token"])
        email = p.check(claims, attempt.nonce, time.time())
        return p, claims["sub"], email
