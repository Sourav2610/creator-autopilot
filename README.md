# Creator Autopilot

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
- Weekly audit of channel analytics and competitors, with automatic small tweaks and suggestions on Telegram.

## How it fits together
```
Telegram ⇄ Cloudflare Worker (bot, schedule, state, 24h media) ⇄ GitHub Actions (AI, voice, render, upload)
```
- `config/settings.json`: everything you might want to change.
- `worker/`: the bot and scheduler. Tests: `cd worker && node --test test/*.test.mjs`.
- `core/`: shared Python for cloud jobs (AI chain, reporting back to the Worker). Tests: `python -m unittest discover tests`.
- `.github/workflows/`: cloud jobs.

## Status
| Phase | Contents | State |
|---|---|---|
| 1 Foundation | Telegram bot, scheduler, AI chain, 24h media, setup guide | built, local tests pass |
| 2 YouTube Shorts | suspense script, voice, motion graphics, upload, publish | next |
| 3 Long films | 10–15 and 20–25 minute documentaries, weekly audit | |
| 4 Instagram | AI photo of you, story, shayari reel, 3-try approval | |
| 5 Extras | voice clone, thumbnails, competitor learning, self-fix suggestions | |

Setup: see [SETUP.md](SETUP.md).
