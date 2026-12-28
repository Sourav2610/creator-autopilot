import assert from 'node:assert/strict';
import {test} from 'node:test';
import settings from '../../config/settings.json' with {type: 'json'};
import {instagramSlots, localParts, parseMake, youtubeSlots} from '../src/schedule.js';
import worker, {tick} from '../src/index.js';

// The repository ships in review mode; these tests cover the live behaviour, plus one review-mode test.
settings.review_mode = false;
settings.youtube.only_films = false;  // the film queue has its own test at the end
const instagramPaused = settings.instagram.paused;
const startDate = settings.instagram.start_date;
settings.instagram.start_date = '2026-12-01';
settings.instagram.paused = false;  // the tests check Instagram as it works when switched back on

const IST = 330;
// Cloudflare Workers provide crypto.subtle.timingSafeEqual; Node does not.
crypto.subtle.timingSafeEqual ??= (a, b) => a.length === b.length && a.every((value, i) => value === b[i]);

// Instagram is paused by the owner (2026-12-21); the tests below check its slots as they work once it is back on.
test('a paused Instagram makes no jobs', () => {
  assert.equal(instagramPaused, false);  // owner, 2026-12-27: a photo and a story every day again, only his own face
  assert.equal(settings.instagram.reel_daily, false);  // Instagram and YouTube stay separate: no story reels
  assert.equal(settings.instagram.live, false);  // until he says so
  assert.deepEqual(instagramSlots('2026-12-25', {...settings, instagram: {...settings.instagram, paused: true}}), []);
});

test('Instagram makes nothing before the owner has a full week and a start date', () => {
  assert.equal(startDate, null);
  for (const start of [null, '2027-01-05']) {
    assert.deepEqual(instagramSlots('2027-01-04', {...settings, instagram: {...settings.instagram, start_date: start}}), []);
  }
  assert.equal(instagramSlots('2027-01-05', {...settings, instagram: {...settings.instagram, start_date: '2027-01-05'}}).length, 2);
});

test('weekly YouTube plan matches the agreed cadence', () => {
  // 2026-12-21 is a Monday.
  const week = ['2026-12-21', '2026-12-22', '2026-12-23', '2026-12-24', '2026-12-25', '2026-12-26', '2026-12-27']
    .map(date => youtubeSlots(date, settings).map(slot => `${slot.kind}${slot.story}`).join('+'));
  assert.deepEqual(week, ['shortA', 'shortA', 'shortA', 'shortB', 'shortB', 'shortB', 'shortC']);  // owner, 2026-12-23: Shorts only until the weekly film starts
  assert.deepEqual(youtubeSlots('2027-01-10', settings).map(s => s.kind), ['short']);
  assert.deepEqual(youtubeSlots('2027-01-17', settings).map(s => [s.id, s.kind]), [['yt-2027-01-17-0', 'short'], ['yt-2027-01-17-1', 'long']]);
  const [wedShort] = youtubeSlots('2026-12-23', settings);
  assert.equal(wedShort.publish_at, '2026-12-23T13:30:00.000Z'); // 19:00 IST
});

test('Instagram: a weekday-themed post at 09:00 IST and a story at 19:00 IST', () => {
  const off = {...settings, instagram: {...settings.instagram, story: false}};
  assert.deepEqual(instagramSlots('2026-12-21', off).map(s => s.kind), ['photo']);  // a story only when switched on
  const withStory = {...settings, instagram: {...settings.instagram, story: true}};
  const [post, story] = instagramSlots('2026-12-21', withStory);  // a Monday
  assert.equal(post.kind, 'photo');
  assert.equal(post.id, 'ig-2026-12-21-0');
  assert.ok(post.theme);
  assert.equal(post.publish_at, '2026-12-21T03:30:00.000Z');
  assert.equal(story.kind, 'story');
  assert.equal(story.id, 'ig-2026-12-21-1');
  assert.equal(story.publish_at, '2026-12-21T13:30:00.000Z');
  assert.notEqual(instagramSlots('2026-12-22', settings)[0].theme, post.theme);
});

test('Instagram: one stage reel a day at 20:00 IST, topic rotating daily', () => {
  const reels = {...settings, instagram: {...settings.instagram, daily: 'reel'}};
  const a = instagramSlots('2026-12-21', reels)[0];
  const b = instagramSlots('2026-12-22', reels)[0];
  assert.equal(a.kind, 'reel');
  assert.notEqual(a.topic, b.topic);
  assert.equal(a.publish_at, '2026-12-21T14:30:00.000Z');
});

