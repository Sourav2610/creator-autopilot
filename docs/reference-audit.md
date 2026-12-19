# Reference audit: D:\Reference (9 videos, ~5.5 hours)

How it was measured:
- **Cuts and shot length:** three 2-minute windows from every video (start, 45%, 80%), using scene-change detection.
- **Visuals:** a frame every second for the first 3 minutes of the Sumitra video, plus 30-second windows of Flydubai, Ghazi, the Israeli Spy video and Sumitra at 10:00; frames at 6 per second to check motion.
- **Sound:** loudness 10 times a second for the first 4 minutes of Sumitra and for 2 minutes in the middle of Flydubai and Ghazi.

## 1. Pace

| Video | Minutes | Shots measured | Median shot | Average shot | Shots under 2 s |
|---|---|---|---|---|---|
| Flydubai Hijack | 27 | 79 | 2.9 s | 4.5 s | 41% |
| Khamenei | 31 | 57 | 4.0 s | 6.3 s | 32% |
| Gaza | 47 | 84 | 2.0 s | 4.3 s | 45% |
| Israeli Spy | 40 | 69 | 3.2 s | 5.2 s | 35% |
| Jantar Mantar | 24 | 85 | 3.5 s | 4.2 s | 39% |
| SSC Exams | 55 | 67 | 1.6 s | 5.4 s | 51% |
| Epstein Files | 33 | 111 | 0.9 s | 3.2 s | 61% |
| Sumitra | 27 | 87 | 3.1 s | 4.1 s | 40% |
| Ghazi Attack | 42 | 67 | 3.6 s | 5.4 s | 34% |

**Their pace:** the picture changes about every 3 seconds, and 4 shots in 10 are under 2 seconds.

**Our current videos:** one still per beat, held 6–15 seconds. That is 3–4 times slower. This is the main reason our videos feel "normal".

## 2. What is on screen (in order of screen time)

1. **Presenter on camera.** About 35–45% of the time, always in the same warm lamp-lit set. Every 10–20 seconds the edit cuts back to him, and he carries the emotion.
2. **AI scenes that move.** The pictures are not stills; they are short AI video clips of 2–4 seconds. A pot falls and shatters, water splashes, a woman raises her arms, a crowd walks. Motion blur, shallow depth of field, photoreal style.
3. **Mood grades that change by scene:** black and white for the past, red tint for horror or anger, cold blue for grief, magenta duotone for "news" sections. Glowing red eyes and close-ups of teeth for shock.
4. **Source cards on screen.** A screenshot of the real article (Times of Israel, CBS, ThePrint, podscripts…) with the key sentence highlighted in purple or yellow and "SOURCE: www.site.com" on top. This appears every time a fact is claimed.
5. **Animated maps:** countries filled in colour, dotted travel routes, circular photo pins, place names.
6. **Character cut-outs.** A person is lifted out of the picture with a glowing rim outline and placed over another background. Name tags (AMIN, SA'ADIA), arrows pointing at people, comic speech bubbles ("She is no More").
7. **Timelines:** a year slider (JAN 1961).
8. **Transitions:** white flash, dip to black, smoke or ink wipe, glitch, whip and zoom blur, light leaks, film burn.
9. **Structure:**
   - Opens with a "COMING UP NEXT" teaser montage of the biggest moments.
   - Then a "Based on true story" title card, then the story.
   - Lower-third pop-ups (subscribe, WhatsApp, Facebook).

## 3. Sound

| Part | What the numbers show | Meaning |
|---|---|---|
| Cold open (0–60 s) | Loud (−13 dB) and never quiet (lowest −21 dB); deep low end (about 25 dB more bass than the story part) | A trailer-style score: deep booms, drones and hits under every line |
| Story sections | Voice at about −21 dB; pauses never drop below about −33 dB | A music bed runs under the voice the whole time and ducks while he speaks |
| Sound effects | A sharp hit every 5.7–8.6 s (Sumitra 28 hits in 4 min, Flydubai 19 in 2 min, Ghazi 21 in 2 min); bass booms in clusters on reveals | Many different sounds (impact, whoosh, riser, boom, glitch, heartbeat) placed on cuts and reveals |
| Silence | One deliberate near-silence (60–70 s in Sumitra) before the story starts | A "breath" for drama |

**Ours today:** one synthesised pad and the same few effects repeating, with no score under the voice.

## 4. What we can do for free, and what we cannot

| Element | Free and automatic? | How |
|---|---|---|
| Faster cuts (about 3 s) | Yes | 2–3 shots per sentence: wide, close crop, detail crop of the same picture, plus new pictures |
| "Moving" pictures | Partly | True AI video (Kling, Veo, Runway) is paid; the free tiers are a few clips a day. Free route: 2.5D parallax. A depth model on the GitHub runner splits the picture into layers and the camera moves through them, with dust, embers, fog, rain and light leaks on top. It looks alive, but people do not walk or move their arms |
| Mood grades, flashes, glitch, ink and smoke wipes, light leaks | Yes | FFmpeg |
| Source cards with the real article | Yes | A headless browser takes a screenshot of the source page, highlights the sentence the fact came from, and adds "SOURCE: site". This also covers your "proof" rule |
| Animated maps and routes | Yes | Natural Earth maps (public domain) with an animated fill, route and pins |
| Cut-outs with glow, name tags, arrows, speech bubbles | Yes | Background removal on the runner, then drawn graphics |
| Timeline slider, "COMING UP NEXT" teaser, title card | Yes | Built from the film's own best shots |
| Presenter | Not you on camera (that needs recording). Options: (a) a 2D/3D cartoon "Sourav" narrator that talks in sync with the voice level (a VTuber-style puppet, free); (b) you record a few generic clips once and we reuse them; (c) no presenter, more graphics |
| Score under the voice, with ducking | Yes | Licence-safe music: CC0 tracks from Freesound (free API key) kept in the repo, chosen by mood and lowered under the voice |
| Varied sound effects (30–60 different ones) | Yes | A CC0 library from Freesound, never the same sound twice in a row, placed on cuts and reveals |

## 5. Style choice: realistic or cartoon

- **Realistic cinematic (like the reference).** Photoreal AI frames. It is hard to keep one person looking the same in every frame (free models change faces). Disguised with silhouettes, backs, crowds, hands and objects, as the reference does too.
- **2D graphic novel / comic.** Ink lines and flat dramatic colours. Character changes are less noticeable, it looks stylish and different, and parallax suits it very well.
- **3D animated (Pixar-like).** Very appealing, but face consistency is again difficult, and it suits serious topics (terror, hijacks) less well.

## 6. Free limit to keep in mind

The Cloudflare Workers AI free plan makes about 150–170 FLUX pictures a day. A 10–15 minute film at one new picture every 3 seconds needs about 250. So each picture is used 2–3 times (wide, close and detail crops, different moves), and maps, source cards and cut-outs fill the rest, as in the reference.
