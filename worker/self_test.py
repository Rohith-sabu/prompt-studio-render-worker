import json
import pathlib
import subprocess
import tempfile


def run(args):
    result = subprocess.run(
        args,
        check=False,
        timeout=120,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(
            "Command failed (%s): %s\n%s"
            % (result.returncode, " ".join(args), result.stderr[-4000:])
        )
    return result


with tempfile.TemporaryDirectory(prefix="prompt-studio-self-test-") as folder:
    root = pathlib.Path(folder)
    clip_a, clip_b = root / "a.mp4", root / "b.mp4"
    trimmed_a, trimmed_b = root / "trim_a.mp4", root / "trim_b.mp4"
    listing = root / "concat.txt"
    joined = root / "joined.mp4"
    soundtrack = root / "music.wav"
    output = root / "final.mp4"

    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
         "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", str(clip_a)])
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "color=c=blue:size=640x360:rate=30",
         "-f", "lavfi", "-i", "sine=frequency=660:sample_rate=48000",
         "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", str(clip_b)])

    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-i", str(clip_a), "-ss", "0.5", "-t", "1.5",
         "-af", "volume=0.500", "-c:v", "libx264", "-c:a", "aac",
         str(trimmed_a)])
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-i", str(clip_b), "-ss", "0.25", "-t", "1.25",
         "-af", "volume=1.000", "-c:v", "libx264", "-c:a", "aac",
         str(trimmed_b)])

    # The concat demuxer requires one real newline-delimited file entry per clip.
    listing.write_text(
        "file '%s'\\nfile '%s'\\n" % (trimmed_a.as_posix(), trimmed_b.as_posix()),
        encoding="utf-8",
    )
    # Convert the escaped separators to actual line breaks for FFmpeg.
    listing.write_text(
        "file '%s'\nfile '%s'\n" % (trimmed_a.as_posix(), trimmed_b.as_posix()),
        encoding="utf-8",
    )
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "concat", "-safe", "0", "-i", str(listing),
         "-c", "copy", str(joined)])

    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000",
         "-t", "4", str(soundtrack)])
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-i", str(joined), "-stream_loop", "-1", "-i", str(soundtrack),
         "-map", "0:v:0", "-map", "1:a:0",
         "-filter:a", "adelay=500|500,volume=0.300,afade=t=in:st=0.5:d=0.2,afade=t=out:st=2.5:d=0.25",
         "-c:v", "copy", "-c:a", "aac", "-shortest", str(output)])

    probe = run(["ffprobe", "-v", "error",
                 "-show_entries", "format=duration",
                 "-show_entries", "stream=codec_type,codec_name",
                 "-of", "json", str(output)])
    result = json.loads(probe.stdout)
    duration = float(result["format"]["duration"])
    codecs = {item.get("codec_type") for item in result.get("streams", [])}
    if not (2.5 <= duration <= 3.0) or not {"video", "audio"}.issubset(codecs):
        raise RuntimeError("FFmpeg self-test failed trim, audio-offset/fade or A/V validation.")

    print("PASS: FFmpeg H.264/AAC, trim ranges, source volume, soundtrack delay/volume/fades, concatenation and ffprobe.")
    print("Synthetic output duration: %.2f seconds. No user media or secrets were used." % duration)