test('Instagram photo days still rotate themes at 09:00 IST', () => {
  const photo = {...settings, instagram: {...settings.instagram, daily: 'photo'}};
  const a = instagramSlots('2026-12-21', photo)[0];
  const b = instagramSlots('2026-12-22', photo)[0];
  assert.notEqual(a.theme, b.theme);
  assert.equal(a.publish_at, '2026-12-21T03:30:00.000Z');
});

test('/banao parses kind, topic and time', () => {
  const now = new Date('2026-12-19T15:00:00Z'); // 20:30 IST Saturday
  assert.deepEqual(parseMake('/banao 26/11 ki kahani', now, IST),
    {platform: 'youtube', kind: 'short', topic: '26/11 ki kahani', publish_at: null});
  assert.equal(parseMake('/banao long Osama ka ant @kal 20:30', now, IST).publish_at, '2026-12-20T15:00:00.000Z');
  assert.equal(parseMake('/banao doc Ram Mandir @21:00', now, IST).publish_at, '2026-12-19T15:30:00.000Z');
  assert.equal(parseMake('/banao short sona @10:00', now, IST).publish_at, '2026-12-20T04:30:00.000Z'); // past -> tomorrow
  assert.equal(parseMake('/banao reel barish', now, IST).platform, 'instagram');
  assert.equal(parseMake('/banao', now, IST), null);
  assert.equal(localParts(now, IST).hour, 20);
});

// ---------- Worker with fake KV, Telegram and GitHub ----------
function fakeEnv() {
  const store = new Map();
  const STATE = {
    async get(key, type) { const v = store.get(key); return v === undefined ? null : type === 'json' ? JSON.parse(v.value) : v.value; },
    async getWithMetadata(key) { const v = store.get(key); return {value: v?.value ?? null, metadata: v?.metadata}; },
    async put(key, value, opts = {}) { store.set(key, {value, metadata: opts.metadata}); },
    async delete(key) { store.delete(key); },
    async list({prefix}) { return {keys: [...store.keys()].filter(k => k.startsWith(prefix)).map(name => ({name}))}; },
  };
  return {STATE, store, TELEGRAM_BOT_TOKEN: 't', TELEGRAM_OWNER_ID: '42', TELEGRAM_WEBHOOK_SECRET: 'hook-secret',
    WORKER_SECRET: 'w'.repeat(32), GITHUB_TOKEN: 'gh', GITHUB_REPO: 'me/creator-autopilot'};
}

function capture() {
  const calls = [];
  globalThis.fetch = async (url, init = {}) => {
    calls.push({url: String(url), body: typeof init.body === 'string' ? JSON.parse(init.body) : null});
    if (String(url).includes('api.telegram.org')) return new Response(JSON.stringify({ok: true, result: {}}));
    return new Response(null, {status: 204});
  };
  return calls;
}

const tgUpdate = (env, update) => worker.fetch(new Request('https://w.dev/telegram', {
  method: 'POST', headers: {'X-Telegram-Bot-Api-Secret-Token': env.TELEGRAM_WEBHOOK_SECRET}, body: JSON.stringify(update),
}), env);
const msg = text => ({message: {text, from: {id: 42}, chat: {id: 42, type: 'private'}}});

test('rejects Telegram calls without the secret and ignores strangers', async () => {
  const env = fakeEnv();
  const calls = capture();
  const bad = await worker.fetch(new Request('https://w.dev/telegram', {method: 'POST', body: '{}'}), env);
  assert.equal(bad.status, 403);
  await tgUpdate(env, {message: {text: '/test', from: {id: 7}, chat: {id: 7, type: 'private'}}});
  assert.equal(calls.length, 0);
});

test('/banao dispatches a YouTube job and on-demand ready auto-publishes', async () => {
  const env = fakeEnv();
  const calls = capture();
  await tgUpdate(env, msg('/banao sone ka bhav kyun gira'));
  const dispatch = calls.find(c => c.url.includes('/workflows/youtube.yml/dispatches'));
  assert.ok(dispatch, 'youtube workflow dispatched');
  const id = dispatch.body.inputs.job;
  const report = await worker.fetch(new Request('https://w.dev/job', {method: 'POST',
    headers: {Authorization: `Bearer ${env.WORKER_SECRET}`}, body: JSON.stringify({job: id, status: 'ready', title: 'T'})}), env);
  assert.equal(report.status, 200);
  assert.ok(calls.some(c => c.url.includes('/workflows/publish.yml/dispatches')), 'publish dispatched');
});

