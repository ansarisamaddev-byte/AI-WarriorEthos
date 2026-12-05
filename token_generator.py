
import os
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

BASE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = BASE_DIR / "config"

CLIENT_FILE = CONFIG_DIR / "client_secret.json"
TOKEN_FILE = CONFIG_DIR / "warriorethos_token.json"

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly"
]


def authorize():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    if not CLIENT_FILE.exists():
        raise FileNotFoundError(f"Missing OAuth credentials: {CLIENT_FILE}")

    flow = InstalledAppFlow.from_client_secrets_file(
        str(CLIENT_FILE),
        scopes=SCOPES
    )

    credentials = flow.run_local_server(
        host="localhost",
        port=0,
        open_browser=True,
        access_type="offline",
        prompt="consent"
    )

    if not credentials.refresh_token:
        raise RuntimeError(
            "Google did not return a refresh token. "
            "Revoke the app's previous access and authorize again."
        )

    TOKEN_FILE.write_text(
        credentials.to_json(),
        encoding="utf-8"
    )

    print("\nYouTube authorization successful!")
    print(f"Token saved: {TOKEN_FILE}")
    print("Refresh token available:", bool(credentials.refresh_token))


if __name__ == "__main__":
    authorize()
