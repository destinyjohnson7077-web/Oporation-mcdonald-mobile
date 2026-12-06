# Operation McDonald Mobile

A Flask-based Android/Termux dashboard for managing authorized YouTube research and video clipping.

## Current starter features
- Mobile-friendly dashboard
- YouTube Data API v3 public video search
- Google OAuth connection flow for the account's YouTube channel
- Local upload of videos you own or are explicitly authorized to edit
- FFmpeg-based vertical clip creation
- Background job status and clip listing

## Important boundaries
- YouTube Data API does not provide a video-download endpoint. Search results are metadata, not downloadable media.
- Only upload or process video files you own or have permission to edit. Do not use this app to bypass platform restrictions or download videos without authorization.
- OAuth credentials, API keys, tokens, uploaded videos, and generated clips must remain local and must not be committed to GitHub.

## Install in Termux
```bash
pkg update -y
pkg install python ffmpeg -y
python -m pip install -r requirements.txt
termux-setup-storage
```

Clone the repository:
```bash
cd ~
git clone https://github.com/destinyjohnson7077-web/Oporation-mcdonald-mobile.git OperationMcDonaldMobile
cd OperationMcDonaldMobile
```

Create a local `client_secret.json` from a Google Cloud OAuth **Web application** credential. Keep it out of GitHub. The OAuth redirect URI must match the callback configured in Google Cloud. For local Termux use, configure:
`http://localhost:5000/oauth2callback`

Run:
```bash
python app.py
```
Open `http://127.0.0.1:5000` in your phone browser.

## Configure YouTube search
Open `app.py` and put your YouTube Data API v3 key in the `YOUTUBE_API_KEY` setting. Do not share the key or commit it to a public repository. If the key was previously exposed, rotate it in Google Cloud first.

## Notes
This is the initial repository foundation. The clipper creates short vertical excerpts from locally uploaded, authorized source files. Advanced speech-based highlight ranking and caption transcription are follow-on features, not yet implemented.