test('sensitive topic waits for approval instead of auto-posting', async () => {
  const env = fakeEnv();
  const calls = capture();
  await tgUpdate(env, msg('/banao Mumbai 26/11 terror attack'));
  const id = calls.find(c => c.url.includes('youtube.yml')).body.inputs.job;
  await worker.fetch(new Request('https://w.dev/job', {method: 'POST',
    headers: {Authorization: `Bearer ${env.WORKER_SECRET}`}, body: JSON.stringify({job: id, status: 'ready'})}), env);
  assert.ok(!calls.some(c => c.url.includes('publish.yml')), 'not published');
  const card = calls.filter(c => c.url.includes('sendMessage')).at(-1).body;
  assert.equal(card.reply_markup.inline_keyboard[0][0].callback_data, `ok:${id}`);
});

test('Instagram: three rejections then asks for a brief, brief restarts the job', async () => {
  const env = fakeEnv();
  const calls = capture();
  await env.STATE.put('job:ig-1', JSON.stringify({id: 'ig-1', platform: 'instagram', kind: 'photo', status: 'ready', attempt: 1}));
  const press = data => tgUpdate(env, {callback_query: {id: 'c', data, from: {id: 42}}});
  await press('redo:ig-1');
  await press('redo:ig-1');
  assert.equal(calls.filter(c => c.url.includes('instagram.yml')).length, 2);
  await press('redo:ig-1');
  assert.equal(JSON.parse(env.store.get('job:ig-1').value).status, 'needs_brief');
  await tgUpdate(env, msg('Thar ke saath sunset, black jacket'));
  const restarted = JSON.parse(env.store.get('job:ig-1').value);
  assert.equal(restarted.brief, 'Thar ke saath sunset, black jacket');
  assert.equal(calls.filter(c => c.url.includes('instagram.yml')).length, 3);
});

test('late approval publishes immediately; tick publishes due YouTube unless stopped', async () => {
  const env = fakeEnv();
  const calls = capture();
  const past = new Date(Date.now() - 3600_000).toISOString();
  await env.STATE.put('memory:overrides', JSON.stringify({instagram: {live: true}}));  // after "live karo"
  await env.STATE.put('job:ig-2', JSON.stringify({id: 'ig-2', platform: 'instagram', status: 'ready', publish_at: past}));
  await tgUpdate(env, {callback_query: {id: 'c', data: 'ok:ig-2', from: {id: 42}}});
  assert.equal(calls.filter(c => c.url.includes('publish.yml')).length, 1);

  await env.STATE.put('runtime', JSON.stringify({autopilot: true}));
  const due = '2026-12-19T08:00:00Z';
  await env.STATE.put('job:yt-a', JSON.stringify({id: 'yt-a', platform: 'youtube', status: 'ready', publish_at: due}));
  await env.STATE.put('job:yt-b', JSON.stringify({id: 'yt-b', platform: 'youtube', status: 'stopped', publish_at: due}));
  await env.STATE.put('job:ig-3', JSON.stringify({id: 'ig-3', platform: 'instagram', status: 'ready', publish_at: due}));
  await tick(env, new Date('2026-12-19T09:20:00Z')); // 14:50 IST, nothing else due
  const published = calls.filter(c => c.url.includes('publish.yml')).map(c => c.body.inputs.job);
  assert.deepEqual(published.slice(1), ['yt-a']);
});

