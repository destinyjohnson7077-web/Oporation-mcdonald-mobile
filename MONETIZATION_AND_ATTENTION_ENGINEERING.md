# Operation McDonald: Monetization & Attention Engineering

This playbook defines how AI Scout should identify, produce, test, and improve short-form entertainment with a commercial objective. It is a research and decision framework, not a promise of views or revenue.

## Executive principle

Optimize for **qualified attention + original viewer value + rights clearance + monetization eligibility**, not raw views.

Every candidate must receive separate scores:
1. Audience potential (will the right audience stop and watch?)
2. Creative quality (does the edit deliver a satisfying experience?)
3. Monetization safety (is the finished work original, rights-cleared, advertiser-suitable, and platform-compliant?)
4. Business value (does it grow returning viewers, subscribers, audience trust, or a measurable conversion?)

A high audience score must never override a failed rights or policy gate.

## 1. YouTube monetization reality

### YPP access is not automatic
Current YouTube Help documentation distinguishes earlier access to some fan-funding/Shopping features from full advertising revenue sharing:
- Expanded YPP entry in eligible regions: 500 subscribers, 3 valid public uploads in 90 days, and either 3,000 valid public watch hours in 12 months or 3 million valid public Shorts views in 90 days.
- Ad-revenue sharing eligibility: 1,000 subscribers and either 4,000 valid public watch hours in 12 months or 10 million valid public Shorts views in 90 days.
- The channel must also satisfy monetization policies, country availability, account security requirements, and AdSense for YouTube setup.
- Shorts ad revenue requires acceptance of the Shorts Monetization Module. Eligible Shorts views before acceptance do not retroactively earn Shorts ad revenue.
- Revenue is not a fixed rate per million views. Shorts Feed ad revenue is pooled and allocated based on eligible engaged views and music licensing, with monetizing creators receiving 45% of their allocated amount.

Always re-check current thresholds in YouTube Studio > Earn and official YouTube Help before making business forecasts. Thresholds, definitions, and product availability can change.

## 2. Critical reused-content and originality gate

YouTube's monetization review considers the channel as a whole. Copyright permission and reused-content eligibility are separate tests. Permission alone does not guarantee monetization.

Do not publish as a monetization strategy:
- Unedited or lightly edited clips from other creators.
- Compilations from social platforms with little or no original contribution.
- Repeated uploads of content already published by other channels.
- Readings of articles, Reddit posts, news feeds, or other material the channel did not create.
- Template-driven videos that are mass-produced with minimal variation or substance.
- Non-verbal reactions with no meaningful commentary or transformation.

Potentially stronger original formats (still subject to review):
- Creator-authorized gameplay transformed with original analysis, narration, structure, or a distinctive challenge/story.
- Original commentary that explains why a moment matters, adds context, critique, or educational insight.
- Original story scripts submitted with permission or written in-house, paired with licensed/owned visuals.
- A recurring series with distinct episodes, original writing, editing decisions, and meaningful variation.
- Clearly transformative review, explanation, or critique where the creator's contribution is the main value.

AI must ask: "If the source clip disappeared, would our narration, analysis, story, or creative structure still provide meaningful value?" If no, flag it as high reused-content risk.

## 3. What a high-performing Short should contain

Use this as an editorial checklist, not a rigid formula. Do not force every video into the same template.

### Opening: first 0–2 seconds
- Start at the moment of action, tension, surprise, or the clearest premise.
- Show or say what is at stake without a long greeting or logo animation.
- Create a truthful curiosity gap: a question the video actually answers.
- Make the subject legible on a small phone screen.
- Avoid misleading hooks that promise something the clip never delivers.

### Development
- Remove dead air, repeated explanations, and irrelevant setup.
- Preserve enough context to understand why the moment matters.
- Escalate: add new information, a complication, a reaction, or visible progress.
- Keep captions synchronized, readable, accurately transcribed, and away from interface overlays.
- Use music and sound effects only when licensed/cleared and when they support rather than bury the content.

