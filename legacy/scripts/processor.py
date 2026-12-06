"""Background video processor for Operation McDonald Mobile Edition."""
import json
import os
import subprocess
import threading
import time
import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOWNLOADS = os.path.join(BASE, "downloads")
OUTPUT = os.path.join(BASE, "clips")
JOBS = os.path.join(BASE, "jobs.json")
CLIP_LENGTH = 30
MAX_CLIPS = 5
SAMPLE_RATE = 8000

os.makedirs(DOWNLOADS, exist_ok=True)
os.makedirs(OUTPUT, exist_ok=True)

# The Flask app and this module share this lock so queue writes don't collide.
QUEUE_LOCK = threading.RLock()


def load_jobs():
    with QUEUE_LOCK:
        if not os.path.exists(JOBS):
            return []
        with open(JOBS, "r", encoding="utf-8") as f:
            return json.load(f)


def save_jobs(jobs):
    with QUEUE_LOCK:
        temp = JOBS + ".tmp"
        with open(temp, "w", encoding="utf-8") as f:
            json.dump(jobs, f, indent=2)
        os.replace(temp, JOBS)


def update_job(index, status):
    jobs = load_jobs()
    if 0 <= index < len(jobs):
        jobs[index]["status"] = status
        save_jobs(jobs)


def run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "Command failed")[-2500:]
        raise RuntimeError(message)
    return result.stdout.strip()


def normalize(values):
    values = np.asarray(values, dtype=np.float32)
    if len(values) == 0:
        return values
    low, high = np.percentile(values, [10, 95])
    if high <= low:
        return np.zeros_like(values)
    return np.clip((values - low) / (high - low), 0, 1)


def read_exact(pipe, size):
    chunks = []
    remaining = size
    while remaining:
        chunk = pipe.read(remaining)
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def analyze_audio(video, duration):
    print("Analyzing audio excitement...")
    raw_path = os.path.join(DOWNLOADS, "analysis_audio.raw")
    result = subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", video,
        "-map", "0:a:0", "-ac", "1", "-ar", str(SAMPLE_RATE),
        "-f", "s16le", raw_path
    ], capture_output=True)
    if result.returncode != 0 or not os.path.exists(raw_path):
        return np.zeros(int(duration) + 1, dtype=np.float32)
    try:
        samples = np.fromfile(raw_path, dtype=np.int16).astype(np.float32)
    finally:
        if os.path.exists(raw_path):
            os.remove(raw_path)
    seconds = len(samples) // SAMPLE_RATE
    if seconds == 0:
        return np.zeros(int(duration) + 1, dtype=np.float32)
    samples = samples[:seconds * SAMPLE_RATE]
    blocks = samples.reshape(seconds, SAMPLE_RATE)
    return normalize(np.sqrt(np.mean(blocks ** 2, axis=1)))


def analyze_visual(video, duration):
    print("Scanning visual activity...")
    command = [
        "ffmpeg", "-v", "error", "-i", video,
        "-vf", "fps=1,scale=160:90:flags=fast_bilinear,format=gray",
        "-an", "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"
    ]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    frame_size = 160 * 90
    previous = None
    changes = []
    try:
        while True:
            data = read_exact(process.stdout, frame_size)
            if len(data) != frame_size:
                break
            frame = np.frombuffer(data, dtype=np.uint8).astype(np.int16)
            changes.append(0.0 if previous is None else float(np.mean(np.abs(frame - previous))))
            previous = frame
    finally:
        if process.stdout:
            process.stdout.close()
        if process.stderr:
            process.stderr.close()
        process.wait()
    changes = np.asarray(changes, dtype=np.float32)
    target = int(duration) + 1
    if len(changes) < target:
        changes = np.pad(changes, (0, target - len(changes)))
    else:
        changes = changes[:target]
    return normalize(changes)


def find_highlights(video, duration):
    audio = analyze_audio(video, duration)
    visual = analyze_visual(video, duration)
    size = min(len(audio), len(visual))
    activity = audio[:size] * 0.60 + visual[:size] * 0.40
    window = max(1, min(CLIP_LENGTH, int(duration)))
    if len(activity) < window:
        return [0.0]
    scores = np.convolve(activity, np.ones(window, dtype=np.float32) / window, mode="valid")
    candidates = list(range(0, len(scores), 2))
    candidates.sort(key=lambda x: float(scores[x]), reverse=True)
    count = min(MAX_CLIPS, max(1, int(duration // window)))
    selected = []
    for start in candidates:
        if all(abs(start - chosen) >= window for chosen in selected):
            selected.append(start)
        if len(selected) >= count:
            break
    return sorted(selected)


def process_job(index, job):
    """Download, score and render one authorized queued source video."""
    video = None
    try:
        print("Downloading authorized source video...")
        # Unique output names avoid stale downloads being mistaken for a new job.
        source_template = os.path.join(DOWNLOADS, f"job{index + 1}_source.%(ext)s")
        result = run([
            "yt-dlp", "--no-playlist", "--no-warnings", "--quiet",
            "-f", "bv*+ba/b", "--merge-output-format", "mp4",
            "--print", "after_move:filepath", "-o", source_template, job["url"]
        ])
        paths = [line.strip() for line in result.splitlines() if line.strip()]
        if not paths:
            raise RuntimeError("yt-dlp did not report the downloaded file path")
        video = paths[-1]
        if not os.path.isfile(video):
            raise RuntimeError("Downloaded video not found")

        print("Analyzing video duration...")
        duration = float(run([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", video
        ]))
        if duration < 5:
            raise RuntimeError("Video is too short")

        starts = find_highlights(video, duration)
        clip_length = min(CLIP_LENGTH, duration)
        created = []
        print("Selected", len(starts), "candidate highlights")
        for clip_number, start in enumerate(starts, 1):
            destination = os.path.join(OUTPUT, f"job{index + 1}_clip{clip_number}.mp4")
            run([
                "ffmpeg", "-y", "-ss", str(start), "-i", video, "-t", str(clip_length),
                "-vf", "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", destination
            ])
            created.append(os.path.basename(destination))
            print("Created:", destination, "| Start:", round(start, 1), "seconds")
        jobs = load_jobs()
        if index < len(jobs):
            jobs[index]["clips"] = created
            jobs[index]["status"] = f"Completed - {len(created)} clips created"
            save_jobs(jobs)
        print("PROCESSING COMPLETE!")
    finally:
        # Source video and analysis audio are temporary; keep rendered clips.
        if video and os.path.isfile(video):
            try:
                os.remove(video)
            except OSError:
                pass


def process_next_job():
    """Claim and process the next queued job. Returns True if one was found."""
    jobs = load_jobs()
    queued = [(i, job) for i, job in enumerate(jobs)
              if str(job.get("status", "")).startswith("Queued")]
    # If a video already has dashboard metadata, test that one first; otherwise FIFO.
    queued.sort(key=lambda pair: (0 if "metadata loaded" in str(pair[1].get("status", "")).lower() else 1, pair[0]))
    if not queued:
        return False
    index, job = queued[0]
    update_job(index, "Processing - downloading and analyzing")
    try:
        process_job(index, job)
    except Exception as error:
        update_job(index, "Failed - " + str(error)[:500])
        print("PROCESSING ERROR:", error)
    return True


def main():
    while process_next_job():
        pass
    print("No queued jobs found.")


if __name__ == "__main__":
    main()
