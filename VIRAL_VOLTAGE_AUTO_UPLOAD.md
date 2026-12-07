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

Open **Viral Voltage upload queue** from the main dashboard. Choose a file already inside `outputs/` or `uploads/`, enter its title and optional description/tags, and confirm that you own it or have documented permission to publish it. The item is added as an **unapproved private draft**. Tap **Approve private upload** only when you are ready. This approval is separate from approving a public discovery candidate.

The local queue is stored in ignored `data/upload_queue.json`. The discovery queue is never copied into it.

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

A phone-based worker runs only while Android/Termux permits it; battery
optimization, reboots, and force-stopping Termux can pause it. We should test a
single private upload before enabling unattended operation.
