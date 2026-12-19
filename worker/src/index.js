// Creator Autopilot brain: Telegram bot, job state, calendar and GitHub job dispatch.
import settings from '../../config/settings.json' with {type: 'json'};
import {addDays, instagramSlots, isSensitive, isTickHour, localParts, parseMake, youtubeSlots} from './schedule.js';

const WORKFLOWS = {
  test: 'hello.yml',
  youtube: 'youtube.yml',
  instagram: 'instagram.yml',
  publish: 'publish.yml',
  audit: 'audit.yml',
};
const DAY = 86_400;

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

async function dispatch(env, workflow, job) {
  const token = await githubToken(env);
  if (!token) throw new Error('No GitHub token configured.');
  const response = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/${workflow}/dispatches`, {
    method: 'POST',
    headers: {Accept: 'application/vnd.github+json', 'User-Agent': 'creator-autopilot', Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json'},
    body: JSON.stringify({ref: 'main', inputs: {job: job.id, payload: JSON.stringify(job)}}),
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
  '/refs — saved reference links, photos, voice, videos',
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
    const plan = [today, addDays(today, 1)].flatMap(date => youtubeSlots(date, settings))
      .map(slot => `• ${slot.date} ${slot.time} — ${slot.kind} (story ${slot.story})`).join('\n');
    const list = await env.STATE.list({prefix: 'job:', limit: 50});
    const jobs = (await Promise.all(list.keys.map(key => env.STATE.get(key.name, 'json')))).filter(Boolean)
      .sort((a, b) => (b.updated || '').localeCompare(a.updated || '')).slice(0, 6)
      .map(job => `• ${job.id}: ${job.status}${job.topic ? ` — ${job.topic.slice(0, 40)}` : ''}`).join('\n');
    return say(env, `Autopilot: ${state.autopilot ? 'ON' : 'OFF'}\n\nYouTube plan:\n${plan || '—'}\n\nHaal ki jobs:\n${jobs || '—'}`);
  }
  if (/^\/connect\s+youtube/i.test(text)) return say(env, await connectLink(env, env.PUBLIC_ORIGIN));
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
  return say(env, HELP);
}

async function onButton(env, callback) {
  const [action, id] = (callback.data || '').split(':');
  const job = id && await getJob(env, id);
  await tg(env, 'answerCallbackQuery', {callback_query_id: callback.id});
  if (!job) return say(env, 'Ye job ab maujood nahi hai.');
  if (action === 'stop') {
    job.status = 'stopped';
    await putJob(env, job);
    return say(env, `⏹️ ${job.id} roka gaya. Post nahi hoga.`);
  }
  if (action === 'ok' || action === 'go') {
    job.approved = true;
    if (action === 'go') job.publish_at = new Date().toISOString();
    await putJob(env, job);
    const due = new Date(job.publish_at || 0) <= new Date();
    if (job.status === 'ready' && due) await publishJob(env, job);
    return say(env, `✅ ${job.id} approve. ${job.status !== 'ready' && job.status !== 'publishing'
      ? 'Banne ke baad post hoga.' : due ? 'Ab post ho raha hai.' : 'Time pe post hoga.'}`);
  }
  if (action === 'redo') {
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
  return null;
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
function needsApproval(job) {
  return Boolean(settings.review_mode) || job.platform === 'instagram' || Boolean(job.sensitive);
}

async function previewCard(env, job) {
  const at = job.publish_at ? new Date(job.publish_at).toLocaleString('en-IN', {timeZone: 'Asia/Kolkata'}) : 'abhi';
  const approval = needsApproval(job);
  const head = `${job.platform === 'youtube' ? '▶️ YouTube' : '📸 Instagram'} ${job.kind}: ${job.title || job.topic || ''}`;
  const body = `${head}\n${job.preview_url ? `Preview: ${job.preview_url}\n` : 'Preview upar bheja hai.\n'}Post time: ${at}\n` +
    (approval ? 'Approve karoge tabhi post hoga.' : 'Kuch na karo to apne time pe post ho jayega.');
  const buttons = approval
    ? [[{text: '✅ Approve', callback_data: `ok:${job.id}`}, {text: '🔁 Dobara banao', callback_data: `redo:${job.id}`}]]
    : [[{text: '⏹️ Rok do', callback_data: `stop:${job.id}`}, {text: '🚀 Abhi post', callback_data: `go:${job.id}`}]];
  return say(env, body, buttons);
}

async function publishJob(env, job) {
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
  if (message) job.message = message;
  await putJob(env, job);
  if (status === 'ready') {
    const due = !job.publish_at || new Date(job.publish_at) <= new Date();
    if (job.platform === 'test') await say(env, `🧪 Test pass: ${message}`);
    else if (due && (!needsApproval(job) || job.approved)) await publishJob(env, job);
    // Scheduled items get their card from the 21:00 tick (or now, if that already passed).
    else if (job.source === 'telegram' || due || job.attempt > 1 || await env.STATE.get(`previewed:${job.date}`)) {
      await previewCard(env, job);
    }
  } else if (status === 'failed') {
    job.retries = (job.retries || 0) + 1;
    const workflow = job.publishing ? WORKFLOWS.publish : WORKFLOWS[job.platform];
    if (job.retries <= 1 && workflow && !/^Locked|Locked:/.test(message || '')) {
      await putJob(env, job);
      await startJob(env, job, workflow);
      await say(env, `🔧 ${job.id} fail hua (${(message || '').slice(0, 160)}). Apne aap dobara chala raha hoon.`);
    } else {
      await say(env, `❌ ${job.id} do baar fail: ${message || 'unknown error'}\nMain code dekh ke theek karunga; tab tak ye item skip.`);
    }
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

// ---------- pictures from Workers AI (free daily allowance) ----------
const IMAGE_MODELS = ['@cf/black-forest-labs/flux-1-schnell', '@cf/bytedance/stable-diffusion-xl-lightning',
  '@cf/lykon/dreamshaper-8-lcm'];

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
        return new Response(bytes, {headers: {'Content-Type': 'image/jpeg', 'X-Model': model}});
      }
      if (result instanceof ReadableStream || result instanceof Uint8Array || result instanceof ArrayBuffer) {
        return new Response(result, {headers: {'Content-Type': 'image/png', 'X-Model': model}});
      }
      errors.push(`${model}: no image`);
    } catch (error) {
      errors.push(`${model}: ${String(error.message || error).slice(0, 200)}`);
    }
  }
  return json({error: errors.join(' | ')}, 502);
}

// ---------- small notes for cloud jobs (story plans, learnings) ----------
async function memory(request, env, url) {
  if (!same(request.headers.get('Authorization'), `Bearer ${env.WORKER_SECRET}`)) return new Response(null, {status: 403});
  const key = decodeURIComponent(url.pathname.slice('/memory/'.length));
  if (!/^[\w:.-]{1,120}$/.test(key)) return json({error: 'bad key'}, 400);
  if (request.method === 'GET') return json({value: await env.STATE.get(`memory:${key}`, 'json')});
  if (request.method === 'PUT') {
    const text = await request.text();
    if (text.length > 100_000) return json({error: 'too large'}, 413);
    JSON.parse(text);
    const days = Math.min(365, Math.max(1, Number(url.searchParams.get('days')) || 60));
    await env.STATE.put(`memory:${key}`, text, {expirationTtl: days * DAY});
    return json({ok: true});
  }
  return new Response(null, {status: 405});
}

// ---------- calendar tick (every 15 minutes) ----------
export async function tick(env, now = new Date()) {
  const state = await runtime(env);
  if (!state.autopilot || state.paused) return;
  const offset = settings.timezone_offset_minutes;
  const tomorrow = addDays(localParts(now, offset).date, 1);
  // Produce tomorrow's items in the afternoon so the 21:00 preview has them ready.
  if (isTickHour(now, settings.youtube.produce_hour, offset) && !(await env.STATE.get(`produced:${tomorrow}`))) {
    await env.STATE.put(`produced:${tomorrow}`, '1', {expirationTtl: 3 * DAY});
    for (const slot of [...youtubeSlots(tomorrow, settings), ...instagramSlots(tomorrow, settings)]) {
      if (await getJob(env, slot.id)) continue;
      await startJob(env, {...slot, source: 'schedule', attempt: 1}, WORKFLOWS[slot.platform]);
    }
  }
  // 21:00 preview cards for tomorrow.
  if (isTickHour(now, settings.youtube.preview_hour, offset) && !(await env.STATE.get(`previewed:${tomorrow}`))) {
    await env.STATE.put(`previewed:${tomorrow}`, '1', {expirationTtl: 3 * DAY});
    for (const slot of [...youtubeSlots(tomorrow, settings), ...instagramSlots(tomorrow, settings)]) {
      const job = await getJob(env, slot.id);
      if (job?.status === 'ready') await previewCard(env, job);
      else if (job) await say(env, `⏳ ${slot.id} abhi ${job.status} hai.`);
    }
  }
  // Publish whatever is due: YouTube unless stopped, Instagram only when approved.
  const list = await env.STATE.list({prefix: 'job:'});
  for (const key of list.keys) {
    const job = await env.STATE.get(key.name, 'json');
    if (!job || job.status !== 'ready' || !job.publish_at || new Date(job.publish_at) > now) continue;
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
    if (url.pathname === '/image' && request.method === 'POST') return image(request, env);
    if (url.pathname === '/oauth/google' && request.method === 'GET') return googleCallback(env, url);
    if (url.pathname === '/health') return json({ok: true, autopilot: (await runtime(env)).autopilot});
    return new Response('Creator Autopilot', {status: 200});
  },
  async scheduled(event, env, ctx) {
    ctx.waitUntil(tick(env, new Date(event.scheduledTime)));
  },
};