test('afternoon tick produces tomorrow once; media expires', async () => {
  const env = fakeEnv();
  const calls = capture();
  await env.STATE.put('runtime', JSON.stringify({autopilot: true}));
  const t = new Date('2026-12-22T10:31:00Z'); // Tue 16:01 IST -> Wednesday slots
  await tick(env, t);
  await tick(env, t);
  const jobs = calls.filter(c => c.url.includes('/dispatches')).map(c => c.body.inputs.job);
  // Tomorrow's three items (Short, post, story), plus the catch-up of today's 19:00 Short and 19:00 story; each once.
  assert.deepEqual(jobs, ['yt-2026-12-23-0', 'ig-2026-12-23-0', 'ig-2026-12-23-1',
    'yt-2026-12-22-0', 'ig-2026-12-22-1']);

  const up = await worker.fetch(new Request('https://w.dev/media?hours=24', {method: 'POST',
    headers: {Authorization: `Bearer ${env.WORKER_SECRET}`, 'Content-Type': 'image/jpeg'}, body: new Uint8Array([1, 2, 3])}), env);
  const {url} = await up.json();
  const got = await worker.fetch(new Request(url), env);
  assert.equal(got.headers.get('Content-Type'), 'image/jpeg');
  assert.equal((await got.arrayBuffer()).byteLength, 3);
});

test('review mode: ready items only get a card, nothing publishes without approval', async () => {
  settings.review_mode = true;
  settings.youtube.auto_post = false;
  try {
    const env = fakeEnv();
    const calls = capture();
    await env.STATE.put('runtime', JSON.stringify({autopilot: true}));
    const due = '2026-12-19T08:00:00Z';
    await env.STATE.put('job:yt-r', JSON.stringify({id: 'yt-r', platform: 'youtube', status: 'ready', publish_at: due}));
    await tick(env, new Date('2026-12-19T09:20:00Z'));
    assert.equal(JSON.parse(await env.STATE.get('job:yt-r')).status, 'ready');
    assert.equal(calls.filter(c => c.url.includes('publish.yml')).length, 0);
  } finally {
    settings.youtube.auto_post = true;
    settings.review_mode = false;
  }
});

const jobReportCall = (env, body) => worker.fetch(new Request('https://w.dev/job', {
  method: 'POST', headers: {Authorization: `Bearer ${env.WORKER_SECRET}`}, body: JSON.stringify(body),
}), env);

test('a failed job is retried once automatically, then reported', async () => {
  const env = fakeEnv();
  const calls = capture();
  await env.STATE.put('job:yt-f', JSON.stringify({id: 'yt-f', platform: 'youtube', status: 'queued'}));
  await jobReportCall(env, {job: 'yt-f', status: 'failed', message: 'boom'});
  assert.equal(calls.filter(c => c.url.includes('youtube.yml')).length, 1);
  await jobReportCall(env, {job: 'yt-f', status: 'failed', message: 'boom again'});
  assert.equal(calls.filter(c => c.url.includes('youtube.yml')).length, 1);
  assert.ok(calls.some(c => c.body?.text?.includes('do baar fail')));
});

test('photos and voice notes sent to the bot are saved as private references', async () => {
  const env = fakeEnv();
  capture();
  const base = {from: {id: 42}, chat: {id: 42, type: 'private'}};
  await tgUpdate(env, {message: {...base, photo: [{file_id: 'small'}, {file_id: 'big'}]}});
  await tgUpdate(env, {message: {...base, voice: {file_id: 'v1'}}});
  assert.deepEqual(JSON.parse(await env.STATE.get('memory:face_refs')), ['big']);
  assert.deepEqual(JSON.parse(await env.STATE.get('memory:voice_refs')), ['v1']);
});

test('links and videos sent to the bot are saved as references', async () => {
  const env = fakeEnv();
  capture();
  const base = {from: {id: 42}, chat: {id: 42, type: 'private'}};
  await tgUpdate(env, {message: {...base, text: 'ye style dekho https://www.instagram.com/reel/abc https://youtu.be/xyz'}});
  await tgUpdate(env, {message: {...base, video: {file_id: 'vid1'}}});
  const refs = JSON.parse(await env.STATE.get('memory:references'));
  assert.deepEqual(refs.map(r => r.kind), ['instagram', 'youtube']);
  assert.deepEqual(JSON.parse(await env.STATE.get('memory:bg_videos')), ['vid1']);
});

test('a locked Instagram photo is not retried', async () => {
  const env = fakeEnv();
  const calls = capture();
  await env.STATE.put('job:ig-l', JSON.stringify({id: 'ig-l', platform: 'instagram', status: 'publishing', publishing: true}));
  await jobReportCall(env, {job: 'ig-l', status: 'failed', message: 'Locked: this photo does not use the owner face'});
  assert.equal(calls.filter(c => c.url.includes('publish.yml')).length, 0);
});

