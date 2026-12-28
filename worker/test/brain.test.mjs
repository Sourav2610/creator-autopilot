import assert from 'node:assert/strict';
import {createHmac} from 'node:crypto';
import {test} from 'node:test';
import settings from '../../config/settings.json' with {type: 'json'};
import {applyTime, cleanActions, merged, think} from '../src/brain.js';
import {ownerFromInitData} from '../src/app.js';
import worker from '../src/index.js';

settings.instagram.paused = false;  // Instagram is paused live (2026-12-21); these tests check it as it works when back on
settings.instagram.start_date = '2026-12-01';  // Instagram starts only when the owner has a full week ready; here it has

crypto.subtle.timingSafeEqual ??= (a, b) => a.length === b.length && a.every((value, i) => value === b[i]);

test('chat falls through to the next AI when one fails', async () => {
  const providers = [
    ['down', async () => { throw new Error('429 quota'); }],
    ['garbage', async () => 'no json here'],
    ['ok', async () => '{"reply":"Theek hai","actions":[{"do":"status"}]}'],
  ];
  const answer = await think({}, 'sys', [], providers);
  assert.equal(answer.provider, 'ok');
  assert.equal(answer.reply, 'Theek hai');
  const none = await think({}, 'sys', [], providers.slice(0, 2));
  assert.equal(none.provider, 'none');
});

test('only known actions with clean values survive', () => {
  const actions = cleanActions([
    {do: 'make', platform: 'youtube', kind: 'long', topic: 'Bermuda triangle', when: '20:30'},
    {do: 'delete_everything'},
    {do: 'set_time', platform: 'instagram', time: '10:00'},
    {do: 'set_time', platform: 'youtube', kind: 'short', day: 'mon', time: '25:00'},
    {do: 'remember', note: 'thumbnail pe mera chehra'},
  ]);
  assert.deepEqual(actions.map(a => a.do), ['make', 'set_time', 'remember']);
  assert.equal(actions[0].when, '20:30');
});

test('time changes land in overrides and merge over settings', () => {
  let overrides = applyTime({}, settings, {platform: 'youtube', day: 'all', kind: 'short', time: '17:30'});
  overrides = applyTime(overrides, settings, {platform: 'instagram', time: '10:00'});
  const conf = merged(settings, overrides);
  assert.equal(conf.instagram.post_time, '10:00');
  assert.ok(Object.values(conf.youtube.week).flat().filter(s => s.kind === 'short').every(s => s.time === '17:30'));
  const film = week => week.sun.find(s => s.kind === 'long');
  assert.equal(film(conf.youtube.week).time, film(settings.youtube.week).time);
  assert.equal(settings.youtube.week.mon[0].time, '19:00', 'settings itself untouched');
});

test('the app only opens for the owner with valid Telegram data', async () => {
  const token = '123:abc';
  const sign = fields => {
    const check = Object.entries(fields).map(([k, v]) => `${k}=${v}`).sort().join('\n');
    const secret = createHmac('sha256', 'WebAppData').update(token).digest();
    return new URLSearchParams({...fields, hash: createHmac('sha256', secret).update(check).digest('hex')}).toString();
  };
  const now = Date.now();
  const fields = {auth_date: String(Math.floor(now / 1000)), user: JSON.stringify({id: 42})};
  assert.equal(await ownerFromInitData(sign(fields), token, '42', now), true);
  assert.equal(await ownerFromInitData(sign({...fields, user: JSON.stringify({id: 7})}), token, '42', now), false);
  assert.equal(await ownerFromInitData(sign(fields).replace('hash=', 'hash=0'), token, '42', now), false);
  assert.equal(await ownerFromInitData(sign(fields), token, '42', now + 2 * 86_400_000), false);
});

