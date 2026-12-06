import os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

TOKEN_FILE = "config/google_token.json"

def get_youtube_client():
    if not os.path.exists(TOKEN_FILE):
        raise Exception("Google account is not connected.")

    credentials = Credentials.from_authorized_user_file(
        TOKEN_FILE,
        scopes=["https://www.googleapis.com/auth/youtube.readonly"]
    )

    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())

        with open(TOKEN_FILE, "w") as f:
            f.write(credentials.to_json())

        os.chmod(TOKEN_FILE, 0o600)

    if not credentials.valid:
        raise Exception("Google credentials are invalid. Reconnect Google.")

    return build("youtube", "v3", credentials=credentials)

def get_my_channel():
    youtube = get_youtube_client()

    response = youtube.channels().list(
        part="snippet,statistics",
        mine=True
    ).execute()

    return response