test('/banao keeps source links apart from the topic', async () => {
  const env = fakeEnv();
  const calls = capture();
  await tgUpdate(env, msg('/banao Sumitra punarjanm case https://example.org/a https://example.org/b'));
  const dispatch = calls.find(c => c.url.includes('youtube.yml'));
  const payload = JSON.parse(dispatch.body.inputs.payload);
  assert.equal(payload.topic.includes('http'), false);
  assert.deepEqual(payload.sources, ['https://example.org/a', 'https://example.org/b']);
});

test('approved Instagram items wait unposted until Instagram is live', async () => {
  const env = fakeEnv();
  const calls = capture();
  await env.STATE.put('runtime', JSON.stringify({autopilot: true}));
  const due = '2026-12-19T08:00:00Z';
  await env.STATE.put('job:ig-2026-12-19-0', JSON.stringify({id: 'ig-2026-12-19-0', platform: 'instagram',
    status: 'ready', approved: true, publish_at: due}));
  await tick(env, new Date('2026-12-19T09:20:00Z'));
  await tick(env, new Date('2026-12-19T09:35:00Z'));
  assert.equal(calls.filter(c => c.url.includes('publish.yml')).length, 0);
  assert.equal(JSON.parse(await env.STATE.get('job:ig-2026-12-19-0')).status, 'waiting_live');
});

test('festival days get a festival post and story', () => {
  // daily reels are off since 2026-12-21 (owner: one post, one story, one Short a day); the reel slot still works when on
  assert.deepEqual(instagramSlots('2026-12-25', settings).map(s => s.kind), ['photo', 'story']);
  const on = {...settings, instagram: {...settings.instagram, reel_daily: true}};
  const slots = instagramSlots('2026-12-25', on);
  assert.deepEqual(slots.map(s => s.kind), ['photo', 'story', 'reel']);
  assert.equal(slots[0].theme, 'Christmas');
  assert.equal(instagramSlots('2026-12-24', {...on, instagram: {...on.instagram, story: false}}).length, 2);
  // the daily reel takes the owner's chosen look (doodle only since 2026-12-21); with two looks it alternates
  assert.equal(slots[2].look_style, settings.instagram.reel_looks[0]);
  const two = {...on, instagram: {...on.instagram, reel_looks: ['doodle', 'stage']}};
  assert.notEqual(instagramSlots('2026-12-24', two)[2].look_style, instagramSlots('2026-12-23', two)[2].look_style);
  assert.equal(slots[2].publish_at, '2026-12-25T14:30:00.000Z');
});

// ---------- YouTube stock: finished videos wait on YouTube itself ----------
function withYouTube(env, privacy = 'private') {
  Object.assign(env, {YT_CLIENT_ID: 'i', YT_CLIENT_SECRET: 's'});
  env.store.set('memory:google', {value: JSON.stringify({refresh_token: 'r'})});
  const calls = capture();
  const base = globalThis.fetch;
  globalThis.fetch = async (url, init = {}) => {
    if (String(url).includes('oauth2.googleapis.com')) return new Response(JSON.stringify({access_token: 'a'}));
    const reply = await base(url, init);
    return String(url).includes('youtube/v3/videos?part=status&id=')
      ? new Response(JSON.stringify({items: [{status: {privacyStatus: privacy}}]})) : reply;
  };
  return calls;
}
const jobOf = (env, id) => JSON.parse(env.store.get(`job:${id}`).value);
const updates = calls => calls.filter(c => c.url.endsWith('videos?part=status')).map(c => c.body.status);

test('a finished future Short goes to YouTube at once and is confirmed when its time comes', async () => {
  settings.review_mode = true;  // YouTube posts by itself even while Instagram is in review
  try {
    const env = fakeEnv();
    const calls = withYouTube(env, 'public');
    await env.STATE.put('runtime', JSON.stringify({autopilot: true}));
    const at = '2027-03-02T13:30:00.000Z';
    await env.STATE.put('job:yt-2027-03-02-0', JSON.stringify({id: 'yt-2027-03-02-0', platform: 'youtube', kind: 'short',
      date: '2027-03-02', source: 'schedule', publish_at: at, topic: 'Purana rahasya'}));
    await jobReportCall(env, {job: 'yt-2027-03-02-0', status: 'ready', title: 'T'});
    assert.equal(calls.filter(c => c.url.includes('publish.yml')).length, 1);
    await jobReportCall(env, {job: 'yt-2027-03-02-0', status: 'scheduled', video_id: 'v1', url: 'u'});
    await tick(env, new Date('2027-03-02T12:45:00Z'));
    assert.equal(jobOf(env, 'yt-2027-03-02-0').status, 'scheduled');
    await tick(env, new Date('2027-03-02T13:45:00Z'));
    assert.equal(jobOf(env, 'yt-2027-03-02-0').status, 'published');
  } finally {
    settings.review_mode = false;
  }
});

