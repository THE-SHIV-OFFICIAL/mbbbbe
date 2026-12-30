"""Whisper Subtitle Generator — Generates synchronized WebVTT captions for BETA Video Player."""
from pathlib import Path


def format_timestamp(seconds: float) -> str:
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    ms = int((seconds - int(seconds)) * 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}.{ms:03d}"


def generate_vtt(audio_or_video: str, output_vtt: str, model_name: str = "base") -> str:
    """Transcribe lecture audio using OpenAI Whisper and save as WebVTT."""
    import whisper  # Requires `pip install openai-whisper`

    model = whisper.load_model(model_name)
    result = model.transcribe(audio_or_video, language="en")

    lines = ["WEBVTT", ""]
    for seg in result.get("segments", []):
        start = format_timestamp(seg["start"])
        end = format_timestamp(seg["end"])
        text = seg["text"].strip()
        lines.append(f"{start} --> {end}\n{text}\n")

    out_path = Path(output_vtt)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return str(out_path)


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Usage: python -m pipeline.whisper_subtitles <lecture.mp4> <output.vtt> [model]")
    else:
        print(generate_vtt(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "base"))
