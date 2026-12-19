# Runbook: system kaise chalta hai aur aapko kab kya karna hai

Ye page is liye hai ki setup ke baad kisi se chat ki zaroorat na pade. Sab kuch Telegram bot se chalta hai.

## Roz ka kaam (aapki taraf se)

| Kab | Kya aata hai | Aap kya karo |
|---|---|---|
| Raat 9 baje | Kal ke YouTube/Instagram items ke preview + card | Video dekho. **Approve**, **Dobara banao** ya **Roko** dabao |
| Kabhi bhi | "🩺 fix taiyaar" card | **Haan, lagao** dabao (saare tests pass ho chuke hote hain) |
| Kabhi bhi | "⚠️ ... token / login" | Message mein likha step karo (SETUP.md ka wahi step) |
| Sunday raat | 📊 Weekly audit: numbers, 4000-ghante progress, sujhav, policy update | Sujhav pasand aaye to bot ko likh do "haan ye laga do" |

Test/review mode (`review_mode: true`) mein **har** post aapke approve ke baad hi jaata hai. "Live" karne ke liye
`config/settings.json` mein `review_mode` false aur Telegram mein `/autopilot on`.

## Bot se baat karna

Commands yaad rakhne ki zaroorat nahi. Normal Hinglish mein likho:

- "kal Bermuda triangle pe ek Short banao" → video banna shuru
- "next week Kargil war ki kahani lo" → topic line mein
- "videos mein suspense music thoda kam rakho" → hamesha ke liye yaad (sab scripts padhte hain); `/yaad` se list
- "Insta post 10 baje kar do" → time badalne se pehle **Haan/Nahi** poochhega
- "is hafte kya karna chahiye?" → sujhav

**App** button (chat ke neeche menu mein, ya `/app`): Approve list (video ke saath), 7 din ka plan, sujhav, topic line,
yaad rakhi baatein, autopilot aur post time.

## Kuch atak jaaye to apne aap kya hota hai

| Problem | Apne aap kya hota hai |
|---|---|
| Ek AI band / kota khatam | Agla AI: Gemini → GitHub Models → Groq → Cerebras → Mistral → OpenRouter → Cloudflare |
| Saare AI ka kota khatam | Job 2 ghante baad khud dobara (6 baar tak) |
| Chhoti galti (ank, shabd ginti) | Code khud theek karta hai, AI ko dobara nahi poochta |
| Job do baar fail | 🩺 Bug doctor log padhta hai → fix → saare tests → aapko ek tap |
| Model ka naam badal gaya | Provider se naye model ki list khud le leta hai |
| Policy badli | Sunday audit page padhta hai, niyam update, aapko batata hai |
| Token expire hone wala | Audit 3 hafte pehle batata hai |

## Growth ka hisaab (YouTube Partner Program)

Paise ke liye YouTube chahta hai: **1,000 subscribers** aur pichhle 12 mahine mein **4,000 public watch hours**
(ya 90 din mein 1 crore Shorts views). Hamari strategy:

- Long video (Budh, Shani 10-15 min) aur Sunday documentary (20-25 min) **watch hours** laate hain.
  Chapters, playlist ("Kahani Ka Saboot") aur har Short ke ant mein full video ka time inhe badhate hain.
- Shorts (har hafte 6) **subscribers** laate hain aur full video ki taraf bhejte hain.
- Har video ka title/tags YouTube autocomplete ke asli search shabdon se banta hai; thumbnail pe aapka chehra + 3-4
  bade shabd.
- Audit har hafte batata hai: subscribers X/1000, watch hours Y/4000, kaunsa din sabse achha.

Income shuru hone ke baad paid upgrade jo sabse zyada farq laayega: asli AI video clips (Kling/Veo/Runway), paid
Gemini/Claude kota, ElevenLabs voice clone, Cloudflare Workers Paid ($5/mahina, zyada images).

## Free kota (abhi)

| Cheez | Roz ki limit (lagbhag) |
|---|---|
| Cloudflare Workers AI (images + backup AI) | 10,000 neurons, ~150 images |
| Gemini free | model ke hisaab se, raat ~1:30 baje IST reset |
| GitHub Models | 50-150 requests/model |
| GitHub Actions (public repo) | unlimited minutes |
| Tavily search | 1,000/mahina |

## Aapke karne wale ek-baar ke kaam (SETUP.md)

1. `/connect youtube` (Google Cloud mein OAuth app **In production** rakhna, warna login har 7 din mein expire hota hai)
2. `TAVILY_API_KEY` secret (step 12)
3. Instagram: `IG_USER_ID`, `IG_ACCESS_TOKEN` (Meta developer app)
4. Optional free backups: `CEREBRAS_API_KEY` (cloud.cerebras.ai), `MISTRAL_API_KEY` (console.mistral.ai)
5. Bot ko: 15-20 face photos (file ki tarah), 2 voice notes, apne clips, aur shayari reference profiles ke links