function fakeEnv() {
  const store = new Map();
  return {store, STATE: {
    async get(key, type) { const v = store.get(key); return v === undefined ? null : type === 'json' ? JSON.parse(v) : v; },
    async put(key, value) { store.set(key, value); },
    async delete(key) { store.delete(key); },
    async list({prefix}) { return {keys: [...store.keys()].filter(k => k.startsWith(prefix)).map(name => ({name}))}; },
  }, TELEGRAM_BOT_TOKEN: 't', TELEGRAM_OWNER_ID: '42', TELEGRAM_WEBHOOK_SECRET: 's', WORKER_SECRET: 'w'.repeat(32),
  GITHUB_TOKEN: 'gh', GITHUB_REPO: 'me/repo', GEMINI_API_KEY: 'k'};
}

test('a normal message becomes actions; schedule changes wait for a tap', async () => {
  const env = fakeEnv();
  const calls = [];
  let answer = {reply: 'Kar deta hoon', actions: [
    {do: 'remember', note: 'har video mein suspense music'},
    {do: 'make', platform: 'youtube', kind: 'short', topic: 'Bermuda triangle ka sach'},
    {do: 'set_time', platform: 'instagram', time: '10:30'}]};
  globalThis.fetch = async (url, init = {}) => {
    calls.push({url: String(url), body: init.body ? JSON.parse(init.body) : null});
    if (String(url).includes('generativelanguage')) {
      return new Response(JSON.stringify({candidates: [{content: {parts: [{text: JSON.stringify(answer)}]}}]}));
    }
    return new Response(JSON.stringify({ok: true, result: {}}));
  };
  const send = update => worker.fetch(new Request('https://w.dev/telegram', {method: 'POST',
    headers: {'X-Telegram-Bot-Api-Secret-Token': 's'}, body: JSON.stringify(update)}), env);
  await send({message: {text: 'Bermuda pe ek short banao, music suspense wala rakho, insta 10:30 pe', from: {id: 42}, chat: {id: 42, type: 'private'}}});
  assert.equal(JSON.parse(env.store.get('memory:preferences'))[0].note, 'har video mein suspense music');
  assert.ok(calls.some(c => c.url.includes('youtube.yml/dispatches')));
  assert.equal(env.store.get('memory:overrides'), undefined, 'not applied before the tap');
  const card = calls.filter(c => c.url.includes('sendMessage')).find(c => c.body.reply_markup);
  const data = card.body.reply_markup.inline_keyboard[0][0].callback_data;
  await send({callback_query: {id: 'c', data, from: {id: 42}}});
  assert.equal(JSON.parse(env.store.get('memory:overrides')).instagram.post_time, '10:30');
  assert.equal(JSON.parse(env.store.get('memory:chat')).length, 2);
});

test('second failure calls the bug doctor; its tested fix waits for one tap', async () => {
  const env = fakeEnv();
  const calls = [];
  globalThis.fetch = async (url, init = {}) => {
    calls.push({url: String(url), body: init.body ? JSON.parse(init.body) : null, method: init.method});
    return new Response(JSON.stringify({ok: true, result: {}}));
  };
  const report = body => worker.fetch(new Request('https://w.dev/job', {method: 'POST',
    headers: {Authorization: `Bearer ${env.WORKER_SECRET}`}, body: JSON.stringify(body)}), env);
  await env.STATE.put('job:yt-x', JSON.stringify({id: 'yt-x', platform: 'youtube', kind: 'short', status: 'running'}));
  await report({job: 'yt-x', status: 'failed', message: 'TypeError: boom'});
  await report({job: 'yt-x', status: 'failed', message: 'TypeError: boom'});
  const doctor = calls.find(c => c.url.includes('doctor.yml/dispatches'));
  assert.ok(doctor, 'doctor dispatched');
  assert.equal(JSON.parse(doctor.body.inputs.payload).target, 'yt-x');
  await report({job: 'doctor-1', status: 'fix_ready', message: 'None check', pr: 12, target: 'yt-x'});
  assert.ok(!calls.some(c => c.url.includes('/pulls/12/merge')), 'not merged before the tap');
  const card = calls.filter(c => c.url.includes('sendMessage')).at(-1).body;
  const data = card.reply_markup.inline_keyboard[0][0].callback_data;
  await worker.fetch(new Request('https://w.dev/telegram', {method: 'POST', headers: {'X-Telegram-Bot-Api-Secret-Token': 's'},
    body: JSON.stringify({callback_query: {id: 'c', data, from: {id: 42}}})}), env);
  assert.ok(calls.some(c => c.url.includes('/pulls/12/merge')), 'merged after the tap');
  assert.equal(calls.filter(c => c.url.includes('youtube.yml/dispatches')).length, 2, 'retry + rerun after fix');
});