### Payoff and ending
- Deliver the promised reveal, joke, result, lesson, win/loss, or emotional resolution.
- End cleanly; use a loop only when it feels natural and does not confuse viewers.
- Invite a genuine discussion when appropriate; never use fake engagement, spam, or repetitive bait.
- Do not stretch a weak moment to hit an arbitrary duration.

### Technical quality
- Correct vertical framing (normally 9:16 for Shorts), subject kept in safe areas.
- Clear voice and game audio; no clipping or distracting background noise.
- High-resolution export with stable frame rate and no unintended black bars.
- Captions checked for names, slang, game terms, and punctuation.
- No watermarks from unrelated platforms or stolen branding.
- No accidental exposure of private information, account IDs, or personal data.

## 4. Category-specific creative playbooks

### Minecraft
Good editorial opportunities:
- Challenge with an understandable win condition.
- Hardcore near-failure or survival reversal.
- Build transformation with clear before/after.
- Redstone invention demonstrated, not merely described.
- Rare discovery or unexpected mechanic with verified context.
- Original creator commentary explaining strategy or mechanics.

Quality questions:
- Is the objective visible immediately?
- Can a new viewer understand the danger/rule?
- Does the build or challenge visibly progress?
- Is the payoff real and shown?

### Fortnite
Good editorial opportunities:
- Clutch or high-skill sequence with context (rank, stakes, remaining players).
- New update explained through actual gameplay evidence.
- Unusual tactic, item interaction, or map change.
- Funny squad interaction with understandable setup and punchline.
- Original analysis explaining why a play worked.

Quality questions:
- Is the action visible from the first frame?
- Are HUD and captions readable?
- Does the clip explain the stakes without a long intro?
- Is update information current and verified?

### GTA / GTA Online
Good editorial opportunities:
- Roleplay scene with a clear character conflict and payoff.
- Heist escape, stunt, or challenge with escalating stakes.
- Weekly update explained with original testing or commentary.
- Unexpected NPC or player interaction.
- Original challenge with a defined rule and result.

Quality questions:
- Does the viewer understand the scenario?
- Is the scene coherent without watching the full stream?
- Is the moment distinctive rather than generic chaos?
- Is violence, profanity, or other material likely to affect advertiser suitability?

### Reddit-style stories
Monetization risk is high when a channel simply reads posts, articles, or other people's stories over generic gameplay.
Prefer:
- Original stories written by the team.
- Submissions from storytellers who grant explicit commercial adaptation rights.
- Licensed stories with documented scope, term, platforms, editing rights, and attribution requirements.
- Original commentary, analysis, or dramatization that contributes substantial creative value.
Never assume a public post is free to reproduce. Do not scrape Reddit or use Reddit data to train AI/ML without the required approval and rightsholder permission. Public articles can inform topic research but must not be copied or read aloud without rights.

## 5. AI Scout scoring architecture

Maintain independent subscores on a 0–100 scale:

### A. Attention Potential (35% of creative score)
- First-frame clarity and hook strength.
- Curiosity gap and stakes.
- Emotional intensity or surprise.
- Novelty compared with recent posts in the same niche.
- Momentum adjusted for upload age and creator baseline.

### B. Retention Structure (30%)
- Time to first meaningful event.
- Dead-air ratio.
- Number of meaningful beat changes.
- Escalation and clarity.
- Payoff strength and whether the hook is fulfilled.
- Context required to understand the clip.

### C. Production Quality (15%)
- Audio clarity and loudness consistency.
- Caption accuracy and readability.
- Crop/framing and safe zones.
- Visual clarity and pacing.
- Export integrity.

### D. Audience Fit / Business Value (20%)
- Topic and channel consistency.
- Viewer satisfaction signals, returning viewers, subscribers gained.
- Meaningful comments and shares where available.
- Conversion to the next episode, long-form video, or relevant offer.
- Repeatability without making episodes interchangeable.

### Mandatory policy gates (not weighted)
- Source rights and documented license/permission.
- Originality / reused-content review.
- Advertiser suitability.
- Privacy and safety.
- Music and third-party asset clearance.
Any failed or unknown gate should block automatic publishing and label the candidate for review.

