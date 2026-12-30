"""Earshot Audio Mastering — EBU R128 loudness normalization & vocal clarity for medical lectures."""
import subprocess


def master_lecture_audio(input_path: str, output_path: str) -> str:
    """Applies high-pass filter, gentle speech compression, and EBU R128 loudness normalization."""
    af_chain = (
        "highpass=f=80,"
        "lowpass=f=12000,"
        "acompressor=threshold=-18dB:ratio=3:attack=5:release=50,"
        "loudnorm=I=-16:TP=-1.5:LRA=11"
    )
    subprocess.run([
        "ffmpeg", "-y", "-i", input_path,
        "-af", af_chain,
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        output_path,
    ], check=True)
    return output_path


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Usage: python -m pipeline.earshot_audio <input.mp4> <output.mp4>")
    else:
        print(master_lecture_audio(sys.argv[1], sys.argv[2]))