test('quota failures wait and retry instead of failing', async () => {
  const env = fakeEnv();
  const calls = [];
  globalThis.fetch = async (url, init = {}) => {
    calls.push({url: String(url), body: init.body ? JSON.parse(init.body) : null});
    return new Response(JSON.stringify({ok: true, result: {}}));
  };
  const {tick} = await import('../src/index.js');
  await env.STATE.put('job:yt-q', JSON.stringify({id: 'yt-q', platform: 'youtube', kind: 'short', status: 'running'}));
  await worker.fetch(new Request('https://w.dev/job', {method: 'POST', headers: {Authorization: `Bearer ${env.WORKER_SECRET}`},
    body: JSON.stringify({job: 'yt-q', status: 'failed', message: 'RuntimeError: Every AI provider failed: HTTP 429'})}), env);
  const job = JSON.parse(env.store.get('job:yt-q'));
  assert.equal(job.status, 'waiting_retry');
  assert.ok(!calls.some(c => c.url.includes('doctor.yml')), 'no doctor for quota');
  await tick(env, new Date(Date.now() + 60_000));
  assert.ok(!calls.some(c => c.url.includes('youtube.yml')), 'not before the wait');
  await tick(env, new Date(Date.now() + 3 * 3600_000));
  assert.ok(calls.some(c => c.url.includes('youtube.yml/dispatches')), 'retried later');
});

test('/connect instagram saves the Page token and Instagram id', async () => {
  const env = {...fakeEnv(), META_APP_SECRET: 'sec'};
  const said = [];
  globalThis.fetch = async (url, init = {}) => {
    const u = String(url);
    if (u.includes('sendMessage')) said.push(JSON.parse(init.body).text);
    if (u.includes('oauth/access_token') && u.includes('code=')) return new Response(JSON.stringify({access_token: 'short'}));
    if (u.includes('fb_exchange_token')) return new Response(JSON.stringify({access_token: 'long'}));
    if (u.includes('me/accounts')) {
      assert.ok(u.includes('access_token=long'), 'pages read with the long-lived token');
      return new Response(JSON.stringify({data: [{name: 'Other', access_token: 'x'},
        {name: 'Sourav Page', access_token: 'page-token', instagram_business_account: {id: '1784', username: 'sourav_mahadev'}}]}));
    }
    return new Response(JSON.stringify({ok: true, result: {}}));
  };
  await worker.fetch(new Request('https://w.dev/telegram', {method: 'POST', headers: {'X-Telegram-Bot-Api-Secret-Token': 's'},
    body: JSON.stringify({message: {text: '/connect instagram', from: {id: 42}, chat: {id: 42, type: 'private'}}})}), env);
  const state = new URL(said.at(-1).match(/https:\S+/)[0]).searchParams.get('state');
  const done = await worker.fetch(new Request(`https://w.dev/oauth/meta?code=c&state=${state}`), env);
  assert.equal(done.status, 200);
  const saved = JSON.parse(env.store.get('memory:instagram'));
  assert.deepEqual([saved.user_id, saved.token, saved.username], ['1784', 'page-token', 'sourav_mahadev']);
  const replay = await worker.fetch(new Request(`https://w.dev/oauth/meta?code=c&state=${state}`), env);
  assert.equal(replay.status, 400, 'a link works once');
});