The existing discovery score in app.py is only metadata-based. It cannot evaluate hook, pacing, story payoff, audio, or originality until authorized source files are analyzed and editorial labels are collected. Do not present the heuristic score as a trained model.

## 6. Monetization paths and business model

Build a diversified business; do not rely on Shorts ad revenue alone.

1. Shorts ad revenue after YPP eligibility and acceptance of the Shorts module.
2. Long-form companion videos that deepen the same audience relationship and may support watch-page ads after eligibility.
3. Sponsorships with clear disclosure and brand-safe integration.
4. Affiliate links where the product genuinely fits the audience and disclosures are clear.
5. Fan funding features when eligible and appropriate.
6. Original products, memberships, or services only after audience demand is demonstrated.

Track revenue by source. Never forecast income from views alone. RPM varies by geography, audience, advertiser demand, content category, season, eligibility, and format.

## 7. Measurement and experimentation

For every published Short, store:
- Video ID, channel, topic/subtopic, series, upload time, duration.
- Hook type, opening frame, first spoken words, first meaningful event time.
- Editing pattern, caption style, audio/music source and license.
- Rights evidence reference (never store secrets in analytics).
- Views, engaged views, shown in feed, viewed vs swiped away, average view duration, average percentage viewed, retention curve where available.
- Likes, comments, shares, subscribers gained, returning viewers.
- Estimated revenue and RPM when monetization is enabled.
- Policy/copyright claims and monetization status.
- Human quality review and whether the episode met its promise.

Run controlled experiments:
- Change one major variable at a time (hook, length, caption density, pacing, payoff placement).
- Compare within the same niche, format, and similar upload windows.
- Use enough uploads to avoid overreacting to one viral outlier.
- Track median performance as well as top performers.
- Keep a holdout set; do not train and evaluate on the same examples.
- Record failures and policy rejections, not only successes.
- Stop formats that attract views but produce poor satisfaction, no returning audience, or unacceptable rights/policy risk.

## 8. Pre-publish go/no-go checklist

A video can move to publish review only when all are true:
- The footage/story is owned, licensed, or explicitly authorized for the intended commercial use.
- The license covers editing, monetization, distribution platforms, and any required attribution.
- The edit adds substantial original creative value.
- The first seconds clearly establish a truthful premise.
- The video delivers a satisfying payoff.
- Captions, audio, framing, and export have passed quality checks.
- Music, images, gameplay assets, and other third-party elements have been reviewed.
- Advertiser-suitability and platform policy checks have passed.
- No private data or deceptive engagement tactic is present.
- A human reviewer approves the final export.

## 9. Sources to verify before operating

Use official, current sources as the policy authority:
- YouTube Partner Program overview and eligibility: https://support.google.com/youtube/answer/72851
- Expanded YPP overview: https://support.google.com/youtube/answer/13429240
- YouTube channel monetization policies: https://support.google.com/youtube/answer/1311392
- Shorts monetization policies: https://support.google.com/youtube/answer/12504220
- Advertiser-friendly content guidelines: https://support.google.com/youtube/answer/6162278
- YouTube Analytics help: https://support.google.com/youtube/topic/9257896

Policies and thresholds change. Confirm the current status in YouTube Studio > Earn and the linked official help pages before making financial plans.

## 10. Current product gaps and next build steps

Current Mobile Edition has public metadata discovery, a simple heuristic score, local Good/Poor feedback, a Clip Pool, and local authorized-file clipping. It does not yet have speech transcription, scene/audio analysis, a trained model, YouTube Studio analytics ingestion, rights-document management, or a monetization preflight.

Recommended implementation order:
1. Add a structured rights/license record and a hard publish gate.
2. Add a creator-owned analytics import/export workflow for the user's own channel.
3. Add an authorized-media analysis pipeline: speech-to-text, scene changes, silence/dead-air, audio quality, and candidate moment detection.
4. Add human editorial labels for hook, stakes, escalation, payoff, and originality.
5. Add a pre-publish checklist and quality score that is separate from the attention score.
6. Train and validate a model only after sufficient labeled examples exist; keep a holdout set and compare model performance against the baseline.
7. Add revenue and subscriber outcome tracking to optimize for sustainable audience growth, not just short-term views.
