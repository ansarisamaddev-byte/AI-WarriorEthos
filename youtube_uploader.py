
import json
import os
import random
import tempfile
from pathlib import Path

import googleapiclient.discovery
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.http import MediaFileUpload

from video_generator import generate_reel


BASE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = BASE_DIR / "config"
TOKEN_FILE = CONFIG_DIR / "warriorethos_token.json"

SUPPORTED_AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".m4a", ".aac", ".ogg"
}


def get_service():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    # GitHub Actions secret takes priority.
    encoded_token = os.environ.get("YOUTUBE_TOKEN_JSON_BASE64")

    if encoded_token:
        import base64

        token_json = base64.b64decode(encoded_token).decode("utf-8")
        credentials = Credentials.from_authorized_user_info(
            json.loads(token_json),
            scopes=[
                "https://www.googleapis.com/auth/youtube.upload",
                "https://www.googleapis.com/auth/youtube.readonly"
            ]
        )

    elif TOKEN_FILE.is_file():
        credentials = Credentials.from_authorized_user_file(
            str(TOKEN_FILE),
            scopes=[
                "https://www.googleapis.com/auth/youtube.upload",
                "https://www.googleapis.com/auth/youtube.readonly"
            ]
        )

    else:
        raise FileNotFoundError(
            f"YouTube token not found: {TOKEN_FILE}. "
            "Run youtube_authenticator.py first."
        )

    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())

        # Save refreshed credentials locally.
        if not encoded_token:
            TOKEN_FILE.write_text(
                credentials.to_json(),
                encoding="utf-8"
            )

    if not credentials.valid:
        raise RuntimeError(
            "YouTube credentials are invalid. "
            "Run youtube_authenticator.py again."
        )

    return googleapiclient.discovery.build(
        "youtube",
        "v3",
        credentials=credentials,
        cache_discovery=False
    )


def upload_to_youtube(video_path, title, description, tags):
    youtube = get_service()

    request = youtube.videos().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": title[:100],
                "description": description,
                "tags": tags,
                "categoryId": "22",
            },
            "status": {
                "privacyStatus": "public"
            },
        },
        media_body=MediaFileUpload(
            video_path,
            mimetype="video/mp4",
            resumable=True
        ),
    )

    response = None

    while response is None:
        status, response = request.next_chunk()

        if status:
            print(
                f"Upload progress: {int(status.progress() * 100)}%"
            )

    video_id = response["id"]

    print(f"Uploaded: https://www.youtube.com/watch?v={video_id}")

    return video_id


def find_audio_files(audio_folder):
    audio_files = []

    for folder, _, filenames in os.walk(audio_folder):
        audio_files.extend(
            os.path.join(folder, name)
            for name in filenames
            if Path(name).suffix.lower() in SUPPORTED_AUDIO_EXTENSIONS
        )

    return sorted(audio_files)


def run_automation():
    audio_folder = BASE_DIR / "audio"
    audio_files = find_audio_files(audio_folder)

    if not audio_files:
        raise FileNotFoundError(
            f"No supported audio files found in {audio_folder}"
        )

    audio_path = random.choice(audio_files)

    print(
        f"Selected audio: {os.path.relpath(audio_path, BASE_DIR)}"
    )

    with tempfile.TemporaryDirectory(
        prefix="youtube-video-"
    ) as temp_dir:

        video_path = os.path.join(
            temp_dir,
            "generated_video.mp4"
        )

        result = generate_reel(
            audio_path=audio_path,
            assets_folder=str(BASE_DIR / "assets"),
            output_name=video_path,
        )

        caption = (
            result["caption"]
            or Path(audio_path).stem
        )

        tags = [
            "motivation",
            "mindset",
            "discipline",
            "shorts"
        ]

        title = f"{caption} #shorts"

        description = (
            f"{caption}\n\n"
            "#motivation #mindset #discipline #shorts\n\n"
            "Subscribe for more."
        )

        upload_to_youtube(
            video_path,
            title,
            description,
            tags
        )


if __name__ == "__main__":
    run_automation()
