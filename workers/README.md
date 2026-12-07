# Windows media worker

This is an isolated, stdlib-only bridge between Operation McDonald's job queue and a separately installed Chopify checkout. It does not install Chopify, modify the Termux app, or download source videos.

## Safety model

- Only local media files are accepted. URL inputs are rejected.
- Every job must include `authorized: true` and a non-empty `permission_record_id`.
- Only supported video extensions are accepted.
- Job IDs are restricted to safe filename characters.
- Commands are passed as an argument array with `shell=False`.
- The worker calls Chopify's `prepare` stage only. Human review and render/publish remain separate steps.
- Source files, manifests, transcripts and rendered media should stay local and must not be committed to Git.

The permission flag is an explicit workflow gate, not legal verification. The operator remains responsible for checking the actual rights.

## Manifest example

Save this as a local file such as `authorized_job.json` (do not commit real manifests):

```json
{
  "job_id": "sample-001",
  "source_path": "C:/Videos/authorized_sample.mp4",
  "permission_record_id": "permission-document-or-contract-reference",
  "authorized": true,
  "timeout_seconds": 21600
}
```

## Run on Windows

From PowerShell, after installing Chopify in its own Python 3.11+ environment:

```powershell
python workers/chopify_worker.py .\authorized_job.json --chopify-root C:\AI\chopify --projects-root C:\AI\operation-mcdonald-worker
```

The script uses the Python interpreter that launches the worker. Therefore invoke it with the Python executable from the Chopify virtual environment, for example:

```powershell
C:\AI\chopify\.venv\Scripts\python.exe workers\chopify_worker.py .\authorized_job.json --chopify-root C:\AI\chopify --projects-root C:\AI\operation-mcdonald-worker
```

It writes `worker_result.json` in the job project folder. Chopify prepares candidates; it does not automatically approve, render, upload or publish them.

## Current boundary

The Termux Flask dashboard is not yet connected to this worker. This is a safe local execution prototype and contract. A later authenticated job-transfer endpoint can be added after the worker is tested on Windows.
