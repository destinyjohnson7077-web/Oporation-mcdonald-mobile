# Grabby Entertainment Intelligence Playbook

Purpose: improve discovery and editing decisions for short-form entertainment without assuming that raw views alone predict a good clip.

## 1. What "grabby" means operationally

Score a candidate across these dimensions:
- Immediate premise: can a viewer understand the situation in the first 1–2 seconds?
- Curiosity gap: does the opening create a clear unanswered question?
- Payoff: does the clip deliver a reveal, joke, win, fail, twist, or useful result?
- Pacing: does something meaningful change every few seconds?
- Emotional signal: humor, surprise, suspense, awe, frustration, empathy, or triumph.
- Context independence: can a new viewer follow it without a long setup?
- Audio/caption clarity: dialogue is understandable and captions do not obscure key action.
- Loop/share potential: ending encourages replay, comment, or sharing without misleading bait.
- Rights and originality: source owner permission is documented before any footage is edited or published.

Avoid treating controversy, humiliation, harassment, dangerous stunts, or misinformation as quality signals.

## 2. Topic research map

### Minecraft
Research buckets:
- New version snapshots, major updates, mods, seeds, builds, redstone inventions.
- Hardcore survival, one-life challenges, speedruns, unusual restrictions.
- Unexpected mob interactions, glitches, rare finds, before/after transformations.
- Multiplayer betrayals, team challenges, funny fails, creator collaborations.
Clip signals: visible objective, escalating difficulty, clear progress, surprising reveal, fast visual proof.

### Reddit-style stories
Research buckets:
- Relationship dilemmas, roommate/family conflict, workplace stories, confessions.
- Mystery, creepy encounters, unresolved questions, unexpected endings.
- Moral dilemmas and "what would you do?" discussions.
Clip signals: one-sentence premise, stakes introduced quickly, escalating details, clear payoff, audience discussion prompt.
Important: treat Reddit stories as copyrighted/user-generated material. Do not scrape Reddit or ingest Reddit posts/comments into AI training unless the rightsholder has expressly permitted that use and Reddit's current terms permit the access. Use original scripts, licensed submissions, or creator-authorized narration. Use public articles and trend reporting only as editorial context, not as a copied story source.

### Fortnite
Research buckets:
- Current season/patch changes, map/loot changes, events and collaborations.
- Ranked/competitive plays, clutch wins, unusual tactics, funny squad comms.
- Creative/UEFN experiences and new modes.
Clip signals: action visible immediately, stakes legible, short setup, decisive win/fail, replayable skill moment.
Player-count caveat: use official player-count sources only when available; YouTube views and search activity are not live concurrent player counts.

### GTA
Research buckets:
- GTA Online weekly updates, new missions/vehicles/events, community discoveries.
- Roleplay scenes, unexpected interactions, heists, escapes, stunts, funny failures.
- GTA V modded or challenge content where creator rights are clear.
Clip signals: recognizable scenario, conflict, escalating chaos, clean punchline or payoff.
Separate GTA V / GTA Online / GTA VI topics so the ranker does not mix different audience intents.

### Adjacent categories to test
Roblox, horror games, simulation/sandbox games, sports gaming, reaction/commentary, animation, satisfying builds, pets, and original storytime. Treat these as test categories; only expand when measured feedback supports it.

## 3. Scoring model roadmap

Do not rank only by total views. Compare videos within the same topic and age band.

Suggested feature groups:
1. Momentum: views per hour since publication, recent view growth if repeated snapshots are available.
2. Engagement: likes/views and comments/views; down-weight tiny denominators.
3. Recency: age in hours/days, with a gradual decay rather than an abrupt cutoff.
4. Format: duration and verified Shorts classification where available. Duration alone does not prove vertical format.
5. Hook/payoff editorial labels: human-reviewed 1–5 ratings for opening clarity, curiosity, pacing, payoff, and context independence.
6. Creator baseline: compare a video to that creator's own recent median when enough authorized metadata is available.
7. Outcome feedback: Good pick/Poor pick plus whether a clip was actually used and how it performed on the user's own channel.

Keep separate scores for "viral now" and "emerging potential." A smaller channel with unusually high views/hour can be promising even if total views are modest.

## 4. Evidence and platform metrics

For a user's own published Shorts, use YouTube Studio analytics such as views, likes, subscribers gained, shown in feed, and "viewed vs swiped away"; audience retention and watch time are useful for judging whether the hook and payoff worked. Compare like with like (same format and topic) and examine both successful and unsuccessful uploads.

For third-party discovery, YouTube Data API public statistics are imperfect proxies. They do not reveal full retention, viewed-vs-swiped-away, or reliable live player counts for unrelated games. Do not pretend otherwise.

## 5. Reddit and research compliance

Reddit's current Responsible Builder Policy says approval is required before accessing Reddit data through its API, and prohibits using Reddit data to train AI/ML models without express written approval from the relevant rightsholders. Do not scrape Reddit HTML or use anonymous API access as a workaround. If Reddit access is approved later, use OAuth, a truthful identifying User-Agent, respect rate limits, and honor deletion/retention requirements. For now, use Reddit as a topic label only and research trends through permitted public reporting, creator-authorized material, and original user submissions.

## 6. Reliability checklist

- Run one collector process only; use a lock file and recover stale locks after a crash.
- Append each record immediately; never hold the full dataset only in memory.
- Write progress profiles atomically and keep a timestamped log.
- Retry temporary network/server errors with backoff; stop on quota/authentication errors.
- Keep a conservative cap on YouTube search requests and reserve quota for dashboard use.
- Resume from the JSONL file and skip already-seen video/topic pairs.
- Keep API keys, OAuth credentials, tokens, and local datasets out of Git.
- Keep Termux battery optimization disabled for the app and acquire a wake lock for long runs; this reduces, but cannot eliminate, Android process termination.
- After a run, inspect counts by topic and check for duplicate IDs, missing stats, zero durations, and stale records.

## 7. Current implementation status

- The collector stores public metadata and a transparent heuristic score.
- It does not download videos, audio, Reddit posts, or comments.
- It is not yet a trained predictive model.
- The next genuine model-training step is to combine creator-authorized source footage, human hook/payoff labels, Good/Poor feedback, and the user's own Shorts outcome analytics, then validate on videos not used during fitting.
