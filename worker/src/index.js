// Creator Autopilot brain: Telegram bot, job state, calendar and GitHub job dispatch.
import settings from '../../config/settings.json' with {type: 'json'};
import filmDates from '../../films/schedule.json' with {type: 'json'};
import {addDays, instagramSlots, isSensitive, isTickHour, localParts, localToUtc, parseMake, youtubeSlots} from './schedule.js';
import {privacyOf, setPrivacy, youtubeWorks} from './youtube.js';
import {applyTime, cleanActions, merged, systemPrompt, think} from './brain.js';
import {appApi, APP_HTML} from './app.js';

const WORKFLOWS = {
  test: 'hello.yml',
  youtube: 'youtube.yml',
  instagram: 'instagram.yml',
  publish: 'publish.yml',
  audit: 'audit.yml',
  doctor: 'doctor.yml',
  cleanup: 'cleanup.yml',
  seo: 'seo.yml',
};
const DAY = 86_400;
const QUOTA = /429|quota|RESOURCE_EXHAUSTED|rate.?limit|Every AI provider failed|daily free allocation|neurons/i;

// ---------- public pages (Google OAuth consent screen needs a home page, privacy policy and terms) ----------
const page = (title, body) => `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>${title}</title>
<style>body{font:16px/1.6 system-ui,sans-serif;max-width:720px;margin:40px auto;padding:0 16px;color:#222}</style>
</head><body><h1>${title}</h1>${body}<p><a href="/">Home</a> · <a href="/privacy">Privacy</a> · <a href="/terms">Terms</a></p></body></html>`;
const PAGES = {
  '/': page('Creator Autopilot', '<p>Creator Autopilot is a private tool that the owner of the YouTube channel '
    + '"Sourav Mahadev" uses to prepare, review and publish his own videos and posts. It is not offered to other users.</p>'),
  '/privacy': page('Privacy policy', '<p>Creator Autopilot is used only by its owner for his own YouTube channel and '
    + 'Instagram account.</p><ul><li>With the owner\'s permission it uses Google sign-in to upload videos to his own '
    + 'channel, manage its playlists and read its analytics.</li><li>The access token is stored encrypted at rest in '
    + 'Cloudflare and is used for nothing else. No data is sold or shared with third parties.</li>'
    + '<li>Temporary media files are deleted automatically within 72 hours.</li>'
    + '<li>Access can be removed at any time at https://myaccount.google.com/permissions.</li></ul>'
    + '<p>Use of information received from Google APIs adheres to the Google API Services User Data Policy, '
    + 'including the Limited Use requirements.</p>'),
  '/terms': page('Terms of service', '<p>Creator Autopilot is a personal tool operated by its owner for his own '
    + 'accounts. It is provided as is, without any warranty. Content published through it follows the YouTube '
    + 'Terms of Service and Community Guidelines.</p>'),
};

// ---------- helpers ----------
const json = (body, status = 200) => new Response(JSON.stringify(body), {status, headers: {'Content-Type': 'application/json'}});

function same(a, b) {
  const encode = value => new TextEncoder().encode(value || '');
  return a && b && a.length === b.length && crypto.subtle.timingSafeEqual(encode(a), encode(b));
}

async function tg(env, method, body) {
  const response = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
  });
  const reply = await response.json().catch(() => ({}));
  if (!reply.ok) console.error(`Telegram ${method} failed: ${reply.description || response.status}`);
  return reply.result;
}

const say = (env, text, buttons) => tg(env, 'sendMessage', {
  chat_id: Number(env.TELEGRAM_OWNER_ID), text, disable_web_page_preview: true,
  ...(buttons ? {reply_markup: {inline_keyboard: buttons}} : {}),
});

// settings.json plus the changes the owner approved from chat or the app.
async function cfg(env) {
  return merged(settings, await env.STATE.get('memory:overrides', 'json'));
}

async function listOf(env, key) {
  return (await env.STATE.get(key, 'json')) || [];
}

async function recentJobs(env, limit = 8) {
  const list = await env.STATE.list({prefix: 'job:', limit: 200});
  return (await Promise.all(list.keys.map(key => env.STATE.get(key.name, 'json')))).filter(Boolean)
    .sort((a, b) => (b.updated || '').localeCompare(a.updated || '')).slice(0, limit);
}

async function runtime(env) {
  const stored = await env.STATE.get('runtime', 'json');
  return {autopilot: settings.autopilot, paused: false, ...(stored || {})};
}

async function getJob(env, id) {
  return env.STATE.get(`job:${id}`, 'json');
}

async function putJob(env, job) {
  job.updated = new Date().toISOString();
  await env.STATE.put(`job:${job.id}`, JSON.stringify(job), {expirationTtl: 30 * DAY});
  return job;
}

