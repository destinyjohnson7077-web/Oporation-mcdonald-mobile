# Viral Voltage YouTube auto-upload

This is a local Termux uploader for the Operation McDonald Mobile project. It
uses the connected channel's Google OAuth token and YouTube Data API resumable
uploads. It does not scrape or download third-party videos.

## Safety defaults

- Queue entries must explicitly set `approved: true` and
  `rights_confirmed: true`.
- Upload visibility defaults to `private`.
- Public uploads additionally require `publish_approved: true`.
- Media paths must be inside `outputs/` or `uploads/`.
- Tokens, client secrets, media, and queue state stay local and are ignored by Git.
- The worker takes an exclusive local lock so two uploader processes cannot
  process the same queue concurrently.

## Reliability and recovery

- Queue and state JSON files are replaced atomically.
- Resumable chunk requests retry transient transport errors and HTTP 408, 429,
  500, 502, 503, and 504 responses, with exponential backoff capped at 60
  seconds and support for a server `Retry-After` header.
- Retries continue the **same resumable request/session**. The worker does not
  start a second upload just because a chunk request timed out.
- Successful YouTube video IDs and upload timestamps are saved in both the
  queue item and local state file. Uploaded items are not selected again.
- A non-transient failure is marked `failed`.
- If transient retries are exhausted, the item is marked `needs_review`. The
  server may have accepted the upload even if the client did not receive its
  final response.
- If Termux stops while an item is `uploading`, the next run changes it to
  `needs_review` rather than automatically uploading it again. Check YouTube
  Studio before any manual retry. This conservative rule prevents duplicate
  public videos after an ambiguous network failure or process crash.

The uploader deliberately does **not** auto-retry an ambiguous completed upload
in a new session: YouTube's resumable upload response can be lost after the
server has accepted the video. Check YouTube Studio first.

## 1. Create the Viral Voltage channel

In YouTube's Android app, sign in with the Google account you want to own the
brand. Tap your profile picture, choose **Your channel**, then create the channel
named **Viral Voltage**. In YouTube Studio, open **Customization > Basic info**
and try the handle `@TheViralVoltage`. Handles are unique and availability can
change; if it is unavailable, try `@TheViralVoltageShorts`.

## 2. Re-authorize YouTube upload access

The app's OAuth scopes now include `youtube.upload`. Restart the Flask app,
disconnect/reconnect YouTube, and approve the requested permissions. If Google
keeps reusing the old grant, remove this app's access from your Google Account
third-party connections and connect again. Never put OAuth files in GitHub.

## 3. Queue a local video in the dashboard

Open **Viral Voltage upload queue** from the main dashboard. Choose a file
already inside `outputs/` or `uploads/`, enter its title and optional
description/tags, and confirm that you own it or have documented permission to
publish it. The item is added as an **unapproved private draft**. Tap
**Approve private upload** only when you are ready. This approval is separate
from approving a public discovery candidate.

The local queue is stored in ignored `data/upload_queue.json`. The discovery
queue is never copied into it.

## 4. Test one upload privately

From the project directory:

```bash
python viral_voltage_uploader.py --once
```

Check YouTube Studio before changing the queue entry to public. To publish
publicly, set both `privacyStatus` to `public` and `publish_approved` to
`true` for that specific item.

## 5. Run the queue worker

Keep Termux awake, then run:

```bash
termux-wake-lock
nohup python viral_voltage_uploader.py --interval 300 > data/uploader_worker.out 2>&1 &
```

The worker checks every five minutes. Stop it with:

```bash
pkill -f viral_voltage_uploader.py
termux-wake-unlock
```

The phone-based worker runs only while Android/Termux permits it; battery
optimization, reboots, and force-stopping Termux can pause it. Test one private
upload before enabling unattended operation.

## 6. Upload Control Center

Open **Viral Voltage upload queue** from the dashboard. The page now shows
pending, uploading, uploaded, failed, and needs-review counts, plus each item's
attempt count, last attempt, upload timestamp, error details, and YouTube link.

- A definite failed upload can be returned to pending with **Retry failed upload**.
- Older queue items marked `error` are treated as failed for compatibility.
- An ambiguous `needs_review` upload requires checking YouTube Studio and
  explicitly confirming it was not uploaded before the retry control will
  requeue it.
- Retry does not remove the rights or approval requirements, and does not
  change the item's privacy setting or public-publishing approval.
- A successful upload cannot be retried from this control.

The dashboard retry action only requeues the item. The uploader must be running
(or be started separately) before another upload attempt occurs.

## 7. Automated reliability tests

Run the uploader's network retry, backoff, lock, interrupted-upload, and
duplicate-prevention tests:

```bash
python -m unittest discover -s tests -p "test_viral_voltage_uploader.py" -v
```

GitHub Actions runs these tests alongside the Windows worker safety tests on
Python 3.11 and 3.14.


## Clip Approval Studio

Open **Viral Voltage clip approval studio** from the local dashboard. It lists
rendered video files found directly inside `outputs/` and provides an in-browser
preview. Only local files are considered; public Shorts discovery results are
never imported as media.

For each clip, provide a permission record reference and confirm that you own
the clip or have documented permission to publish it. Use `owner-created` for
your own original footage. The clip enters a separate review queue as
`pending_review`.

After previewing, approve or reject the clip. Approval here is editorial review,
not upload approval. For an approved clip, edit its title, description, and
tags, then choose **Add to private upload drafts**. The app creates a private,
unapproved upload-queue item. You must separately approve that item in the
Upload Control Center before the uploader can process it.

Metadata suggestions are currently deterministic filename-based defaults,
not AI-generated descriptions or virality predictions. The clip pipeline does
not download media, publish automatically, or grant rights to third-party
content.


## Ranked local clip production

The dashboard's **Create vertical clips** form now runs the local FFmpeg clip
intelligence analyzer against the uploaded source. The user must confirm that
they own the source or have documented permission to edit it before processing
starts. Public YouTube discovery entries are not downloaded or used as source
media.

The analyzer ranks candidate windows using silence/dead-air and scene-change
signals. The renderer selects the strongest non-overlapping windows, then
creates 1080×1920 H.264/AAC MP4 files. It fits and pads the original frame to
avoid silently cropping off source content. Each render is checked with
ffprobe for duration and exact output dimensions.

Completed clips are automatically added to **Clip Approval Studio** with the
upload form's rights confirmation and a local permission-reference ID. This
reference records the user's confirmation; it is not independent legal proof
of ownership or permission. Review approval is still required, followed by a
separate private-upload approval. Public publishing remains separately locked.

The score is an explainable technical activity heuristic, not a trained model,
creative understanding, or prediction of views/retention. Speech transcription,
caption generation, and creative payoff detection are not included yet.