test('stop works on a scheduled video, and while its upload is still running', async () => {
  const env = fakeEnv();
  const calls = withYouTube(env);
  const press = data => tgUpdate(env, {callback_query: {id: 'c', data, from: {id: 42}}});
  const job = {platform: 'youtube', kind: 'short', publish_at: '2099-01-01T13:30:00Z', video_id: 'v2', url: 'u'};
  await env.STATE.put('job:yt-s', JSON.stringify({...job, id: 'yt-s', status: 'scheduled'}));
  await press('stop:yt-s');
  assert.equal(updates(calls)[0].privacyStatus, 'private');
  assert.equal(jobOf(env, 'yt-s').status, 'stopped');
  await env.STATE.put('job:yt-u', JSON.stringify({...job, id: 'yt-u', status: 'publishing'}));
  await press('stop:yt-u');
  await jobReportCall(env, {job: 'yt-u', status: 'scheduled', video_id: 'v3', url: 'u'});
  assert.equal(jobOf(env, 'yt-u').status, 'stopped');
  assert.equal(updates(calls).length, 2);
});

test('a scheduled video that YouTube left private is released after half an hour', async () => {
  const env = fakeEnv();
  const calls = withYouTube(env, 'private');
  await env.STATE.put('runtime', JSON.stringify({autopilot: true}));
  await env.STATE.put('job:yt-l', JSON.stringify({id: 'yt-l', platform: 'youtube', status: 'scheduled', video_id: 'v',
    publish_at: '2027-03-02T13:30:00Z'}));
  await tick(env, new Date('2027-03-02T13:45:00Z'));
  assert.equal(updates(calls).length, 0);
  await tick(env, new Date('2027-03-02T14:15:00Z'));
  assert.equal(updates(calls)[0].privacyStatus, 'public');
});

test('a sensitive topic found by the schedule waits for approval, then is scheduled', async () => {
  const env = fakeEnv();
  const calls = withYouTube(env);
  await env.STATE.put('job:yt-x', JSON.stringify({id: 'yt-x', platform: 'youtube', kind: 'short', source: 'schedule',
    publish_at: '2099-01-01T13:30:00Z', topic: 'Kandahar hijack'}));
  await jobReportCall(env, {job: 'yt-x', status: 'ready'});
  assert.equal(calls.filter(c => c.url.includes('publish.yml')).length, 0);
  await tgUpdate(env, {callback_query: {id: 'c', data: 'ok:yt-x', from: {id: 42}}});
  assert.equal(calls.filter(c => c.url.includes('publish.yml')).length, 1);
});

test('stock: one more day per run, failed days again the next day, films only with a finished script', async () => {
  const env = fakeEnv();
  const calls = withYouTube(env);
  await env.STATE.put('runtime', JSON.stringify({autopilot: true}));
  const made = () => calls.filter(c => c.url.includes('youtube.yml')).map(c => c.body.inputs.job);
  for (const date of ['2027-01-13', '2027-01-14', '2027-01-15', '2027-01-16']) {
    await env.STATE.put(`job:yt-${date}-0`, JSON.stringify({id: `yt-${date}-0`, status: date.endsWith('15') ? 'failed' : 'scheduled',
      platform: 'youtube', publish_at: `${date}T13:30:00Z`, publishing: true}));
  }
  const morning = new Date('2027-01-13T00:31:00Z');  // 06:01 IST
  await tick(env, morning);
  await tick(env, morning);
  assert.deepEqual(made(), ['yt-2027-01-15-0']);
  assert.equal(jobOf(env, 'yt-2027-01-15-0').publishing, false);
  await env.STATE.put('job:yt-2027-01-15-0', JSON.stringify({...jobOf(env, 'yt-2027-01-15-0'), status: 'failed'}));
  await tick(env, new Date('2027-01-13T10:31:00Z'));  // same day: next empty slot, not the failed one again
  assert.deepEqual(made().slice(1), ['yt-2027-01-17-0']);
  await env.STATE.put('job:yt-2027-01-15-0', JSON.stringify({...jobOf(env, 'yt-2027-01-15-0'), status: 'scheduled'}));
  await env.STATE.put('memory:pack:yt-2027-01-17-1', '{}');
  await tick(env, new Date('2027-01-14T00:31:00Z'));
  assert.deepEqual(made().slice(2), ['yt-2027-01-17-1']);
});

