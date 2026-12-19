# Creator Autopilot

**Roz ka use, kya apne aap theek hota hai, growth plan: [docs/RUNBOOK.md](docs/RUNBOOK.md)**

Cloud-only automation for a Hindi YouTube documentary channel and a personal Instagram, controlled from Telegram. Free plans only; nothing runs on a laptop.

## What it does
**YouTube** (`Sourav Mahadev`, series *Kahani Ka Saboot*)
- Mon–Wed: three suspense Shorts on story A, Wednesday evening a 10–15 minute film on it.
- Thu–Sat: the same for story B. Sunday: a separate 20–25 minute documentary.
- 21:00 the day before, a preview arrives on Telegram. Do nothing and it posts on time; **Rok do** stops it, **Abhi post** posts now. Sensitive topics (terror, Gaza, court cases…) wait for approval.
- `/banao <topic>` makes and posts on demand; `/banao long <topic> @kal 20:30` schedules.

**Instagram** (`sourav_mahadev`)
- Daily AI photo of you in a rotating theme (fashion, travel, bike, Thar, nature, trending) with caption, hashtags and a matching story; shayari reels.
- Approval required: preview at 21:00 for the 09:00 post. Reject → new version, up to three; then the bot asks what you want. Approving after 09:00 posts immediately.

**Always**
- Temporary videos and images are deleted from the cloud 24 hours after posting (never from YouTube or Instagram).
- AI never blocks on one provider: Gemini → Groq → OpenRouter → Cloudflare AI → optional Claude/GPT.
- Weekly audit of channel analytics and trends: learned writing rules feed next week's scripts; settings changes are suggested on Telegram for your approval.

## How it fits together
```
Telegram ⇄ Cloudflare Worker (bot, schedule, state, 24h media) ⇄ GitHub Actions (AI, voice, render, upload)
```
- `config/settings.json`: everything you might want to change.
- `worker/`: the bot and scheduler. Tests: `cd worker && node --test test/*.test.mjs`.
- `core/`: shared Python for cloud jobs (AI chain, media/voice/render, Telegram, Worker API). Tests: `python -m unittest discover tests`.
- `youtube/`, `instagram/`, `audit/`: production, publishing and the weekly audit.
- `.github/workflows/`: cloud jobs.

## Status
| Phase | Contents | State |
|---|---|---|
| 1 Foundation | Telegram bot, scheduler, AI chain, 24h media, setup guide | live, `/test` passes |
| 2 YouTube Shorts | research, suspense script, Kokoro voice, AI pictures, kinetic edit, sound design, Telegram preview, upload | samples made in the cloud; upload waits for `/connect youtube` |
| 3 Long films + audit | 10–15 and 20–25 minute films with chapters and thumbnail, weekly audit with learnings and token health | built; first long sample running |
| 4 Instagram | themed photo + caption + story, kinetic shayari reel, 3-try approval, Graph API posting | samples made; posting waits for the Instagram connection |
| 5 Extras | your face in photos, your cloned voice, competitor learning | waits for your reference photos and voice sample |

**Review mode** (`"review_mode": true` in settings) is on while samples are checked: nothing is posted without your ✅.

**Self-healing**: every AI and picture call has a deadline and falls through to the next free provider; a failed job is retried once automatically before you are told.

**Samples**: edit `samples/request.json` and push; each entry starts one production run whose preview arrives on Telegram.

Setup: see [SETUP.md](SETUP.md).
