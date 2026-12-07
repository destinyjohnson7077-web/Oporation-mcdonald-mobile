# Windows media worker

This is an isolated, stdlib-only bridge between Operation McDonald's job queue and a separately installed Chopify checkout. It does not install Chopify, modify the Termux app, or download source videos.

## Safety model

- Only local media files are accepted. URL inputs are rejected.
- Every job must include `authorized: true` and a non-empty `permission_record_id`.
- Only supported video extensions are accepted.
- Job IDs are restricted to safe filename characters.
- Commands are passed as an argument array with `shell=False`.
- Timeouts are restricted to 30 seconds through 24 hours.
- The worker calls Chopify's `prepare` stage only. Human review and render/publish remain separate steps.
- Source files, manifests, transcripts and rendered media should stay local and must not be committed to Git.

The permission flag is an explicit workflow gate, not legal verification. The operator remains responsible for checking the actual rights.

## Manifest example

The format is defined in `schemas/worker-job.schema.json`. Save this as a local file such as `authorized_job.json` (do not commit real manifests):

```json
{
  "job_id": "sample-001",
  "source_path": "C:/Videos/authorized_sample.mp4",
  "permission_record_id": "permission-document-or-contract-reference",
  "authorized": true,
  "timeout_seconds": 21600
}
```

## Prepare the isolated Windows benchmark

Use PowerShell from the Operation McDonald repository:

```powershell
.\workers\windows\prepare_chopify.ps1
```

That clones the pinned Chopify v1.4.0 tag into `%USERPROFILE%\AI\chopify` and creates a Python 3.11 virtual environment. It does not install Python packages or process footage.

After reviewing the pinned repository's `requirements.txt`, explicitly opt into package installation:

```powershell
.\workers\windows\prepare_chopify.ps1 -InstallDependencies
```

The script refuses to overwrite an existing target directory. It requires Git, the Python 3.11 launcher and FFmpeg/ffprobe on PATH.

## Run a permission-cleared sample

From the Operation McDonald repository:

```powershell
C:\Users\YOUR_USER\AI\chopify\.venv\Scripts\python.exe workers\chopify_worker.py .\authorized_job.json --chopify-root C:\Users\YOUR_USER\AI\chopify --projects-root C:\Users\YOUR_USER\AI\operation-mcdonald-worker
```

It writes `worker_result.json` in the job project folder. Chopify prepares candidates; it does not automatically approve, render, upload or publish them.

## Tests

Run the stdlib-only safety checks:

```powershell
py -3.11 -m unittest discover -s workers/tests -v
```

GitHub Actions also runs the worker tests on Python 3.11 and 3.14.

## Current boundary

The Termux Flask dashboard is not yet connected to this worker. This is a safe local execution prototype and contract. A later authenticated job-transfer endpoint can be added after the worker is tested on Windows.