test('only films: finished videos stay, empty days take the next film once, then nothing is made', async () => {
  const films = settings.youtube.films;
  Object.assign(settings.youtube, {only_films: true, films: ['one', 'two']});
  try {
    const env = fakeEnv();
    const calls = withYouTube(env);
    await env.STATE.put('runtime', JSON.stringify({autopilot: true}));
    const made = () => calls.filter(c => c.url.includes('youtube.yml')).map(c => [c.body.inputs.job, JSON.parse(c.body.inputs.payload).film]);
    const old = {platform: 'youtube', kind: 'short', source: 'schedule', publish_at: '2027-02-05T13:30:00Z'};
    await env.STATE.put('job:yt-2027-02-01-0', JSON.stringify({...old, id: 'yt-2027-02-01-0', status: 'published'}));
    await env.STATE.put('job:yt-2027-02-02-0', JSON.stringify({...old, id: 'yt-2027-02-02-0', status: 'scheduled'}));
    await env.STATE.put('job:yt-2027-02-03-0', JSON.stringify({...old, id: 'yt-2027-02-03-0', status: 'waiting_retry', retry_at: '2027-02-01T00:00:00Z'}));
    await tick(env, new Date('2027-02-01T00:31:00Z'));  // 06:01 IST
    assert.deepEqual(made(), [['yt-2027-02-03-0', 'one']]);
    assert.equal(jobOf(env, 'yt-2027-02-02-0').status, 'scheduled');
    await tick(env, new Date('2027-02-01T10:31:00Z'));  // 16:01: the next empty day
    assert.deepEqual(made()[1], ['yt-2027-02-04-0', 'two']);
    await env.STATE.put('job:yt-2027-02-03-0', JSON.stringify({...jobOf(env, 'yt-2027-02-03-0'), status: 'failed'}));
    await tick(env, new Date('2027-02-02T00:31:00Z'));  // a failed day gets its own film again
    assert.deepEqual(made()[2], ['yt-2027-02-03-0', 'one']);
    await tick(env, new Date('2027-02-04T10:31:00Z'));
    assert.equal(made().length, 3);
    assert.ok(calls.some(c => /2027-02-05 ke liye koi film taiyar nahi/.test(c.body?.text || '')));
  } finally {
    Object.assign(settings.youtube, {only_films: false, films});
  }
});

test('only films: a film already made from the calendar is not given to another day', async () => {
  const films = settings.youtube.films;
  Object.assign(settings.youtube, {only_films: true, films: ['cyclops', 'alcatraz']});
  try {
    const env = fakeEnv();
    const calls = withYouTube(env);
    await env.STATE.put('runtime', JSON.stringify({autopilot: true}));
    for (const day of ['2027-01-02', '2027-01-03']) {
      await env.STATE.put(`job:yt-${day}-0`, JSON.stringify({id: `yt-${day}-0`, platform: 'youtube', status: 'scheduled', publish_at: '2027-01-05T13:30:00Z'}));
    }
    await tick(env, new Date('2027-01-02T00:31:00Z'));
    const sent = calls.filter(c => c.url.includes('youtube.yml')).map(c => [c.body.inputs.job, JSON.parse(c.body.inputs.payload).film]);
    assert.deepEqual(sent, [['yt-2027-01-04-0', 'alcatraz']]);
  } finally {
    Object.assign(settings.youtube, {only_films: false, films});
  }
});

