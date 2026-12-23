// Chat brain: the owner writes normal Hinglish, the bot works out what to do.
// Several free AI providers in order; when one is down or out of quota the next one answers.
// The model only proposes actions from a fixed list; anything that changes the schedule asks first.

const DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];

export const ACTIONS = `Allowed actions (JSON objects in "actions"):
{"do":"make","platform":"youtube|instagram","kind":"short|long|documentary|photo|reel","topic":"...","when":"HH:MM tomorrow or empty for now"}
{"do":"topic","topic":"...","story":"A|B|C|any"}  -- queue a topic for the regular schedule
{"do":"remember","note":"..."}  -- a lasting wish about style, content, voice, timing, things to avoid
{"do":"forget","index":N}  -- remove remembered wish number N (1-based)
{"do":"set_time","platform":"youtube|instagram","day":"mon..sun or all","kind":"short|long|documentary|photo","time":"HH:MM"}
{"do":"autopilot","on":true|false}
{"do":"status"}
{"do":"suggest"}  -- owner asks what to do next, best timings, ideas
{"do":"approve","job":"id"} {"do":"stop","job":"id"}
Use no action for plain conversation.`;

export function systemPrompt(context) {
  return `You are the assistant inside Sourav's Telegram bot "Creator Autopilot". Sourav runs the YouTube channel `
    + `"Sourav Mahadev" (Hindi cinematic suspense/history documentaries, series "Kahani Ka Saboot") and Instagram `
    + `@sourav_mahadev (his own photos and shayari reels). Everything runs free in the cloud and he approves before posting.\n`
    + `Reply in short, warm Hinglish (Roman Hindi), at most 10 lines. Keep track of what was being discussed and carry it on; when he starts something new, follow him. `
    + `He also runs a website and SEO service project; the project notes below say where everything stands. You cannot build, send mail or edit files from here: say so plainly instead of claiming it is being done. Never invent results or numbers; if you do not know, say so.\n`
    + `Facts rule: videos only use facts from sources; never promise otherwise.\n`
    + `${ACTIONS}\n\nCurrent state:\n${context}\n\n`
    + `Return only JSON: {"reply":"...","actions":[...]}`;
}

function parseJson(text) {
  const match = String(text || '').match(/\{[\s\S]*\}/);
  if (!match) return null;
  try {
    return JSON.parse(match[0]);
  } catch {
    return null;
  }
}

async function gemini(env, system, messages) {
  // Spare keys (GEMINI_API_KEY_2) take over when the first key's free quota is spent.
  const keys = [env.GEMINI_API_KEY, env.GEMINI_API_KEY_2].filter(Boolean);
  if (!keys.length) throw new Error('no key');
  for (const key of keys) {
    for (const model of ['gemini-flash-latest', 'gemini-flash-lite-latest']) {
      const response = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
        method: 'POST', headers: {'Content-Type': 'application/json', 'x-goog-api-key': key},
        body: JSON.stringify({systemInstruction: {parts: [{text: system}]},
          contents: messages.map(m => ({role: m.role === 'assistant' ? 'model' : 'user', parts: [{text: m.content}]})),
          generationConfig: {responseMimeType: 'application/json', temperature: 0.4}}),
      });
      if (!response.ok) continue;
      const body = await response.json();
      const text = body.candidates?.[0]?.content?.parts?.map(p => p.text).join('');
      if (text) return text;
    }
  }
  throw new Error('gemini unavailable');
}

async function openaiStyle(url, key, models, system, messages) {
  if (!key) throw new Error('no key');
  for (const model of models) {
    const response = await fetch(url, {
      method: 'POST', headers: {'Content-Type': 'application/json', Authorization: `Bearer ${key}`},
      body: JSON.stringify({model, temperature: 0.4, response_format: {type: 'json_object'},
        messages: [{role: 'system', content: system}, ...messages]}),
    });
    if (!response.ok) continue;
    const text = (await response.json()).choices?.[0]?.message?.content;
    if (text) return text;
  }
  throw new Error('unavailable');
}

async function workersAi(env, system, messages) {
  if (!env.AI) throw new Error('no binding');
  for (const model of ['@cf/meta/llama-3.3-70b-instruct-fp8-fast', '@cf/meta/llama-3.1-8b-instruct']) {
    try {
      const result = await env.AI.run(model, {messages: [{role: 'system', content: system}, ...messages], max_tokens: 900});
      const text = typeof result?.response === 'string' ? result.response : JSON.stringify(result?.response || '');
      if (text) return text;
    } catch {
      // next model
    }
  }
  throw new Error('workers ai unavailable');
}