test('/connect instagram link uses the saved login configuration', async () => {
  const env = {...fakeEnv(), META_APP_SECRET: 'sec'};
  const said = [];
  globalThis.fetch = async (url, init = {}) => {
    if (String(url).includes('sendMessage')) said.push(JSON.parse(init.body).text);
    return new Response(JSON.stringify({ok: true, result: {}}));
  };
  await worker.fetch(new Request('https://w.dev/telegram', {method: 'POST', headers: {'X-Telegram-Bot-Api-Secret-Token': 's'},
    body: JSON.stringify({message: {text: '/connect insta', from: {id: 42}, chat: {id: 42, type: 'private'}}})}), env);
  const link = new URL(said.at(-1).match(/https:\S+/)[0]);
  assert.equal(link.searchParams.get('config_id'), '1642617574311243');
  assert.equal(link.searchParams.get('client_id'), '2329222297930205');
  assert.equal(link.searchParams.get('redirect_uri'), 'https://w.dev/oauth/meta');
});

test('/connect instagram finds the account through the business portfolio when there is no Page', async () => {
  const env = {...fakeEnv(), META_APP_SECRET: 'sec'};
  const said = [];
  globalThis.fetch = async (url, init = {}) => {
    const u = String(url);
    if (u.includes('sendMessage')) said.push(JSON.parse(init.body).text);
    const reply = body => new Response(JSON.stringify(body));
    if (u.includes('oauth/access_token') && u.includes('code=')) return reply({access_token: 'short'});
    if (u.includes('fb_exchange_token')) return reply({access_token: 'long'});
    if (u.includes('me/accounts')) return reply({data: []});
    if (u.includes('debug_token')) return reply({data: {scopes: ['instagram_basic', 'business_management']}});
    if (u.includes('me/businesses')) return reply({data: [{id: 'B1'}]});
    if (u.includes('B1/owned_instagram_accounts')) return reply({data: [{id: '1784'}]});
    if (u.includes('/1784?')) return reply({id: '1784', username: 'sourav_mahadev'});
    if (u.includes('graph.facebook.com')) return reply({data: []});
    return reply({ok: true, result: {}});
  };
  await worker.fetch(new Request('https://w.dev/telegram', {method: 'POST', headers: {'X-Telegram-Bot-Api-Secret-Token': 's'},
    body: JSON.stringify({message: {text: '/connect instagram', from: {id: 42}, chat: {id: 42, type: 'private'}}})}), env);
  const state = new URL(said.at(-1).match(/https:\S+/)[0]).searchParams.get('state');
  const done = await worker.fetch(new Request(`https://w.dev/oauth/meta?code=c&state=${state}`), env);
  assert.equal(done.status, 200, said.at(-1));
  const saved = JSON.parse(env.store.get('memory:instagram'));
  assert.deepEqual([saved.user_id, saved.token, saved.username], ['1784', 'long', 'sourav_mahadev']);
  assert.ok(saved.expires > Date.now(), 'user tokens are marked for renewal');
});

test('a slot for today that was never produced is made now when there is still time', async () => {
  const {tick} = await import('../src/index.js');
  const env = fakeEnv();
  env.store.set('runtime', JSON.stringify({autopilot: true}));
  const started = [];
  globalThis.fetch = async (url, init = {}) => {
    const u = String(url);
    if (u.includes('/dispatches')) started.push(JSON.parse(init.body).inputs.job);
    return new Response(JSON.stringify({ok: true, result: {}}), {status: u.includes('/dispatches') ? 204 : 200});
  };
  // Sunday 20 Dec 2026, 04:15 IST = 22:45 UTC on the 19th: documentary at 11:00 and the 20:00 reel are still ahead.
  await tick(env, new Date('2026-12-19T22:45:00Z'));
  assert.ok(started.includes('yt-2026-12-20-0'), `started: ${started}`);
  assert.ok(started.includes('ig-2026-12-20-0'), `started: ${started}`);
  started.length = 0;
  await tick(env, new Date('2026-12-19T23:00:00Z'));
  assert.ok(!started.includes('yt-2026-12-20-0'), 'not started twice');
  // At 18:00 IST the 20:00 reel is too close to make now.
  const late = fakeEnv();
  late.store.set('runtime', JSON.stringify({autopilot: true}));
  started.length = 0;
  await tick(late, new Date('2026-12-20T12:30:00Z'));
  assert.ok(!started.includes('ig-2026-12-20-0'));
});