// ---------- GitHub ----------
function base64url(bytes) {
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

async function githubToken(env) {
  if (!env.GITHUB_APP_PRIVATE_KEY) return env.GITHUB_TOKEN?.trim();
  const pem = env.GITHUB_APP_PRIVATE_KEY.trim();
  const data = Uint8Array.from(atob(pem.replace(/-----[^-]+-----|\s/g, '')), char => char.charCodeAt(0));
  const key = await crypto.subtle.importKey('pkcs8', data, {name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256'}, false, ['sign']);
  const encoder = new TextEncoder();
  const encode = value => base64url(encoder.encode(JSON.stringify(value)));
  const now = Math.floor(Date.now() / 1000);
  const input = `${encode({alg: 'RS256', typ: 'JWT'})}.${encode({iat: now - 60, exp: now + 540, iss: env.GITHUB_APP_CLIENT_ID})}`;
  const signature = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', key, encoder.encode(input));
  const response = await fetch(`https://api.github.com/app/installations/${env.GITHUB_APP_INSTALLATION_ID}/access_tokens`, {
    method: 'POST',
    headers: {Accept: 'application/vnd.github+json', 'User-Agent': 'creator-autopilot',
      Authorization: `Bearer ${input}.${base64url(new Uint8Array(signature))}`},
  });
  if (!response.ok) throw new Error(`GitHub App token failed (${response.status}).`);
  return (await response.json()).token;
}

async function dispatch(env, workflow, job, inputs = {}) {
  const token = await githubToken(env);
  if (!token) throw new Error('No GitHub token configured.');
  const response = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/${workflow}/dispatches`, {
    method: 'POST',
    headers: {Accept: 'application/vnd.github+json', 'User-Agent': 'creator-autopilot', Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json'},
    body: JSON.stringify({ref: 'main', inputs: {job: job.id, payload: JSON.stringify(job), ...inputs}}),
  });
  if (!response.ok) throw new Error(`Dispatch of ${workflow} failed (${response.status}).`);
}

async function startJob(env, job, workflow) {
  job.status = 'queued';
  job.created = job.created || new Date().toISOString();
  await putJob(env, job);
  try {
    await dispatch(env, workflow, job);
  } catch (error) {
    job.status = 'failed';
    job.error = String(error.message || error);
    await putJob(env, job);
    await say(env, `⚠️ ${job.id} shuru nahi ho paya: ${job.error}`);
  }
  return job;
}

// ---------- Telegram ----------
const HELP = [
  'Commands:',
  '/banao <topic> — YouTube Short banake turant post (saath mein source links bhi de sakte ho)',
  '/banao long <topic> @kal 20:30 — long video, time pe post',
  '/banao doc <topic> — 20-25 min documentary',
  '/banao photo <theme> — Instagram photo',
  '/banao reel <shayari ka vishay> — Instagram shayari reel',
  '/status — aaj-kal ka plan aur jobs',
  '/autopilot on | off — roz ka schedule chalu/band',
  '/test — poora cloud loop test',
  '/connect youtube — YouTube channel jodo (ek baar)',
  '/connect instagram — Instagram account jodo (ek baar)',
  '/refs — saved reference links, photos, voice, videos',
  '/app — control panel (approve, plan, sujhav, settings)',
  '/yaad — jo baatein maine yaad rakhi hain',
  '/naya — nayi baat shuru, /purana — pichli baat wapas',
  '',
  'Ya bas normal likho: "kal ek Short banao Bermuda triangle pe", "Insta post 10 baje karo", '
  + '"videos mein thumbnail pe mera chehra chahiye" — main samajh ke kar dunga.',
  '',
  'Link bhejo → style reference save. Photo → chehra reference. Voice note → aawaz. Video → reel background.',
].join('\n');

async function onMessage(env, message) {
  if (/^\/refs/i.test(message.text || '')) {
    const refs = (await env.STATE.get('memory:references', 'json')) || [];
    const count = async key => ((await env.STATE.get(key, 'json')) || []).length;
    return say(env, `References:\n${refs.slice(-15).map(r => `• ${r.kind}: ${r.url}`).join('\n') || '—'}\n\n`
      + `Photos: ${await count('memory:face_refs')} · Voice: ${await count('memory:voice_refs')} · `
      + `Videos: ${await count('memory:bg_videos')}`);
  }
  const text = (message.text || '').trim();
  const now = new Date();
  const offset = settings.timezone_offset_minutes;
  if (/^\/(start|help)/i.test(text)) return say(env, `Namaste Sourav! Creator Autopilot ready hai.\n\n${HELP}`);
  if (/^\/test/i.test(text)) {
    const job = await startJob(env, {id: `test-${Date.now()}`, platform: 'test', kind: 'test'}, WORKFLOWS.test);
    return say(env, `🧪 Test job ${job.id}: ${job.status === 'queued' ? 'GitHub pe bheja gaya' : 'fail'}.`);
  }
  if (/^\/autopilot\s+(on|off)/i.test(text)) {
    const state = await runtime(env);
    state.autopilot = /on/i.test(text);
    await env.STATE.put('runtime', JSON.stringify(state));
    return say(env, `Autopilot ${state.autopilot ? 'ON ✅ — roz ka schedule chalega' : 'OFF ⏸️'}`);
  }
  if (/^\/status/i.test(text)) {
    const state = await runtime(env);
    const today = localParts(now, offset).date;
    const conf = await cfg(env);
    const plan = [today, addDays(today, 1)].flatMap(date => youtubeSlots(date, conf))
      .map(slot => `• ${slot.date} ${slot.time} — ${slot.kind} (story ${slot.story})`).join('\n');
    const list = await env.STATE.list({prefix: 'job:', limit: 50});
    const jobs = (await Promise.all(list.keys.map(key => env.STATE.get(key.name, 'json')))).filter(Boolean)
      .sort((a, b) => (b.updated || '').localeCompare(a.updated || '')).slice(0, 6)
      .map(job => `• ${job.id}: ${job.status}${job.topic ? ` — ${job.topic.slice(0, 40)}` : ''}`).join('\n');
    return say(env, `Autopilot: ${state.autopilot ? 'ON' : 'OFF'}\n\nYouTube plan:\n${plan || '—'}\n\nHaal ki jobs:\n${jobs || '—'}`);
  }
  if (/^\/connect\s+youtube/i.test(text)) return say(env, await connectLink(env, env.PUBLIC_ORIGIN));
  if (/^\/connect\s+(instagram|insta)/i.test(text)) return say(env, await instagramLink(env, env.PUBLIC_ORIGIN));
  if (/^\/app/i.test(text)) return openApp(env);
  if (/^\/yaad/i.test(text)) {
    const wishes = await listOf(env, 'memory:preferences');
    return say(env, wishes.length ? `Yaad rakhi baatein:\n${wishes.map((w, i) => `${i + 1}. ${w.note}`).join('\n')}`
      : 'Abhi koi baat yaad nahi rakhi. Bas likh do, jaise "videos mein zyada suspense music chahiye".');
  }
  if (/^\/(banao|make)/i.test(text)) {
    const links = text.match(/https?:\/\/\S+/g) || [];
    const request = parseMake(text.replace(/https?:\/\/\S+/g, ' ').replace(/\s+/g, ' ').trim(), now, offset);
    if (request && links.length) request.sources = links.slice(0, 8);
    if (!request) return say(env, `Topic samajh nahi aaya.\n\n${HELP}`);
    const job = {id: `${request.platform === 'youtube' ? 'yt' : 'ig'}-req-${Date.now()}`, ...request,
      source: 'telegram', sensitive: request.platform === 'youtube' && isSensitive(request.topic, settings)};
    await startJob(env, job, WORKFLOWS[request.platform]);
    const when = request.publish_at ? new Date(request.publish_at).toLocaleString('en-IN', {timeZone: 'Asia/Kolkata'}) : 'banate hi';
    return say(env, `🎬 Kaam shuru: ${request.kind} — "${request.topic}"\nPost: ${when}. Taiyar hote hi yahan bataunga.`);
  }
  if (/^\/naya/i.test(text)) {
    const old = await listOf(env, 'memory:chat');
    if (old.length) await env.STATE.put('memory:chat_old', JSON.stringify(old), {expirationTtl: 60 * DAY});
    await env.STATE.delete('memory:chat');
    return say(env, '🆕 Nayi baat shuru. Project ki yaaddasht waise hi hai. Pichli baat par lautna ho to /purana.');
  }
  if (/^\/purana/i.test(text)) {
    const old = await listOf(env, 'memory:chat_old');
    if (!old.length) return say(env, 'Koi purani baat save nahi hai.');
    await env.STATE.put('memory:chat', JSON.stringify(old), {expirationTtl: 60 * DAY});
    const last = old.filter(m => m.role === 'user').at(-1)?.content || '';
    return say(env, `↩️ Pichli baat wapas. Aapne aakhri mein kaha tha: "${last.slice(0, 200)}"`);
  }
  if (text.startsWith('/')) return say(env, HELP);
  return chat(env, text);
}

function openApp(env) {
  return tg(env, 'sendMessage', {chat_id: Number(env.TELEGRAM_OWNER_ID),
    text: 'Control panel: approvals, plan, sujhav aur settings ek jagah.',
    reply_markup: {inline_keyboard: [[{text: '📱 App kholo', web_app: {url: `${env.PUBLIC_ORIGIN}/app`}}]]}});
}

// ---------- normal chat ----------
async function context(env) {
  const state = await runtime(env);
  const conf = await cfg(env);
  const today = localParts(new Date(), conf.timezone_offset_minutes).date;
  const plan = [today, addDays(today, 1)].flatMap(date => [...youtubeSlots(date, conf), ...instagramSlots(date, conf)])
    .map(s => `${s.date} ${s.time || conf.instagram.post_time} ${s.platform} ${s.kind}${s.story ? ` story ${s.story}` : ''}`);
  const jobs = (await recentJobs(env)).map(j => `${j.id} [${j.status}] ${j.platform || ''} ${j.kind || ''} ${(j.title || j.topic || '').slice(0, 60)}`);
  const wishes = (await listOf(env, 'memory:preferences')).map((w, i) => `${i + 1}. ${w.note}`);
  const queue = (await listOf(env, 'memory:topic_queue')).map(q => q.topic);
  const learned = (await env.STATE.get('memory:learnings', 'json')) || {};
  const project = await env.STATE.get('memory:project', 'json');  // private notes, never in this public repository
  return [`Autopilot: ${state.autopilot ? 'ON' : 'OFF'}; review mode ${settings.review_mode ? 'ON (Instagram waits for approval)' : 'off'}; YouTube ${settings.youtube.auto_post ? 'posts by itself unless stopped' : 'waits for approval'}`,
    `Plan: ${plan.join(' | ')}`, `Recent jobs: ${jobs.join(' | ') || 'none'}`,
    `Remembered wishes: ${wishes.join(' | ') || 'none'}`, `Topic queue: ${queue.join(' | ') || 'empty'}`,
    `Last weekly learnings: ${(learned.rules || []).join('; ') || 'none yet'}`,
    `Suggested topics: ${(learned.topics || []).join('; ') || 'none yet'}`,
    ...(project?.notes ? [`Whole project so far (updated ${project.updated}):\n${project.notes}`] : []),
    `Timezone IST. Today ${today}.`].join('\n');
}

async function chat(env, text) {
  const history = await listOf(env, 'memory:chat');
  const messages = [...history.slice(-30), {role: 'user', content: text.slice(0, 2000)}];
  await tg(env, 'sendChatAction', {chat_id: Number(env.TELEGRAM_OWNER_ID), action: 'typing'});
  const answer = await think(env, systemPrompt(await context(env)), messages);
  const actions = cleanActions(answer.actions);
  const notes = [];
  for (const action of actions) notes.push(await act(env, action));
  const reply = [answer.reply, ...notes.filter(Boolean)].join('\n\n');
  await env.STATE.put('memory:chat', JSON.stringify([...history, messages.at(-1), {role: 'assistant', content: answer.reply}].slice(-80)),
    {expirationTtl: 60 * DAY});
  return say(env, reply.slice(0, 4000));
}

async function confirmCard(env, change, question) {
  const id = crypto.randomUUID().slice(0, 8);
  await env.STATE.put(`pending:${id}`, JSON.stringify(change), {expirationTtl: 2 * DAY});
  return tg(env, 'sendMessage', {chat_id: Number(env.TELEGRAM_OWNER_ID), text: question,
    reply_markup: {inline_keyboard: [[{text: '✅ Haan, lagao', callback_data: `apply:${id}`},
      {text: '❌ Nahi', callback_data: `cancel:${id}`}]]}});
}

export async function act(env, action) {
  const conf = await cfg(env);
  if (action.do === 'make') {
    const offset = conf.timezone_offset_minutes;
    const tomorrow = addDays(localParts(new Date(), offset).date, 1);
    const job = {id: `${action.platform === 'youtube' ? 'yt' : 'ig'}-chat-${Date.now()}`, platform: action.platform,
      kind: action.kind, topic: action.topic, theme: action.platform === 'instagram' ? action.topic : undefined,
      publish_at: action.when ? localToUtc(tomorrow, action.when, offset).toISOString() : null, source: 'telegram',
      attempt: 1, sensitive: action.platform === 'youtube' && isSensitive(action.topic, conf)};
    await startJob(env, job, WORKFLOWS[action.platform]);
    return `🎬 Kaam shuru: ${job.kind} "${job.topic}". Preview yahin aayega.`;
  }
  if (action.do === 'topic') {
    const queue = await listOf(env, 'memory:topic_queue');
    queue.push({topic: action.topic, story: action.story, added: new Date().toISOString()});
    await env.STATE.put('memory:topic_queue', JSON.stringify(queue.slice(-30)));
    return `📌 Topic line mein: "${action.topic}" (${queue.length} topics intezaar mein).`;
  }
  if (action.do === 'remember') {
    const wishes = await listOf(env, 'memory:preferences');
    wishes.push({note: action.note, saved: new Date().toISOString()});
    await env.STATE.put('memory:preferences', JSON.stringify(wishes.slice(-40)));
    return `🧠 Yaad rakh liya (${wishes.length}). Agli videos/posts mein lagega. /yaad se list dekho.`;
  }
  if (action.do === 'forget') {
    const wishes = await listOf(env, 'memory:preferences');
    const [gone] = wishes.splice(action.index - 1, 1);
    await env.STATE.put('memory:preferences', JSON.stringify(wishes));
    return gone ? `🗑️ Hata diya: ${gone.note}` : 'Wo number list mein nahi mila.';
  }
  if (action.do === 'set_time') {
    await confirmCard(env, action, `⏰ Badlaav: ${action.platform} ${action.kind} ka time ${action.day === 'all' ? 'har din' : action.day} `
      + `${action.time} karun?`);
    return null;
  }
  if (action.do === 'autopilot') {
    await confirmCard(env, action, action.on
      ? '⚠️ Autopilot ON karne se schedule ke hisaab se videos/posts banenge (review mode mein approval ke baad hi post honge). Chalu karun?'
      : 'Autopilot band karun? Schedule ruk jayega.');
    return null;
  }
  if (action.do === 'status') return null;
  if (action.do === 'suggest') return suggestions(env);
  if (action.do === 'approve' || action.do === 'stop') {
    const job = await getJob(env, action.job);
    if (!job) return `Job ${action.job} nahi mili.`;
    await decide(env, job, action.do === 'approve' ? 'ok' : 'stop');
    return null;
  }
  return null;
}

export async function suggestions(env) {
  const learned = (await env.STATE.get('memory:learnings', 'json')) || {};
  const best = learned.best_times ? `Sabse achha time (pichhle hafte ke data se): ${learned.best_times}` : '';
  const lines = [best, ...(learned.changes || []).map(c => `• ${c}`), ...(learned.topics || []).map(t => `💡 ${t}`)].filter(Boolean);
  return lines.length ? `Is hafte ke sujhav:\n${lines.join('\n')}`
    : 'Sujhav har Sunday raat ke audit ke baad aate hain; channel jud jaane ke baad asli data se banenge.';
}

// Take a video back that YouTube already holds with a publish time; returns '' or what went wrong.
async function unschedule(env, job) {
  if (!job.video_id) return '';
  try {
    await setPrivacy(env, job.video_id, 'private');
    return '';
  } catch (error) {
    return String(error.message || error);
  }
}

async function decide(env, job, action) {
  if (action === 'stop') {
    const held = job.status === 'scheduled';
    job.status = 'stopped';
    job.stopped = true;
    await putJob(env, job);
    if (held) {
      const wrong = await unschedule(env, job);
      return say(env, wrong ? `⚠️ ${job.id} YouTube par NAHI ruka: ${wrong}. YouTube Studio mein is video ko Private kar do: ${job.url}`
        : `⏹️ ${job.id} ruk gaya. YouTube par video private hai, public nahi hogi.`);
    }
    await cleanSoon(env);
    return say(env, `⏹️ ${job.id} roka gaya. Post nahi hoga, aur uski cloud copy delete ho rahi hai.`);
  }
  job.approved = true;
  if (action === 'go') job.publish_at = new Date().toISOString();
  await putJob(env, job);
  if (job.status === 'scheduled') {
    if (action !== 'go') return say(env, `✅ ${job.id} pehle se YouTube par schedule hai, apne time par public hoga.`);
    try {
      await setPrivacy(env, job.video_id, 'public');
      job.status = 'published';
      await putJob(env, job);
      return say(env, `🎉 Post ho gaya: ${job.title || job.id}\n${job.url || ''}`);
    } catch (error) {
      return say(env, `⚠️ ${job.id} abhi public nahi hua: ${error.message || error}`);
    }
  }
  const due = new Date(job.publish_at || 0) <= new Date();
  if (job.status === 'ready' && (due || job.platform === 'youtube')) await publishJob(env, job);
  return say(env, `✅ ${job.id} approve. ${job.status !== 'ready' && job.status !== 'publishing'
    ? 'Banne ke baad post hoga.' : due ? 'Ab post ho raha hai.' : 'Time pe post hoga.'}`);
}

export async function applyChange(env, change) {
  if (change.do === 'set_time') {
    const overrides = await env.STATE.get('memory:overrides', 'json');
    await env.STATE.put('memory:overrides', JSON.stringify(applyTime(overrides, settings, change)));
    return `✅ Time badal diya: ${change.platform} ${change.kind} → ${change.time}`;
  }
  if (change.do === 'autopilot') {
    const state = await runtime(env);
    state.autopilot = change.on;
    await env.STATE.put('runtime', JSON.stringify(state));
    return `Autopilot ${change.on ? 'ON ✅' : 'OFF ⏸️'}`;
  }
  if (change.do === 'merge_fix') return mergeFix(env, change);
  return 'Ye badlaav samajh nahi aaya.';
}

// The bug doctor opens a pull request with a tested fix; the owner's tap merges it.
async function mergeFix(env, change) {
  const token = await githubToken(env);
  const response = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/pulls/${change.pr}/merge`, {
    method: 'PUT', headers: {Accept: 'application/vnd.github+json', 'User-Agent': 'creator-autopilot',
      Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
    body: JSON.stringify({merge_method: 'squash'})});
  if (!response.ok) return `⚠️ Fix #${change.pr} merge nahi hua (${response.status}). GitHub pe PR dekho.`;
  const job = change.target && await getJob(env, change.target);
  if (job && WORKFLOWS[job.platform]) {
    job.retries = 0;
    await startJob(env, job, job.publishing ? WORKFLOWS.publish : WORKFLOWS[job.platform]);
    return `✅ Fix #${change.pr} lag gaya; ${job.id} naye code se dobara chal raha hai.`;
  }
  return `✅ Fix #${change.pr} lag gaya. Agli job naye code se chalegi.`;
}

// A YouTube text suggestion from youtube/seo_watch.py. Only a yes here lets seo.yml change a public video.
async function seoAnswer(env, id, yes) {
  const key = `memory:seo-s-${id}`;
  const saved = await env.STATE.get(key, 'json');
  if (!saved) return say(env, 'Ye sujhav purana ho gaya.');
  if (saved.answer) return say(env, saved.answer === 'yes' ? 'Is par haan ho chuki hai.' : 'Is par nahi ho chuki hai, kuch nahi badlega.');
  const keep = value => env.STATE.put(key, JSON.stringify(value), {expirationTtl: 60 * DAY});
  if (!yes) {
    const no = await listOf(env, 'memory:seo-no');
    no.push({id, video: saved.video, phrase: saved.phrase, title: saved.new?.title, at: new Date().toISOString()});
    await env.STATE.put('memory:seo-no', JSON.stringify(no.slice(-300)), {expirationTtl: 365 * DAY});
    await keep({...saved, answer: 'no'});
    return say(env, 'Theek hai, kuch nahi badla. Ye sujhav dobara nahi aayega.');
  }
  await keep({...saved, answer: 'yes'});  // saved first: the job refuses anything without this yes
  try {
    await dispatch(env, WORKFLOWS.seo, {id: `seo-${id}`}, {apply: id});
  } catch (error) {
    await keep(saved);
    return say(env, `⚠️ Badlaav shuru nahi ho paya: ${error.message || error}. Thodi der baad "Haan, badlo" dobara dabao.`);
  }
  return say(env, '👍 Badal raha hoon. Ho jane par yahin bataunga.');
}

async function onButton(env, callback) {
  const [action, id] = (callback.data || '').split(':');
  await tg(env, 'answerCallbackQuery', {callback_query_id: callback.id});
  if (action === 'apply' || action === 'cancel') {
    const change = await env.STATE.get(`pending:${id}`, 'json');
    await env.STATE.delete(`pending:${id}`);
    if (!change) return say(env, 'Ye sawaal purana ho gaya.');
    return say(env, action === 'cancel' ? 'Theek hai, kuch nahi badla.' : await applyChange(env, change));
  }
  if (action === 'seoyes' || action === 'seono') return seoAnswer(env, id, action === 'seoyes');
  if (action === 'reels') {  // the answer is kept for the next Claude session; nothing starts by itself
    await env.STATE.put('memory:reels-wish', JSON.stringify({answer: id, at: new Date().toISOString()}), {expirationTtl: 60 * DAY});
    return say(env, id === 'yes' ? '📝 Likh liya. Reel apne aap shuru nahi hogi: Claude ki chat mein "reels shuru karo" likh dena, pehle namuna dikhega.'
      : 'Theek hai, reels band hi rahengi. Kal phir poochunga.');
  }
  const job = id && await getJob(env, id);
  if (!job) return say(env, 'Ye job ab maujood nahi hai.');
  if (['stop', 'ok', 'go'].includes(action)) return decide(env, job, action);
  if (action === 'redo') return redo(env, job);
  return null;
}

export async function redo(env, job) {
  {
    if (job.status === 'scheduled') await unschedule(env, job);  // the old version must not go public
    delete job.stopped;
    job.publishing = false;
    job.attempt = (job.attempt || 1) + 1;
    const limit = settings.instagram.max_regenerations;
    if (job.attempt > limit) {
      job.status = 'needs_brief';
      await putJob(env, job);
      await env.STATE.put('awaiting_brief', job.id, {expirationTtl: 2 * DAY});
      return say(env, `${limit} version reject ho gaye. Batao kaisa chahiye? Bas reply mein likh do.`);
    }
    job.retries = 0;
    await startJob(env, job, WORKFLOWS[job.platform]);
    return say(env, `🔁 Naya version (${job.attempt}/${limit}) ban raha hai.`);
  }
}

async function telegram(request, env) {
  env.PUBLIC_ORIGIN = new URL(request.url).origin;
  if (!same(request.headers.get('X-Telegram-Bot-Api-Secret-Token'), env.TELEGRAM_WEBHOOK_SECRET)) {
    return new Response(null, {status: 403});
  }
  const update = await request.json().catch(() => null);
  const owner = Number(env.TELEGRAM_OWNER_ID);
  const message = update?.message;
  const callback = update?.callback_query;
  if (callback && callback.from?.id === owner) await onButton(env, callback);
  else if (message && message.from?.id === owner && message.chat?.type === 'private') {
    const waiting = !message.text?.startsWith('/') && await env.STATE.get('awaiting_brief');
    if (waiting) {
      const job = await getJob(env, waiting);
      await env.STATE.delete('awaiting_brief');
      if (job) {
        job.brief = message.text.slice(0, 1500);
        job.attempt = 1;
        await startJob(env, job, WORKFLOWS[job.platform]);
        await say(env, '👍 Samajh gaya, aapke hisaab se naya version bana raha hoon.');
      }
    } else if (message.photo || message.voice || message.audio || message.document || message.video
      || message.video_note || (message.text && !message.text.startsWith('/') && /https?:\/\//.test(message.text))) {
      await saveReference(env, message);
    } else if (message.text) await onMessage(env, message);
  }
  return new Response(null, {status: 204});
}

// Photos and voice notes sent to the bot become private references (face sheet, voice clone).
async function saveReference(env, message) {
  if (message.text) {
    const links = message.text.match(/https?:\/\/\S+/g) || [];
    const list = (await env.STATE.get('memory:references', 'json')) || [];
    const note = message.text.replace(/https?:\/\/\S+/g, '').trim().slice(0, 300);
    for (const url of links) {
      const kind = /instagram\.com/.test(url) ? 'instagram' : /youtu\.?be/.test(url) ? 'youtube' : 'web';
      if (!list.some(item => item.url === url)) list.push({url, kind, note, saved: new Date().toISOString()});
    }
    await env.STATE.put('memory:references', JSON.stringify(list.slice(-200)));
    return say(env, `🔗 ${links.length} reference link save (kul ${list.length}). Inse style/andaaz seekha jayega, `
      + 'kisi ka content copy karke post nahi hoga.');
  }
  const isImage = message.photo || message.document?.mime_type?.startsWith('image/');
  const isVideo = message.video || message.video_note || message.document?.mime_type?.startsWith('video/');
  const fileId = message.photo ? message.photo.at(-1).file_id
    : (message.video || message.video_note || message.voice || message.audio || message.document)?.file_id;
  if (!fileId) return null;
  const key = isImage ? 'memory:face_refs' : isVideo ? 'memory:bg_videos' : 'memory:voice_refs';
  const list = (await env.STATE.get(key, 'json')) || [];
  if (!list.includes(fileId)) list.push(fileId);
  await env.STATE.put(key, JSON.stringify(list.slice(-40)));
  return say(env, isImage
    ? `📷 Photo save (${list.length}). 15-20 alag angle/light wali photos best rahengi. Ye kabhi post nahi hongi.`
    : isVideo ? `🎞️ Video save (${list.length}). Shayari reels ke background mein aapke apne clips chalenge.`
    : `🎙️ Voice sample save (${list.length}). 1-2 minute saaf aawaz kaafi hai.`);
}

// ---------- jobs reporting from GitHub ----------
// While settings.review_mode is on (the testing phase) every item waits for an explicit approval.
// Owner, 2026-12-23: YouTube posts by itself unless stopped (youtube.auto_post); sensitive topics still wait for him.
function needsApproval(job) {
  if (job.platform === 'youtube' && settings.youtube.auto_post) return Boolean(job.sensitive);
  return Boolean(settings.review_mode) || job.platform === 'instagram' || Boolean(job.sensitive);
}

async function previewCard(env, job) {
  const at = job.publish_at ? new Date(job.publish_at).toLocaleString('en-IN', {timeZone: 'Asia/Kolkata'}) : 'abhi';
  const approval = needsApproval(job);
  const head = `${job.platform === 'youtube' ? '▶️ YouTube' : '📸 Instagram'} ${job.kind}: ${job.title || job.topic || ''}`;
  const body = `${head}\n${job.status === 'scheduled' ? `YouTube par schedule hai (abhi sirf aapko dikhega): ${job.url}\n` : job.preview_url ? `Preview: ${job.preview_url}\n` : 'Preview upar bheja hai.\n'}Post time: ${at}\n` +
    (approval ? 'Approve karoge tabhi post hoga.' : 'Kuch na karo to apne time pe post ho jayega.');
  const buttons = approval
    ? [[{text: '✅ Approve', callback_data: `ok:${job.id}`}, {text: '🔁 Dobara banao', callback_data: `redo:${job.id}`}]]
    : [[{text: '⏹️ Rok do', callback_data: `stop:${job.id}`}, {text: '🚀 Abhi post', callback_data: `go:${job.id}`}]];
  return say(env, body, buttons);
}

async function publishJob(env, job) {
  if (/test/i.test(job.id)) {  // test items are for listening/looking only, even if approved by mistake
    job.status = 'stopped';
    await putJob(env, job);
    return say(env, `🧪 ${job.id} sirf test hai, isliye kabhi post nahi hoga.`);
  }
  if (job.platform === 'instagram' && !(await cfg(env)).instagram.live) {
    // Until the owner says "live karo" (settings instagram.live), approved Instagram items wait here unposted.
    job.status = 'waiting_live';
    await putJob(env, job);
    return say(env, `⏸️ ${job.id} approve ho gaya, par Instagram abhi live nahi hai, isliye post nahi kiya. `
      + '"live karo" bolne ke baad hi Instagram par jayega.');
  }
  if (!['youtube', 'instagram'].includes(job.platform)) {
    job.status = 'failed';
    await putJob(env, job);
    return say(env, `⚠️ ${job.id}: platform pata nahi, isliye post nahi kiya. /banao se dobara banao.`);
  }
  job.status = 'publishing';
  job.publishing = true;
  job.retries = 0;
  await putJob(env, job);
  return startJob(env, job, WORKFLOWS.publish);
}

async function jobReport(request, env) {
  if (!same(request.headers.get('Authorization'), `Bearer ${env.WORKER_SECRET}`)) return new Response(null, {status: 403});
  const report = await request.json().catch(() => null);
  if (!report?.job) return json({error: 'job required'}, 400);
  const job = (await getJob(env, report.job)) || {id: report.job, created: new Date().toISOString()};
  const {job: _id, status, message, ...extra} = report;
  Object.assign(job, extra, {status});
  if (job.stopped && ['ready', 'scheduled', 'published'].includes(status)) {  // stopped while it was being made or uploaded
    job.status = 'stopped';
    await putJob(env, job);
    const wrong = await unschedule(env, job);
    if (wrong) await say(env, `⚠️ ${job.id} roka gaya tha par YouTube par chadh gaya: ${wrong}. Studio mein Private kar do: ${job.url}`);
    return json({ok: true, job});
  }
  if (status === 'ready' && job.platform === 'youtube' && !job.sensitive) {
    job.sensitive = isSensitive(`${job.topic || ''} ${job.title || ''}`, settings);
  }
  if (message) job.message = message;
  await putJob(env, job);
  if (status === 'ready') {
    const due = !job.publish_at || new Date(job.publish_at) <= new Date();
    if (job.platform === 'test') await say(env, `🧪 Test pass: ${message}`);
    else if (due && (!needsApproval(job) || job.approved)) await publishJob(env, job);
    // Finished YouTube videos go up at once as private with their publish time: YouTube then posts them by itself.
    else if (job.platform === 'youtube' && !/test/i.test(job.id) && (!needsApproval(job) || job.approved)) await publishJob(env, job);
    // Scheduled items get their card from the 21:00 tick (or now, if that already passed).
    else if (job.source === 'telegram' || job.source === 'catchup' || job.sensitive || due || job.attempt > 1 || await env.STATE.get(`previewed:${job.date}`)) {
      await previewCard(env, job);
    }
  } else if (status === 'failed' && QUOTA.test(message || '') && (job.quota_retries || 0) < 6) {
    // Free AI/image quotas refill with time: wait two hours and try again instead of giving up.
    job.quota_retries = (job.quota_retries || 0) + 1;
    job.status = 'waiting_retry';
    job.retry_at = new Date(Date.now() + 2 * 3600_000).toISOString();
    await putJob(env, job);
    if (job.quota_retries === 1) {
      await say(env, `⏳ ${job.id}: free AI ka kota abhi khatam hai. 2 ghante baad apne aap dobara banega.`);
    }
  } else if (status === 'failed') {
    job.retries = (job.retries || 0) + 1;
    const workflow = job.publishing ? WORKFLOWS.publish : WORKFLOWS[job.platform];
    if (job.retries <= 1 && workflow && !/^Locked|Locked:/.test(message || '')) {
      await putJob(env, job);
      await startJob(env, job, workflow);
      await say(env, `🔧 ${job.id} fail hua (${(message || '').slice(0, 160)}). Apne aap dobara chala raha hoon.`);
    } else if (['youtube', 'instagram', 'publish'].includes(job.platform) || job.publishing) {
      await say(env, `❌ ${job.id} do baar fail: ${(message || 'unknown error').slice(0, 300)}\n🩺 Bug doctor jaanch kar raha hai.`);
      await startJob(env, {id: `doctor-${job.id}-${Date.now() % 100000}`, platform: 'doctor', kind: 'doctor',
        target: job.id, message: (message || '').slice(0, 1500)}, WORKFLOWS.doctor);
    } else {
      await say(env, `❌ ${job.id} fail: ${(message || 'unknown error').slice(0, 300)}`);
    }
  } else if (status === 'fix_ready') {
    await confirmCard(env, {do: 'merge_fix', pr: report.pr, target: report.target},
      `🩺 ${report.target} ka fix taiyaar, saare tests pass:\n${message}\n${report.pr_url || ''}\nLagaun aur job dobara chalaun?`);
  } else if (status === 'scheduled') {
    if (job.source === 'telegram' || job.source === 'catchup' || await env.STATE.get(`previewed:${job.date}`)) await previewCard(env, job);
  } else if (status === 'published') {
    await say(env, `🎉 Post ho gaya: ${job.title || job.topic || job.id}\n${job.url || ''}`);
  }
  return json({ok: true, job});
}

// ---------- media with auto-delete ----------
async function media(request, env, url) {
  const id = url.pathname.split('/')[2];
  if (request.method === 'GET' && id) {
    const item = await env.STATE.getWithMetadata(`media:${id}`, 'arrayBuffer');
    if (!item.value) return new Response('Gone', {status: 404});
    return new Response(item.value, {headers: {'Content-Type': item.metadata?.type || 'application/octet-stream'}});
  }
  if (request.method === 'POST' && !id) {
    if (!same(request.headers.get('Authorization'), `Bearer ${env.WORKER_SECRET}`)) return new Response(null, {status: 403});
    const hours = Math.min(72, Math.max(1, Number(url.searchParams.get('hours')) || settings.storage.delete_after_hours));
    const body = await request.arrayBuffer();
    if (body.byteLength > 25_000_000) return json({error: 'too large'}, 413);
    const key = crypto.randomUUID();
    await env.STATE.put(`media:${key}`, body, {expirationTtl: hours * 3600,
      metadata: {type: request.headers.get('Content-Type') || 'application/octet-stream'}});
    return json({url: `${url.origin}/media/${key}`, expires_in_hours: hours});
  }
  return new Response(null, {status: 405});
}

// ---------- YouTube connection (Google OAuth, one tap from Telegram) ----------
const GOOGLE_SCOPES = [
  'https://www.googleapis.com/auth/youtube.upload',
  'https://www.googleapis.com/auth/youtube.force-ssl',
  'https://www.googleapis.com/auth/youtube.readonly',
  'https://www.googleapis.com/auth/yt-analytics.readonly',
].join(' ');

async function connectLink(env, origin) {
  if (!env.YT_CLIENT_ID || !env.YT_CLIENT_SECRET) {
    return 'Pehle GitHub secrets YT_CLIENT_ID aur YT_CLIENT_SECRET daalo (SETUP.md step 9), phir /connect youtube.';
  }
  const state = crypto.randomUUID();
  await env.STATE.put(`oauth:${state}`, '1', {expirationTtl: 900});
  const query = new URLSearchParams({client_id: env.YT_CLIENT_ID, redirect_uri: `${origin}/oauth/google`,
    response_type: 'code', scope: GOOGLE_SCOPES, access_type: 'offline', prompt: 'consent', state});
  return `YouTube jodne ke liye ye link 15 minute mein kholo aur "Sourav Mahadev" channel chuno:\nhttps://accounts.google.com/o/oauth2/v2/auth?${query}`;
}

async function googleCallback(env, url) {
  const state = url.searchParams.get('state') || '';
  if (!state || !(await env.STATE.get(`oauth:${state}`))) return new Response('Link expired. Telegram mein /connect youtube dobara bhejo.', {status: 400});
  await env.STATE.delete(`oauth:${state}`);
  const response = await fetch('https://oauth2.googleapis.com/token', {method: 'POST', body: new URLSearchParams({
    code: url.searchParams.get('code') || '', client_id: env.YT_CLIENT_ID, client_secret: env.YT_CLIENT_SECRET,
    redirect_uri: `${url.origin}/oauth/google`, grant_type: 'authorization_code'})});
  const token = await response.json().catch(() => ({}));
  if (!token.refresh_token) {
    await say(env, `❌ YouTube connect nahi hua: ${token.error_description || token.error || response.status}`);
    return new Response('Connect failed. Telegram dekho.', {status: 400});
  }
  const channel = await fetch('https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true', {
    headers: {Authorization: `Bearer ${token.access_token}`}}).then(r => r.json()).catch(() => ({}));
  const item = channel.items?.[0];
  await env.STATE.put('memory:google', JSON.stringify({refresh_token: token.refresh_token, scope: token.scope,
    channel_id: item?.id || '', channel_title: item?.snippet?.title || '', connected: new Date().toISOString()}));
  await say(env, `✅ YouTube juda: ${item?.snippet?.title || 'channel'} (${item?.id || '?'})`);
  return new Response('YouTube connected. Ab ye tab band kar sakte ho.', {headers: {'Content-Type': 'text/plain; charset=utf-8'}});
}

// ---------- Instagram connection (Facebook Login, one tap from Telegram) ----------
const GRAPH = 'https://graph.facebook.com/v21.0';

async function instagramLink(env, origin) {
  if (!env.META_APP_SECRET) {
    return 'Pehle GitHub secret META_APP_SECRET daalo (Meta app → App settings → Basic → App secret), phir /connect instagram.';
  }
  const state = crypto.randomUUID();
  await env.STATE.put(`oauth:${state}`, 'meta', {expirationTtl: 900});
  // Facebook Login for Business: permissions come from the app's saved configuration, not a scope list.
  const query = new URLSearchParams({client_id: metaApp(env), config_id: settings.instagram.meta_config_id,
    redirect_uri: `${origin}/oauth/meta`, state, response_type: 'code', override_default_response_type: 'true'});
  return `Instagram jodne ke liye ye link 15 minute mein kholo, Facebook se login karo aur apna Page + `
    + `@${settings.instagram.handle} chuno:\nhttps://www.facebook.com/v21.0/dialog/oauth?${query}`;
}

const metaApp = env => env.META_APP_ID || settings.instagram.meta_app_id;

async function metaCallback(env, url) {
  const state = url.searchParams.get('state') || '';
  if (!state || (await env.STATE.get(`oauth:${state}`)) !== 'meta') {
    return new Response('Link expired. Telegram mein /connect instagram dobara bhejo.', {status: 400});
  }
  await env.STATE.delete(`oauth:${state}`);
  const fail = async reason => {
    await say(env, `❌ Instagram connect nahi hua: ${reason}`);
    return new Response('Connect failed. Telegram dekho.', {status: 400});
  };
  if (url.searchParams.get('error')) return fail(url.searchParams.get('error_description') || 'permission nahi mili');
  const get = path => fetch(`${GRAPH}/${path}`).then(r => r.json()).catch(() => ({}));
  const auth = `client_id=${metaApp(env)}&client_secret=${env.META_APP_SECRET}`;
  const short = await get(`oauth/access_token?${auth}&redirect_uri=${encodeURIComponent(`${url.origin}/oauth/meta`)}`
    + `&code=${encodeURIComponent(url.searchParams.get('code') || '')}`);
  if (!short.access_token) return fail(short.error?.message || 'code exchange');
  // A Page token taken from a long-lived user token does not expire.
  const long = await get(`oauth/access_token?grant_type=fb_exchange_token&${auth}&fb_exchange_token=${short.access_token}`);
  const pages = await get(`me/accounts?fields=name,access_token,instagram_business_account{id,username}`
    + `&limit=50&access_token=${long.access_token || short.access_token}`);
  const linked = (pages.data || []).filter(p => p.instagram_business_account);
  let page = linked.find(p => p.instagram_business_account.username === settings.instagram.handle) || linked[0];
  const notes = [`pages:${(pages.data || []).length}${pages.error ? ' err ' + pages.error.code : ''}`];
  if (!page) {
    // Unified login (no Page): find the Instagram account the login granted, through the token's scopes
    // and the business portfolio, and keep the long-lived user token (the bot renews it).
    const user = long.access_token || short.access_token;
    const info = await get(`debug_token?input_token=${user}&access_token=${encodeURIComponent(`${metaApp(env)}|${env.META_APP_SECRET}`)}`);
    notes.push(`scopes:${(info.data?.scopes || []).join(',') || (info.error ? 'err ' + info.error.code : '-')}`);
    const ids = (info.data?.granular_scopes || []).filter(s => /instagram/.test(s.scope)).flatMap(s => s.target_ids || []);
    const businesses = await get(`me/businesses?fields=id&access_token=${user}`);
    notes.push(`biz:${(businesses.data || []).length}`);
    for (const business of businesses.data || []) {
      for (const edge of ['owned_instagram_accounts', 'instagram_business_accounts', 'client_instagram_accounts']) {
        const found = await get(`${business.id}/${edge}?fields=id,username&access_token=${user}`);
        ids.push(...(found.data || []).map(a => a.id));
      }
    }
    const direct = await get(`me?fields=instagram_business_account{id,username}&access_token=${user}`);
    if (direct.instagram_business_account?.id) ids.push(direct.instagram_business_account.id);
    notes.push(`ig:${new Set(ids).size}`);
    for (const id of [...new Set(ids)]) {
      const account = await get(`${id}?fields=id,username&access_token=${user}`);
      if (account.id) {
        page = {name: '-', access_token: user, expires: true, instagram_business_account: account};
        if (account.username === settings.instagram.handle) break;
      }
    }
  }
  if (!page) {
    return fail('Instagram account nahi mila. Login mein Business portfolio aur Instagram account chuna tha? '
      + `(jaanch: ${notes.join(' | ')})`);
  }
  await env.STATE.put('memory:instagram', JSON.stringify({user_id: page.instagram_business_account.id,
    token: page.access_token, username: page.instagram_business_account.username, page: page.name,
    expires: page.expires ? Date.now() + 55 * 86400e3 : 0, connected: new Date().toISOString()}));
  await say(env, `✅ Instagram juda: @${page.instagram_business_account.username} (Page: ${page.name})`);
  return new Response('Instagram connected. Ab ye tab band kar sakte ho.', {headers: {'Content-Type': 'text/plain; charset=utf-8'}});
}

// ---------- pictures from Workers AI (free daily allowance) ----------
const IMAGE_MODELS = ['@cf/black-forest-labs/flux-1-schnell', '@cf/bytedance/stable-diffusion-xl-lightning',
  '@cf/lykon/dreamshaper-8-lcm'];

// How many pictures the free daily allowance gave and refused today (it resets at 05:30 IST, 00:00 UTC).
async function countImage(env, kind) {
  const key = `meter:image:${new Date().toISOString().slice(0, 10)}`;
  const meter = (await env.STATE.get(key, 'json')) || {ok: 0, failed: 0};
  meter[kind] += 1;
  await env.STATE.put(key, JSON.stringify(meter), {expirationTtl: 8 * DAY});
}

async function image(request, env) {
  if (!same(request.headers.get('Authorization'), `Bearer ${env.WORKER_SECRET}`)) return new Response(null, {status: 403});
  if (!env.AI) return json({error: 'Workers AI binding missing'}, 501);
  const {prompt} = await request.json().catch(() => ({}));
  if (!prompt) return json({error: 'prompt required'}, 400);
  const errors = [];
  for (const model of IMAGE_MODELS) {
    try {
      const result = model.includes('flux')
        ? await env.AI.run(model, {prompt: String(prompt).slice(0, 2000), steps: 8})
        : await env.AI.run(model, {prompt: String(prompt).slice(0, 1000), width: 768, height: 1344});
      if (result?.image) {
        const bytes = Uint8Array.from(atob(result.image), char => char.charCodeAt(0));
        await countImage(env, 'ok');
        return new Response(bytes, {headers: {'Content-Type': 'image/jpeg', 'X-Model': model}});
      }
      if (result instanceof ReadableStream || result instanceof Uint8Array || result instanceof ArrayBuffer) {
        await countImage(env, 'ok');
        return new Response(result, {headers: {'Content-Type': 'image/png', 'X-Model': model}});
      }
      errors.push(`${model}: no image`);
    } catch (error) {
      errors.push(`${model}: ${String(error.message || error).slice(0, 200)}`);
    }
  }
  await countImage(env, 'failed');
  return json({error: errors.join(' | ')}, 502);
}

// ---------- small notes for cloud jobs (story plans, learnings) ----------
// The list of items, for the hourly cloud cleanup (which copies are still needed).
async function jobsList(request, env) {
  if (!same(request.headers.get('Authorization'), `Bearer ${env.WORKER_SECRET}`)) return new Response(null, {status: 403});
  const list = await env.STATE.list({prefix: 'job:', limit: 1000});
  const jobs = (await Promise.all(list.keys.map(key => env.STATE.get(key.name, 'json')))).filter(Boolean)
    .map(({id, status, publish_at, run_id, updated}) => ({id, status, publish_at, run_id, updated}));
  return json({jobs});
}

// Delete a rejected item's cloud copy now instead of at the next hourly cleanup (best effort).
async function cleanSoon(env) {
  try {
    await dispatch(env, WORKFLOWS.cleanup, {id: 'cleanup'});
  } catch (error) {
    console.log(`cleanup dispatch failed: ${error.message || error}`);
  }
}

async function memory(request, env, url) {
  if (!same(request.headers.get('Authorization'), `Bearer ${env.WORKER_SECRET}`)) return new Response(null, {status: 403});
  const key = decodeURIComponent(url.pathname.slice('/memory/'.length));
  if (!/^[\w:.-]{1,120}$/.test(key)) return json({error: 'bad key'}, 400);
  if (request.method === 'GET') return json({value: await env.STATE.get(`memory:${key}`, 'json')});
  if (request.method === 'PUT') {
    const text = await request.text();
    if (text.length > 400_000) return json({error: 'too large'}, 413);
    JSON.parse(text);
    const days = Math.min(365, Math.max(1, Number(url.searchParams.get('days')) || 60));
    await env.STATE.put(`memory:${key}`, text, {expirationTtl: days * DAY});
    return json({ok: true});
  }
  return new Response(null, {status: 405});
}

// ---------- calendar tick (every 15 minutes) ----------
// A user token from Instagram connect lasts 60 days; swap it for a fresh one well before then.
async function renewInstagram(env, now) {
  const saved = await env.STATE.get('memory:instagram', 'json');
  if (!saved?.expires || saved.expires - now.getTime() > 10 * 86400e3 || !env.META_APP_SECRET) return;
  const fresh = await fetch(`${GRAPH}/oauth/access_token?grant_type=fb_exchange_token&client_id=${metaApp(env)}`
    + `&client_secret=${env.META_APP_SECRET}&fb_exchange_token=${saved.token}`).then(r => r.json()).catch(() => ({}));
  if (fresh.access_token) {
    await env.STATE.put('memory:instagram', JSON.stringify({...saved, token: fresh.access_token,
      expires: now.getTime() + 55 * 86400e3}));
  } else if (!saved.warned) {
    await env.STATE.put('memory:instagram', JSON.stringify({...saved, warned: true}));
    await say(env, '⚠️ Instagram token jaldi expire hoga aur khud renew nahi hua. /connect instagram dobara bhej do.');
  }
}

// ---------- hand-made films (owner, 2026-12-27: only these from now on) ----------
// The films in settings.youtube.films not given to any day yet, in order. A job made before this queue existed has
// no `film` of its own: its film is the one films/schedule.json names for that day.
const givenNow = new WeakMap();  // KV can show its old value for a moment after a write: never give one film twice
async function filmsLeft(env, conf) {
  const used = new Set([...await listOf(env, 'films:used'), ...(givenNow.get(env.STATE) || [])]);
  for (const [date, name] of Object.entries(filmDates)) {
    const job = await getJob(env, `yt-${date}-0`);
    if (job && !job.film && job.status !== 'failed') used.add(name);
  }
  return (conf.youtube.films || []).filter(name => !used.has(name));
}

// The slot with its film, or null when nothing may be made for it. Videos already made are never touched.
async function withFilm(env, conf, slot, job) {
  if (!conf.youtube.only_films || slot.platform !== 'youtube') return slot;
  if (slot.kind !== 'short') return null;
  if (job?.film) return {...slot, film: job.film};
  const [film] = await filmsLeft(env, conf);
  if (!film) return null;
  givenNow.set(env.STATE, [...(givenNow.get(env.STATE) || []), film]);
  await env.STATE.put('films:used', JSON.stringify([...new Set([...await listOf(env, 'films:used'), ...givenNow.get(env.STATE)])]));
  return {...slot, film};
}

const hasPack = async (env, id) => Boolean(await env.STATE.get(`memory:pack:${id}`));

// Keep finished videos ahead: a few times a day the nearest empty slots of the coming days are made. A film is
// only made once its script is completely written, so it can never hold up the daily Shorts.
async function fillStock(env, now, conf) {
  const {stock_days: days = 7, stock_hours: hours = [], stock_per_run: most = 1} = conf.youtube;
  const local = localParts(now, conf.timezone_offset_minutes);
  if (!hours.some(hour => isTickHour(now, hour, conf.timezone_offset_minutes))) return;
  const mark = `stock:${local.date}:${local.hour}`;
  if (await env.STATE.get(mark)) return;
  await env.STATE.put(mark, '1', {expirationTtl: 2 * DAY});
  let started = 0;
  for (let ahead = 1; ahead <= days && started < most; ahead += 1) {
    for (const slot of youtubeSlots(addDays(local.date, ahead), conf)) {
      if (started >= most) break;
      const job = await getJob(env, slot.id);
      const again = job?.status === 'failed' && job.stock_try !== local.date;
      if (job && !again) continue;
      if (!conf.youtube.only_films && slot.kind !== 'short' && !(await hasPack(env, slot.id))) continue;
      const ready = await withFilm(env, conf, slot, job);
      if (!ready) continue;
      await startJob(env, {...(job || {}), ...ready, source: 'schedule', attempt: 1, retries: 0, quota_retries: 0,
        publishing: false, stock_try: local.date}, WORKFLOWS.youtube);
      started += 1;
    }
  }
}

// One evening message: how many days of Shorts are safe on YouTube, and what needs the owner.
async function stockReport(env, now, conf) {
  const today = localParts(now, conf.timezone_offset_minutes).date;
  let safe = 0;
  const gaps = [];
  for (let ahead = 1; ahead <= (conf.youtube.stock_days || 7); ahead += 1) {
    const date = addDays(today, ahead);
    const shorts = youtubeSlots(date, conf).filter(slot => slot.kind === 'short');
    const jobs = await Promise.all(shorts.map(slot => getJob(env, slot.id)));
    if (shorts.length && jobs.every(job => ['scheduled', 'published'].includes(job?.status))) safe += 1;
    else gaps.push(date.slice(5));
  }
  const login = await youtubeWorks(env);
  const posted = (await Promise.all(youtubeSlots(today, conf).map(slot => getJob(env, slot.id)))).filter(job => job?.status === 'published');
  const next = (await Promise.all(youtubeSlots(addDays(today, 1), conf).map(slot => getJob(env, slot.id)))).filter(Boolean);
  const long = conf.youtube.long_film || {};
  const left = (await filmsLeft(env, conf)).length;
  const insta = await env.STATE.get('memory:insta-stock', 'json');
  const pictures = await env.STATE.get(`memory:pictures-${now.toISOString().slice(0, 10)}`, 'json');
  const seo = await env.STATE.get('memory:seo-note', 'json');
  const lines = [`📋 Aaj ka hisaab (${today.slice(8)}/${today.slice(5, 7)})`, '',
    `▶️ Aaj YouTube: ${posted.map(job => job.title || job.id).join(', ') || 'koi Short post nahi hui'}`,
    `▶️ Kal: ${next.map(job => `${job.title || job.id} (${job.status === 'scheduled' ? 'schedule ho gayi' : job.status})`).join(', ') || 'khaali'}`,
    `📦 Agle ${conf.youtube.stock_days || 7} din mein ${safe} din ki Shorts pakki.${gaps.length ? ` Khaali: ${gaps.join(', ')}.` : ''}`,
    ...(conf.youtube.only_films ? [`🎬 Bani hui films jo abhi kisi din par nahi lagi: ${left}.${left + safe < 3 ? ' ⚠️ Claude se nayi film banwao.' : ''}`] : []),
    ...(long.parts_total ? [`🎞️ Lambi video${long.title ? ` "${long.title}"` : ''}: ${long.parts_ready || 0}/${long.parts_total} hisse bane, lakshya ${long.date}.`] : []),
    `📸 Instagram stock: ${insta ? `${insta.ready}/${insta.need} photo taiyar` : 'abhi shuru nahi'}.${conf.instagram.live && conf.instagram.start_date ? '' : ' Posting band hai.'}`,
    ...(pictures ? [`🔋 Photo limit: aaj ${pictures.units} / ${pictures.limit} unit lage.`] : []),
    ...(seo?.line ? [`🔎 SEO: ${String(seo.line).replace(/\s+/g, ' ').slice(0, 400)}`] : []),
    ...(safe < 3 ? ['⚠️ Shorts ka stock 3 din se kam hai.'] : []), ...(login ? [`⚠️ ${login}`] : [])];
  await say(env, lines.join('\n'));
  // Owner, 2026-12-29: reels stay paused, but ask every day whether to start them.
  if (!conf.instagram.reel_daily) {
    await say(env, '🎭 Reels abhi band hain. Chalu karne ka kaam shuru karein?',
      [[{text: 'Haan, shuru karo', callback_data: 'reels:yes'}, {text: 'Abhi nahi', callback_data: 'reels:no'}]]);
  }
}

// A scheduled video whose time has come: confirm YouTube made it public, or release it if YouTube did not.
async function confirmScheduled(env, job, now) {
  const late = (now - new Date(job.publish_at)) / 60_000;
  if (late < 5) return;
  try {
    const privacy = await privacyOf(env, job.video_id);
    if (privacy === 'missing') {
      job.status = 'stopped';
      await putJob(env, job);
      return void await say(env, `⚠️ ${job.id} YouTube par nahi mila (shayad delete kiya gaya).`);
    }
    if (privacy !== 'public') {
      if (late < 30) return;
      await setPrivacy(env, job.video_id, 'public');
    }
    job.status = 'published';
    await putJob(env, job);
    await say(env, `🎉 Post ho gaya: ${job.title || job.id}\n${job.url || ''}`);
  } catch (error) {
    if (job.warned) return;
    job.warned = true;
    await putJob(env, job);
    await say(env, `⚠️ ${job.id}: post hua ya nahi, pata nahi chala (${error.message || error}).`);
  }
}

export async function tick(env, now = new Date()) {
  // Jobs waiting for an AI quota to refill run again when their time comes (autopilot or not).
  const conf = await cfg(env);
  const waiting = await env.STATE.list({prefix: 'job:'});
  for (const key of waiting.keys) {
    const job = await env.STATE.get(key.name, 'json');
    if (job?.status === 'waiting_retry' && new Date(job.retry_at) <= now) {
      if (conf.youtube.only_films && job.platform === 'youtube' && ['schedule', 'catchup'].includes(job.source) && !job.film && !job.publishing) {
        await putJob(env, {...job, status: 'failed', error: 'Old automatic Short, not made any more'});  // its day gets a film
        continue;
      }
      await startJob(env, job, job.publishing ? WORKFLOWS.publish : WORKFLOWS[job.platform]);
    }
  }
  await renewInstagram(env, now);
  const state = await runtime(env);
  if (!state.autopilot || state.paused) return;
  const settings = await cfg(env);  // eslint-disable-line no-shadow
  const offset = settings.timezone_offset_minutes;
  const tomorrow = addDays(localParts(now, offset).date, 1);
  await fillStock(env, now, settings);
  // Produce tomorrow's items in the afternoon so the 21:00 preview has them ready.
  if (isTickHour(now, settings.youtube.produce_hour, offset) && !(await env.STATE.get(`produced:${tomorrow}`))) {
    await env.STATE.put(`produced:${tomorrow}`, '1', {expirationTtl: 3 * DAY});
    for (const slot of [...youtubeSlots(tomorrow, settings), ...instagramSlots(tomorrow, settings)]) {
      if (await getJob(env, slot.id)) continue;
      if (settings.youtube.only_films && slot.platform === 'youtube') {
        const ready = await withFilm(env, settings, slot);
        if (ready) await startJob(env, {...ready, source: 'schedule', attempt: 1}, WORKFLOWS.youtube);
        else if (slot.kind === 'short') await say(env, `⚠️ ${slot.date} ke liye koi film taiyar nahi hai, us din Short nahi jayegi. Claude ke session mein nayi film banwao.`);
        continue;
      }
      if (['long', 'documentary'].includes(slot.kind) && !(await hasPack(env, slot.id))) {
        await say(env, `ℹ️ ${slot.date} ki lambi film ki script poori nahi hui, isliye us din film nahi jayegi. Short apne time par jayega.`);
        continue;
      }
      await startJob(env, {...slot, source: 'schedule', attempt: 1}, WORKFLOWS[slot.platform]);
    }
  }
  // Catch-up: a slot for today that was never produced (autopilot switched on late, Worker down) is made
  // now if there is still time to make it; its preview card comes as soon as it is ready.
  const today = localParts(now, offset).date;
  const LEAD_HOURS = {short: 2, long: 4, documentary: 5, photo: 1.5, story: 1.5};
  for (const slot of [...youtubeSlots(today, settings), ...instagramSlots(today, settings)]) {
    const hoursLeft = (new Date(slot.publish_at) - now) / 3600_000;
    if (hoursLeft < (LEAD_HOURS[slot.kind] || 3) || await getJob(env, slot.id)) continue;
    if (!settings.youtube.only_films && ['long', 'documentary'].includes(slot.kind) && !(await hasPack(env, slot.id))) continue;
    if (await env.STATE.get(`catchup:${slot.id}`)) continue;
    const ready = await withFilm(env, settings, slot);
    if (!ready) continue;
    await env.STATE.put(`catchup:${slot.id}`, '1', {expirationTtl: 2 * DAY});
    await startJob(env, {...ready, source: 'catchup', attempt: 1}, WORKFLOWS[slot.platform]);
  }
  // 21:00 preview cards for tomorrow.
  if (isTickHour(now, settings.youtube.preview_hour, offset) && !(await env.STATE.get(`previewed:${tomorrow}`))) {
    await env.STATE.put(`previewed:${tomorrow}`, '1', {expirationTtl: 3 * DAY});
    for (const slot of [...youtubeSlots(tomorrow, settings), ...instagramSlots(tomorrow, settings)]) {
      const job = await getJob(env, slot.id);
      if (['ready', 'scheduled'].includes(job?.status)) await previewCard(env, job);
      else if (job) await say(env, `⏳ ${slot.id} abhi ${job.status} hai.`);
    }
    await stockReport(env, now, settings);
  }
  // Publish whatever is due: YouTube unless stopped, Instagram only when approved.
  const list = await env.STATE.list({prefix: 'job:'});
  for (const key of list.keys) {
    const job = await env.STATE.get(key.name, 'json');
    if (!job?.publish_at || new Date(job.publish_at) > now) continue;
    if (job.status === 'scheduled') await confirmScheduled(env, job, now);
    if (job.status !== 'ready') continue;
    if (!needsApproval(job) || job.approved) await publishJob(env, job);
  }
  // Weekly audit, Sunday 23:00 local.
  const local = localParts(now, offset);
  if (local.weekday === 'sun' && isTickHour(now, 23, offset) && !(await env.STATE.get(`audit:${local.date}`))) {
    await env.STATE.put(`audit:${local.date}`, '1', {expirationTtl: 8 * DAY});
    await startJob(env, {id: `audit-${local.date}`, platform: 'audit', kind: 'audit'}, WORKFLOWS.audit);
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === '/telegram' && request.method === 'POST') return telegram(request, env);
    if (url.pathname === '/job' && request.method === 'POST') return jobReport(request, env);
    if (url.pathname.startsWith('/media')) return media(request, env, url);
    if (url.pathname.startsWith('/memory/')) return memory(request, env, url);
    if (url.pathname === '/jobs' && request.method === 'GET') return jobsList(request, env);
    if (url.pathname === '/image' && request.method === 'POST') return image(request, env);
    if (url.pathname === '/oauth/google' && request.method === 'GET') return googleCallback(env, url);
    if (url.pathname === '/oauth/meta' && request.method === 'GET') return metaCallback(env, url);
    if (url.pathname === '/app' && request.method === 'GET') {
      return new Response(APP_HTML, {headers: {'Content-Type': 'text/html; charset=utf-8'}});
    }
    if (url.pathname === '/app/api' && request.method === 'POST') {
      env.PUBLIC_ORIGIN = url.origin;
      return appApi(request, env, {cfg, recentJobs, listOf, runtime, decide, redo, act, applyChange, suggestions,
        getJob, settings});
    }
    if (['/', '/privacy', '/terms'].includes(url.pathname) && request.method === 'GET') {
      return new Response(PAGES[url.pathname], {headers: {'Content-Type': 'text/html; charset=utf-8'}});
    }
    if (url.pathname === '/health') return json({ok: true, autopilot: (await runtime(env)).autopilot});
    return new Response('Not found', {status: 404});
  },
  async scheduled(event, env, ctx) {
    ctx.waitUntil(tick(env, new Date(event.scheduledTime)));
  },
};