export const PROVIDERS = [
  ['gemini', gemini],
  ['groq', (env, s, m) => openaiStyle('https://api.groq.com/openai/v1/chat/completions', env.GROQ_API_KEY,
    ['openai/gpt-oss-120b', 'qwen/qwen3.8-27b'], s, m)],
  ['openrouter', (env, s, m) => openaiStyle('https://openrouter.ai/api/v1/chat/completions', env.OPENROUTER_API_KEY,
    ['nvidia/nemotron-3-ultra-550b-a55b:free', 'google/gemma-4-31b-it:free'], s, m)],
  ['workers-ai', workersAi],
];

// Ask the providers in order; the first answer that is valid JSON with a reply wins.
export async function think(env, system, messages, providers = PROVIDERS) {
  const failures = [];
  for (const [name, call] of providers) {
    try {
      const answer = parseJson(await call(env, system, messages));
      if (answer && typeof answer.reply === 'string') {
        return {...answer, actions: Array.isArray(answer.actions) ? answer.actions : [], provider: name};
      }
      failures.push(`${name}: bad answer`);
    } catch (error) {
      failures.push(`${name}: ${String(error.message || error).slice(0, 60)}`);
    }
  }
  return {reply: 'Abhi koi AI jawab nahi de pa raha (sab ka free kota ya network). Thodi der mein dobara likho, '
    + 'ya /help ke commands use karo.', actions: [], provider: 'none', failures};
}

// Keep only actions we understand, with clean values; the rest are dropped.
export function cleanActions(actions) {
  const out = [];
  for (const action of actions || []) {
    const kind = String(action?.do || '');
    if (kind === 'make') {
      const platform = action.platform === 'instagram' ? 'instagram' : 'youtube';
      const kinds = platform === 'youtube' ? ['short', 'long', 'documentary'] : ['photo', 'reel'];
      const topic = String(action.topic || '').trim().slice(0, 300);
      if (topic.length >= 3 || platform === 'instagram') {
        out.push({do: 'make', platform, kind: kinds.includes(action.kind) ? action.kind : kinds[0], topic,
          when: /^([01]?\d|2[0-3]):[0-5]\d$/.test(action.when || '') ? action.when : ''});
      }
    } else if (kind === 'topic' && String(action.topic || '').trim().length >= 3) {
      out.push({do: 'topic', topic: String(action.topic).trim().slice(0, 200),
        story: ['A', 'B', 'C'].includes(action.story) ? action.story : 'any'});
    } else if (kind === 'remember' && String(action.note || '').trim().length >= 3) {
      out.push({do: 'remember', note: String(action.note).trim().slice(0, 300)});
    } else if (kind === 'forget' && Number.isInteger(Number(action.index))) {
      out.push({do: 'forget', index: Number(action.index)});
    } else if (kind === 'set_time' && /^([01]?\d|2[0-3]):[0-5]\d$/.test(action.time || '')) {
      out.push({do: 'set_time', platform: action.platform === 'instagram' ? 'instagram' : 'youtube',
        day: DAYS.includes(action.day) ? action.day : 'all',
        kind: ['short', 'long', 'documentary', 'photo'].includes(action.kind) ? action.kind : 'short',
        time: action.time.padStart(5, '0')});
    } else if (kind === 'autopilot' && typeof action.on === 'boolean') {
      out.push({do: 'autopilot', on: action.on});
    } else if (['status', 'suggest'].includes(kind)) {
      out.push({do: kind});
    } else if (['approve', 'stop'].includes(kind) && /^[\w-]{3,80}$/.test(action.job || '')) {
      out.push({do: kind, job: action.job});
    }
  }
  return out.slice(0, 4);
}

// Apply a confirmed time change to the overrides object (a partial copy of settings).
export function applyTime(overrides, settings, change) {
  const next = structuredClone(overrides || {});
  if (change.platform === 'instagram') {
    next.instagram = {...(next.instagram || {}), post_time: change.time};
    return next;
  }
  const week = structuredClone(next.youtube?.week || settings.youtube.week);
  for (const day of change.day === 'all' ? DAYS : [change.day]) {
    for (const slot of week[day] || []) if (slot.kind === change.kind) slot.time = change.time;
  }
  next.youtube = {...(next.youtube || {}), week};
  return next;
}

// settings.json with the owner's approved changes on top.
export function merged(settings, overrides) {
  const out = structuredClone(settings);
  for (const [section, values] of Object.entries(overrides || {})) {
    if (out[section] && typeof values === 'object') Object.assign(out[section], values);
  }
  return out;
}
