import os
import json
import secrets
import hashlib
import base64

from flask import Blueprint, redirect, request
from google_auth_oauthlib.flow import Flow

oauth = Blueprint("oauth", __name__)

CLIENT_FILE = "client_secret.json"
TOKEN_FILE = "config/google_token.json"
STATE_FILE = "config/oauth_state.json"

REDIRECT_URI = "http://localhost:5000/oauth2callback"

SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly"
]

def create_pkce():
    verifier = secrets.token_urlsafe(64)

    digest = hashlib.sha256(
        verifier.encode("ascii")
    ).digest()

    challenge = base64.urlsafe_b64encode(
        digest
    ).decode("ascii").rstrip("=")

    return verifier, challenge


@oauth.route("/connect-google")
def connect_google():
    flow = Flow.from_client_secrets_file(
        CLIENT_FILE,
        scopes=SCOPES
    )

    flow.redirect_uri = REDIRECT_URI

    verifier, challenge = create_pkce()

    authorization_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
        code_challenge=challenge,
        code_challenge_method="S256"
    )

    os.makedirs("config", exist_ok=True)

    with open(STATE_FILE, "w") as f:
        json.dump({
            "state": state,
            "verifier": verifier
        }, f)

    os.chmod(STATE_FILE, 0o600)

    return redirect(authorization_url)


@oauth.route("/oauth2callback")
def oauth_callback():
    if request.args.get("error"):
        return "Google authorization was not completed.", 400

    if not os.path.exists(STATE_FILE):
        return "No pending authorization.", 400

    with open(STATE_FILE) as f:
        saved = json.load(f)

    expected = saved.get("state")
    received = request.args.get("state")
    verifier = saved.get("verifier")

    if not expected or not secrets.compare_digest(
        expected, received or ""
    ):
        return "Invalid OAuth state.", 400

    if not verifier:
        return "Missing PKCE verifier.", 400

    code = request.args.get("code")

    if not code:
        return "Missing authorization code.", 400

    flow = Flow.from_client_secrets_file(
        CLIENT_FILE,
        scopes=SCOPES,
        state=expected
    )

    flow.redirect_uri = REDIRECT_URI

    flow.fetch_token(
        code=code,
        code_verifier=verifier
    )

    with open(TOKEN_FILE, "w") as f:
        f.write(flow.credentials.to_json())

    os.chmod(TOKEN_FILE, 0o600)
    os.remove(STATE_FILE)

    return "Google account connected successfully!"


@oauth.route("/google-status")
def google_status():
    return {
        "connected": os.path.exists(TOKEN_FILE)
    }
