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

While `"review_mode": true` is set in `config/settings.json` (the testing phase), every video and post waits for your ✅ in Telegram. Set it to `false` when you are happy with the samples: then YouTube posts on time unless you press ⏹️, and Instagram still waits for approval.

## 9. Connect YouTube (one time)
1. console.cloud.google.com → choose (or create) a project → APIs & Services → Library → enable **YouTube Data API v3** and **YouTube Analytics API**.
2. APIs & Services → OAuth consent screen → External → app name "Creator Autopilot" → add your Gmail as a test user → then press **Publish app** (Production). In Testing status Google expires the login every 7 days; in Production it keeps working. Google shows an "unverified app" warning to you only; choose Advanced → continue.
3. Credentials → Create credentials → OAuth client ID → **Web application** → Authorised redirect URI: `<WORKER_URL>/oauth/google` (for this setup: `https://creator-autopilot.sourav-yadav-9803.workers.dev/oauth/google`).
4. Put the client ID and secret into GitHub secrets `YT_CLIENT_ID` and `YT_CLIENT_SECRET`, then run **Deploy Cloudflare Worker** once.
5. Send `/connect youtube` to the bot, open the link, pick the channel. The bot confirms with the channel name.

## 12. Web search for sources (free, needed for fact-checked videos)
Every video is written only from sources it can show in the description; with no sources it stops instead of guessing.
1. app.tavily.com → sign up with Google (free plan: 1000 searches a month, no card).
2. Copy the API key → GitHub secret `TAVILY_API_KEY`.
You can also give sources yourself: `/banao <topic> <link1> <link2>`.

## Changing behaviour
Edit `config/settings.json` (posting times, weekly plan, Instagram themes, topic list, AI model order) and push. The Worker redeploys itself.

## 10. Connect Instagram (one time)
1. In the Instagram app: Settings → Account type and tools → switch to **Creator** (or Business). Link it to a Facebook Page (create a simple Page if you have none).
2. developers.facebook.com → My Apps → Create app → type **Business** → add the product **Instagram Graph API** (and Facebook Login).
3. Graph API Explorer → choose the app → User token with permissions `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `business_management` → Generate.
4. Access Token Debugger → **Extend access token** (60-day user token). Then call `me/accounts` in the Explorer with that token: the Page's `access_token` shown there does **not expire**. Put it in GitHub secret `IG_ACCESS_TOKEN`.
5. In the Explorer call `<page id>?fields=instagram_business_account` → the id is secret `IG_USER_ID`.
6. Add your YouTube channel link to the Instagram bio by hand.

## 11. Your face for Instagram photos (optional, later)
Send 15–20 clear photos of your face to the bot (different angles and light). They are kept private and only used to build a face reference; they are never posted.
