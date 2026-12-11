# Viral Voltage Facebook Reels auto-upload

This worker publishes Facebook Page Reels from the existing local `data/upload_queue.json` used by the YouTube uploader. It does not copy media into a second pool and does not change YouTube's approval or status fields.

## Separate safety gates

Each shared queue item must explicitly contain:
- `facebook_approved: true`
- `facebook_rights_confirmed: true`

By default, the Reel is uploaded as a Facebook **Draft**. To publish immediately, the item must additionally contain `facebook_publish_approved: true`. YouTube approval does not automatically approve Facebook publishing. Only upload content you own or have documented permission to publish.

Facebook upload status is tracked independently in `facebook_status` and `data/facebook_upload_state.json`. Ambiguous/interrupted uploads become `needs_review`; check the Page's Reels and drafts before manually retrying.

## Meta setup

1. Create a Meta developer app at https://developers.facebook.com/ and add the Facebook Login / Pages capabilities required by Meta.
2. Use a Facebook Page you administer and a Page access token for that Page.
3. The Page publishing flow requires the Page's `CREATE_CONTENT` task and permissions including `pages_manage_posts`, `pages_read_engagement`, and `pages_show_list`. App review / business verification may be required for production access depending on the app and account.
4. Save the Page ID in `config/facebook_page_id`.
5. Save the Page access token in `config/facebook_page_access_token`. Do not put it in GitHub, chat, or screenshots. Rotate it if exposed.
6. Install dependencies with `python -m pip install -r requirements.txt`.

The worker uses Meta Graph API v27.0 by default. You can override the version with `META_GRAPH_API_VERSION` after checking Meta's current supported version.

## Start the worker in Termux

Run from the repository root:

```bash
termux-wake-lock
nohup python facebook_reels_uploader.py --interval 300 > data/facebook_worker.out 2>&1 &
```

It checks the same shared queue every five minutes. Start YouTube's `viral_voltage_uploader.py` separately; the two workers maintain separate state and locks.

Stop only the Facebook worker with:

```bash
pkill -f facebook_reels_uploader.py
```

Release the Android wake lock only when no other background worker needs it:

```bash
termux-wake-unlock
```

## Queue item example

Add these fields to an existing item in `data/upload_queue.json` after reviewing the clip:

```json
{
  "facebook_approved": true,
  "facebook_rights_confirmed": true,
  "facebook_publish_approved": false
}
```

This creates a draft, not a public Reel. Set `facebook_publish_approved` to `true` only when you explicitly want that item published publicly. Existing YouTube fields such as `approved`, `rights_confirmed`, `privacyStatus`, and `publish_approved` remain unchanged.

If an item is `needs_review`, inspect Facebook Page Reels/drafts first. Only after confirming no Reel was created, run `python facebook_reels_uploader.py --once --retry-reviewed ITEM_ID` (or use the worker's documented retry control after updating the command parser). Do not retry an uncertain upload blindly.

## Test

```bash
python -m unittest discover -s tests -p "test_facebook_reels_uploader.py" -v
```

Meta's API can reject publishing because of missing permissions, Page task access, app review, rate limits, or unsupported media. The worker records failures locally; it cannot grant Meta permissions or guarantee monetization.
