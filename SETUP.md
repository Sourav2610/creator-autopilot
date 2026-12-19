# Setup (one time, about 30 minutes)

Everything runs in the cloud: GitHub Actions does the heavy work, a Cloudflare Worker is the Telegram bot, scheduler and temporary file store. Nothing runs on your laptop after setup. All services below have free plans; no card is needed.

## 1. Copy the repository
Fork or "Use this template" on GitHub. Keep the repository **public**: public repositories get unlimited free Actions minutes. Secrets stay private either way.

## 2. Create free keys
| Secret name | Where |
|---|---|
| `GEMINI_API_KEY` | aistudio.google.com → Get API key |
| `GROQ_API_KEY` | console.groq.com → API Keys |
| `OPENROUTER_API_KEY` | openrouter.ai → Keys |
| `HF_TOKEN` | huggingface.co → Settings → Access Tokens (read) |
| `PEXELS_API_KEY` | pexels.com/api |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` | optional, only if you ever want paid fallbacks |

Any key you leave out is simply skipped; the AI chain uses whichever keys exist.

## 3. Telegram
1. In Telegram, open @BotFather → `/newbot` (or reuse a bot) → copy the token → secret `TELEGRAM_BOT_TOKEN`.
2. Message @userinfobot → copy your numeric id → secret `TELEGRAM_OWNER_ID`. Only this id can control the bot.
3. Make up two long random strings (letters and digits, 32+ characters) → secrets `TELEGRAM_WEBHOOK_SECRET` and `WORKER_SECRET`.

## 4. Cloudflare
1. dash.cloudflare.com → Storage & databases → Workers KV → Create namespace `creator-autopilot` → copy its id → secret `KV_NAMESPACE_ID`.
2. My Profile → API Tokens → Create token → template **Edit Cloudflare Workers**; also add permission *Account → Workers AI → Read* → secret `CLOUDFLARE_API_TOKEN`. Use the same value for `CLOUDFLARE_AI_TOKEN`.
3. Account ID (right side of the dashboard home) → secret `CLOUDFLARE_ACCOUNT_ID`.

## 5. GitHub dispatch token
github.com → Settings → Developer settings → Fine-grained tokens → Generate. Repository access: only this repository. Permissions: **Actions: Read and write**. Choose the longest expiry offered → secret `DISPATCH_TOKEN`. The weekly health check warns on Telegram two weeks before it expires.

## 6. Deploy
Actions → **Deploy Cloudflare Worker** → Run workflow. It deploys the bot, connects Telegram and shows the Worker address (`https://creator-autopilot.<you>.workers.dev`) in the run summary. Add that address as repository **variable** `WORKER_URL` (Settings → Secrets and variables → Actions → Variables) so cloud jobs can report back.

## 7. Test
Send `/start` to your bot, then `/test`. Within about a minute the bot replies "Test pass" with a line written by the AI chain. That proves Telegram → Worker → GitHub → AI → Worker → Telegram.

## 8. Switch on
`/autopilot on` starts the daily schedule from `config/settings.json`. `/autopilot off` pauses it.

## Changing behaviour
Edit `config/settings.json` (posting times, weekly plan, Instagram themes, topic list, AI model order) and push. The Worker redeploys itself.
