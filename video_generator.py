import numpy as np
import random
import os
import glob
import math

from PIL import Image, ImageDraw, ImageFont

from moviepy import (
    AudioFileClip,
    ImageClip,
    VideoFileClip,
    CompositeVideoClip,
)

from moviepy.video.fx import Loop
from faster_whisper import WhisperModel


# ---------------- CORE CONFIG ---------------- #

model = WhisperModel(
    "tiny",
    device="cpu",
    compute_type="int8",
    cpu_threads=4
)

SCREEN_W = 1080
SCREEN_H = 1920

SAFE_MARGIN = 75
ASSET_SEGMENT_SECONDS = 5
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


# ---------------- VISUAL EFFECTS ---------------- #

def apply_cinematic_darken(clip):
    return clip.image_transform(
        lambda pic: (pic * 0.7).astype("uint8")
    )


# ---------------- TEXT RENDER ---------------- #

def create_word_data(text, font_path, max_width):
    target_size = 125
    min_size = 90

    try:
        font = ImageFont.truetype(
            font_path,
            target_size
        )
    except OSError:
        font = ImageFont.load_default()

    temp_draw = ImageDraw.Draw(
        Image.new("RGBA", (1, 1))
    )

    bbox = temp_draw.textbbox(
        (0, 0),
        text,
        font=font
    )

    w_text = bbox[2] - bbox[0]
    h_text = bbox[3] - bbox[1]

    if w_text > max_width:
        scale = max_width / w_text
        new_size = max(
            min_size,
            int(target_size * scale)
        )

        try:
            font = ImageFont.truetype(font_path, new_size)
        except OSError:
            font = ImageFont.load_default()

        bbox = temp_draw.textbbox(
            (0, 0),
            text,
            font=font
        )

        w_text = bbox[2] - bbox[0]
        h_text = bbox[3] - bbox[1]

    canvas_w = int(w_text + 50)
    canvas_h = int(h_text + 50)

    img = Image.new(
        "RGBA",
        (canvas_w, canvas_h),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(img)

    draw.text(
        (canvas_w // 2, canvas_h // 2),
        text,
        font=font,
        fill=(255, 255, 255),
        stroke_width=15,
        stroke_fill=(0, 0, 0),
        anchor="mm"
    )

    return np.array(img), canvas_w, canvas_h


# ---------------- MAIN GENERATOR ---------------- #

def _find_assets(assets_folder):
    assets = []
    for folder, _, filenames in os.walk(assets_folder):
        assets.extend(
            os.path.join(folder, name)
            for name in filenames
            if os.path.splitext(name)[1].lower()
            in IMAGE_EXTENSIONS | VIDEO_EXTENSIONS
        )
    return sorted(assets)


def _make_background(asset_path, start, duration):
    extension = os.path.splitext(asset_path)[1].lower()
    if extension in IMAGE_EXTENSIONS:
        with Image.open(asset_path) as source:
            image = source.convert("RGB")
            scale = max(SCREEN_W / image.width, SCREEN_H / image.height)
            image = image.resize(
                (math.ceil(image.width * scale), math.ceil(image.height * scale)),
                Image.LANCZOS,
            )
            left = (image.width - SCREEN_W) // 2
            top = (image.height - SCREEN_H) // 2
            image = image.crop((left, top, left + SCREEN_W, top + SCREEN_H))
        clip = ImageClip(np.array(image))
    else:
        source = VideoFileClip(asset_path).without_audio()
        if source.duration >= duration:
            latest_start = source.duration - duration
            source_start = random.uniform(0, latest_start)
            clip = source.subclipped(source_start, source_start + duration)
        else:
            clip = source.with_effects([Loop(duration=duration)])

        scale = max(SCREEN_W / clip.w, SCREEN_H / clip.h)
        clip = clip.resized(scale).cropped(
            x_center=clip.w * scale / 2,
            y_center=clip.h * scale / 2,
            width=SCREEN_W,
            height=SCREEN_H,
        )

    return apply_cinematic_darken(
        clip.with_start(start).with_duration(duration)
    )


def generate_reel(audio_path, assets_folder="assets", output_name="output.mp4"):
    assets = _find_assets(assets_folder)
    if not assets:
        raise FileNotFoundError(f"No image or video assets found in {assets_folder}")

    fonts_folder = os.path.join(os.path.dirname(__file__), "fonts")
    font_files = sorted(
        glob.glob(os.path.join(fonts_folder, "*.ttf"))
        + glob.glob(os.path.join(fonts_folder, "*.otf"))
    )
    if not font_files:
        raise FileNotFoundError(f"No .ttf or .otf caption fonts found in {fonts_folder}")

    segments, _ = model.transcribe(audio_path, word_timestamps=True)
    all_words = [word for segment in segments for word in segment.words]

    speech_audio = AudioFileClip(audio_path)
    total_duration = speech_audio.duration
    if total_duration <= 0:
        speech_audio.close()
        raise ValueError(f"Audio file has no playable duration: {audio_path}")

    text_clips = []
    curr_x = SAFE_MARGIN
    curr_y = SCREEN_H // 3
    line_h = 0
    max_w = SCREEN_W - (SAFE_MARGIN * 2)
    bottom_limit = SCREEN_H - 600
    current_view_start = 0
    words_in_current_view = []

    def flush_view(end_time):
        nonlocal curr_x, curr_y, line_h, current_view_start, words_in_current_view
        if end_time <= current_view_start or not words_in_current_view:
            return

        for word_clip, word_start in words_in_current_view:
            text_clips.append(
                word_clip.with_duration(end_time - word_start)
            )
        current_view_start = end_time
        words_in_current_view = []

    try:
        for word_obj in all_words:
            word = word_obj.word.strip().upper()
            if not word:
                continue

            arr, width, height = create_word_data(
                word, random.choice(font_files), max_w
            )
            if curr_x + width > SCREEN_W - SAFE_MARGIN:
                curr_x = SAFE_MARGIN
                curr_y += line_h + 45
                line_h = 0

            if curr_y + height > bottom_limit:
                flush_view(word_obj.start)
                curr_x = SAFE_MARGIN
                curr_y = SCREEN_H // 3
                line_h = 0

            word_clip = (
                ImageClip(arr)
                .with_start(word_obj.start)
                .with_position((curr_x, curr_y))
            )
            words_in_current_view.append((word_clip, word_obj.start))
            curr_x += width + 30
            line_h = max(line_h, height)

        flush_view(total_duration)

        background_clips = []
        asset_count = math.ceil(total_duration / ASSET_SEGMENT_SECONDS)
        for index in range(asset_count):
            start = index * ASSET_SEGMENT_SECONDS
            duration = min(ASSET_SEGMENT_SECONDS, total_duration - start)
            background_clips.append(
                _make_background(random.choice(assets), start, duration)
            )

        video = (
            CompositeVideoClip(
                background_clips + text_clips,
                size=(SCREEN_W, SCREEN_H),
            )
            .with_duration(total_duration)
            .with_audio(speech_audio)
        )
        video.write_videofile(
            output_name,
            fps=30,
            codec="libx264",
            audio_codec="aac",
            threads=4,
            preset="ultrafast",
        )
        video.close()
    finally:
        speech_audio.close()

    caption = " ".join(
        word.word.strip() for word in all_words if word.word.strip()
    )[:120].strip().title()
    return {"last_index": asset_count, "caption": caption}


if __name__ == "__main__":
    audio_files = [
        os.path.join(folder, name)
        for folder, _, filenames in os.walk("audio")
        for name in filenames
        if os.path.splitext(name)[1].lower() in {".mp3", ".wav", ".m4a", ".aac", ".ogg"}
    ]
    if not audio_files:
        raise FileNotFoundError("No supported audio files found in audio/")

    selected_audio = random.choice(audio_files)
    print(f"Generating video from {selected_audio}")
    print(generate_reel(selected_audio, output_name="generated_video.mp4"))