test('evening report: what was posted, what is ready, what the pictures cost, and the daily reel question', async () => {
  const env = fakeEnv();
  const calls = withYouTube(env);
  await env.STATE.put('runtime', JSON.stringify({autopilot: true}));
  await env.STATE.put('job:yt-2027-02-01-0', JSON.stringify({id: 'yt-2027-02-01-0', platform: 'youtube', kind: 'short', status: 'published', title: 'Aaj wali', publish_at: '2027-02-01T13:30:00Z'}));
  await env.STATE.put('job:yt-2027-02-02-0', JSON.stringify({id: 'yt-2027-02-02-0', platform: 'youtube', kind: 'short', status: 'scheduled', title: 'Kal wali', url: 'u', publish_at: '2027-02-02T13:30:00Z'}));
  await env.STATE.put('memory:insta-stock', JSON.stringify({ready: 9, need: 14}));
  await env.STATE.put('memory:pictures-2027-02-01', JSON.stringify({units: 4200, limit: 10000}));
  await tick(env, new Date('2027-02-01T15:31:00Z'));  // 21:01 IST
  const texts = calls.map(c => c.body?.text || '');
  const report = texts.find(t => t.includes('Aaj ka hisaab'));
  assert.ok(report, texts.join('\n---\n'));
  for (const part of ['Aaj wali', 'Kal wali (schedule ho gayi)', '9/14 photo', '4200 / 10000', 'Posting band hai', 'Lambi video']) assert.ok(report.includes(part), part);
  const ask = calls.find(c => /Reels abhi band/.test(c.body?.text || ''));
  assert.deepEqual(ask.body.reply_markup.inline_keyboard[0].map(b => b.callback_data), ['reels:yes', 'reels:no']);
});

test('SEO suggestion: a yes starts seo.yml once with exactly that id, a no is remembered', async () => {
  const env = fakeEnv();
  const calls = capture();
  const press = data => tgUpdate(env, {callback_query: {id: 'c', data, from: {id: 42}}});
  const runs = () => calls.filter(c => c.url.includes('/workflows/seo.yml/dispatches')).map(c => c.body.inputs.apply);
  for (const id of ['aaaaaaaaaa', 'bbbbbbbbbb']) {
    await env.STATE.put(`memory:seo-s-${id}`, JSON.stringify({id, video: `v-${id}`, phrase: 'p', new: {title: 'Naya'}}));
  }
  await press('seoyes:aaaaaaaaaa');
  await press('seoyes:aaaaaaaaaa');
  await press('seono:aaaaaaaaaa');
  await press('seoyes:nahi-hai');
  assert.deepEqual(runs(), ['aaaaaaaaaa']);
  assert.equal(JSON.parse(await env.STATE.get('memory:seo-s-aaaaaaaaaa')).answer, 'yes');
  await press('seono:bbbbbbbbbb');
  await press('seoyes:bbbbbbbbbb');
  assert.equal(runs().length, 1);
  assert.deepEqual(JSON.parse(await env.STATE.get('memory:seo-no')).map(n => [n.video, n.phrase, n.title]), [['v-bbbbbbbbbb', 'p', 'Naya']]);
  await tgUpdate(env, {callback_query: {id: 'c', data: 'seoyes:aaaaaaaaaa', from: {id: 7}}});  // a stranger
  assert.equal(runs().length, 1);
});

test('SEO suggestion: when GitHub does not start, his yes can be tapped again', async () => {
  const env = fakeEnv();
  capture();
  const base = globalThis.fetch;
  globalThis.fetch = async (url, init) => String(url).includes('seo.yml') ? new Response('', {status: 500}) : base(url, init);
  await env.STATE.put('memory:seo-s-cccccccccc', JSON.stringify({id: 'cccccccccc', video: 'v'}));
  await tgUpdate(env, {callback_query: {id: 'c', data: 'seoyes:cccccccccc', from: {id: 42}}});
  assert.equal(JSON.parse(await env.STATE.get('memory:seo-s-cccccccccc')).answer, undefined);
});

test('evening report has one SEO line, and none without a note', async () => {
  for (const line of ['Log ye search karke aaye: "x" (3).', '']) {
    const env = fakeEnv();
    const calls = withYouTube(env);
    await env.STATE.put('runtime', JSON.stringify({autopilot: true}));
    if (line) await env.STATE.put('memory:seo-note', JSON.stringify({line}));
    await tick(env, new Date('2027-02-01T15:31:00Z'));
    const report = calls.map(c => c.body?.text || '').find(t => t.includes('Aaj ka hisaab'));
    assert.equal(report.includes('SEO:'), Boolean(line));
    if (line) assert.ok(report.includes(`SEO: ${line}`));
  }
});
