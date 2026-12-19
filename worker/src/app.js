// Telegram Mini App: a simple control panel inside Telegram (approvals, plan, ideas, wishes, settings).
// Only the owner can use it: every call carries Telegram's signed initData, checked here.
import {addDays, instagramSlots, localParts, youtubeSlots} from './schedule.js';

const hex = buffer => [...new Uint8Array(buffer)].map(b => b.toString(16).padStart(2, '0')).join('');

async function hmac(key, data) {
  const imported = await crypto.subtle.importKey('raw', typeof key === 'string' ? new TextEncoder().encode(key) : key,
    {name: 'HMAC', hash: 'SHA-256'}, false, ['sign']);
  return crypto.subtle.sign('HMAC', imported, new TextEncoder().encode(data));
}

// https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
export async function ownerFromInitData(initData, botToken, ownerId, now = Date.now()) {
  const params = new URLSearchParams(initData || '');
  const hash = params.get('hash');
  if (!hash) return false;
  params.delete('hash');
  const check = [...params.entries()].map(([k, v]) => `${k}=${v}`).sort().join('\n');
  const secret = await hmac('WebAppData', botToken);
  if (hex(await hmac(secret, check)) !== hash) return false;
  if (now / 1000 - Number(params.get('auth_date') || 0) > 86_400) return false;
  try {
    return JSON.parse(params.get('user') || '{}').id === Number(ownerId);
  } catch {
    return false;
  }
}

const reply = body => new Response(JSON.stringify(body), {headers: {'Content-Type': 'application/json'}});

export async function appApi(request, env, tools) {
  const body = await request.json().catch(() => ({}));
  if (!(await ownerFromInitData(body.initData, env.TELEGRAM_BOT_TOKEN, env.TELEGRAM_OWNER_ID))) {
    return new Response(JSON.stringify({error: 'not allowed'}), {status: 403});
  }
  const {cfg, recentJobs, listOf, runtime, decide, redo, act, applyChange, suggestions, getJob} = tools;
  const op = body.op || 'state';
  if (op === 'job') {
    const job = await getJob(env, String(body.id || ''));
    if (!job) return reply({ok: false, note: 'Job nahi mili'});
    if (body.action === 'redo') await redo(env, job);
    else await decide(env, job, body.action === 'stop' ? 'stop' : body.action === 'go' ? 'go' : 'ok');
    return reply({ok: true});
  }
  if (op === 'autopilot') {
    return reply({ok: true, note: await applyChange(env, {do: 'autopilot', on: Boolean(body.on)})});
  }
  if (op === 'time') {
    const note = await applyChange(env, {do: 'set_time', platform: body.platform, day: body.day || 'all',
      kind: body.kind, time: body.time});
    return reply({ok: true, note});
  }
  if (op === 'remember' || op === 'topic' || op === 'forget') {
    const note = await act(env, op === 'remember' ? {do: op, note: String(body.text || '').slice(0, 300)}
      : op === 'topic' ? {do: op, topic: String(body.text || '').slice(0, 200), story: 'any'}
      : {do: op, index: Number(body.index)});
    return reply({ok: true, note});
  }
  const conf = await cfg(env);
  const offset = conf.timezone_offset_minutes;
  const today = localParts(new Date(), offset).date;
  const plan = [0, 1, 2, 3, 4, 5, 6].map(n => addDays(today, n))
    .flatMap(date => [...youtubeSlots(date, conf), ...instagramSlots(date, conf)])
    .map(slot => ({date: slot.date, time: slot.time || conf.instagram.post_time, platform: slot.platform,
      kind: slot.kind, story: slot.story || ''}));
  const jobs = await recentJobs(env, 25);
  return reply({
    autopilot: (await runtime(env)).autopilot, review: Boolean(conf.review_mode),
    waiting: jobs.filter(j => j.status === 'ready' && !j.approved && ['youtube', 'instagram'].includes(j.platform)),
    jobs: jobs.slice(0, 12).map(j => ({id: j.id, status: j.status, title: j.title || j.topic || j.theme || '',
      platform: j.platform, kind: j.kind, url: j.url || ''})),
    plan, wishes: await listOf(env, 'memory:preferences'), queue: await listOf(env, 'memory:topic_queue'),
    ideas: await suggestions(env), times: {instagram: conf.instagram.post_time, week: conf.youtube.week},
  });
}

export const APP_HTML = `<!DOCTYPE html>
<html lang="hi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Creator Autopilot</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
:root{--bg:var(--tg-theme-bg-color,#fff);--fg:var(--tg-theme-text-color,#111);--muted:var(--tg-theme-hint-color,#888);
--card:var(--tg-theme-secondary-bg-color,#f2f2f5);--accent:var(--tg-theme-button-color,#2b7de9);--on:var(--tg-theme-button-text-color,#fff)}
*{box-sizing:border-box}body{margin:0;font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--bg);color:var(--fg)}
nav{display:flex;position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--card);z-index:2}
nav button{flex:1;padding:12px 4px;border:0;background:none;color:var(--muted);font-size:14px}
nav button.on{color:var(--accent);border-bottom:2px solid var(--accent)}
main{padding:12px}section{display:none}section.on{display:block}
.card{background:var(--card);border-radius:12px;padding:12px;margin-bottom:10px}
.row{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}.muted{color:var(--muted);font-size:13px}
button.act{flex:1;min-width:90px;padding:10px;border:0;border-radius:10px;background:var(--accent);color:var(--on);font-size:14px}
button.ghost{background:transparent;color:var(--accent);border:1px solid var(--accent)}
input,select{width:100%;padding:10px;border-radius:10px;border:1px solid var(--muted);background:var(--bg);color:var(--fg);font-size:15px}
h3{margin:14px 0 8px;font-size:15px}.pill{display:inline-block;padding:2px 8px;border-radius:99px;background:var(--bg);font-size:12px;margin-right:6px}
#toast{position:fixed;bottom:16px;left:16px;right:16px;padding:12px;border-radius:10px;background:#222;color:#fff;display:none}
</style></head><body>
<nav><button data-tab="approve" class="on">Approve</button><button data-tab="plan">Plan</button>
<button data-tab="ideas">Sujhav</button><button data-tab="settings">Settings</button></nav>
<main>
<section id="approve" class="on"></section><section id="plan"></section><section id="ideas"></section><section id="settings"></section>
</main><div id="toast"></div>
<script>
const tg = window.Telegram.WebApp; tg.ready(); tg.expand();
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const days = {mon:'Som',tue:'Mangal',wed:'Budh',thu:'Guru',fri:'Shukra',sat:'Shani',sun:'Ravi'};
async function api(body) {
  const r = await fetch('/app/api', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({initData: tg.initData, ...body})});
  if (r.status === 403) { document.querySelector('main').innerHTML = '<p>Ye panel sirf owner ke Telegram se khulta hai.</p>'; throw 0; }
  return r.json();
}
function toast(t) { const el = document.getElementById('toast'); el.textContent = t; el.style.display = 'block'; setTimeout(() => el.style.display = 'none', 2600); }
document.querySelectorAll('nav button').forEach(b => b.onclick = () => {
  document.querySelectorAll('nav button, section').forEach(x => x.classList.remove('on'));
  b.classList.add('on'); document.getElementById(b.dataset.tab).classList.add('on'); });
async function job(id, action) { await api({op: 'job', id, action}); toast(action === 'redo' ? 'Naya version ban raha hai' : action === 'stop' ? 'Roka gaya' : 'Approve ho gaya'); load(); }
async function load() {
  const s = await api({op: 'state'});
  document.getElementById('approve').innerHTML = (s.waiting.length ? s.waiting.map(j => \`<div class="card">
    <b>\${j.platform === 'youtube' ? '▶️' : '📸'} \${esc(j.title || j.topic)}</b>
    <div class="muted">\${esc(j.kind)} · post: \${j.publish_at ? new Date(j.publish_at).toLocaleString('en-IN') : 'abhi'} · version \${j.attempt || 1}</div>
    \${j.preview_url ? \`<video src="\${esc(j.preview_url)}" controls playsinline style="width:100%;border-radius:10px;margin-top:8px"></video>\` : '<div class="muted">Preview chat mein bheja hai.</div>'}
    <div class="row"><button class="act" onclick="job('\${j.id}','ok')">✅ Approve</button>
    <button class="act ghost" onclick="job('\${j.id}','redo')">🔁 Dobara</button>
    <button class="act ghost" onclick="job('\${j.id}','stop')">⏹️ Roko</button></div></div>\`).join('')
    : '<div class="card">Abhi koi item approval ke liye nahi hai ✨</div>')
    + '<h3>Haal ki jobs</h3>' + s.jobs.map(j => \`<div class="card"><span class="pill">\${esc(j.status)}</span>\${esc(j.title).slice(0,70)}
      \${j.url ? \`<div><a href="\${esc(j.url)}">Dekho</a></div>\` : ''}</div>\`).join('');
  let last = '';
  document.getElementById('plan').innerHTML = \`<div class="card">Autopilot: <b>\${s.autopilot ? 'ON' : 'OFF'}</b>
    \${s.review ? ' · Test/review mode: har post aapke approve ke baad' : ''}</div>\` + s.plan.map(p => {
      const head = p.date !== last ? \`<h3>\${p.date}</h3>\` : ''; last = p.date;
      return head + \`<div class="card">\${p.time} · \${p.platform === 'youtube' ? '▶️ YouTube' : '📸 Insta'} \${esc(p.kind)}\${p.story ? ' · story ' + p.story : ''}</div>\`; }).join('');
  document.getElementById('ideas').innerHTML = \`<div class="card" style="white-space:pre-wrap">\${esc(s.ideas)}</div>
    <h3>Topic line (\${s.queue.length})</h3>\${s.queue.map(q => \`<div class="card">\${esc(q.topic)}</div>\`).join('')}
    <div class="row"><input id="topic" placeholder="Naya topic likho"><button class="act" onclick="add('topic')">Line mein daalo</button></div>
    <h3>Yaad rakhi baatein</h3>\${s.wishes.map((w, i) => \`<div class="card">\${esc(w.note)}
      <div class="row"><button class="act ghost" onclick="forget(\${i + 1})">Hatao</button></div></div>\`).join('')}
    <div class="row"><input id="wish" placeholder="Jaise: thumbnail pe mera chehra ho"><button class="act" onclick="add('wish')">Yaad rakho</button></div>\`;
  const opts = t => [...Array(48)].map((_, i) => { const v = String(Math.floor(i / 2)).padStart(2, '0') + (i % 2 ? ':30' : ':00'); return \`<option \${v === t ? 'selected' : ''}>\${v}</option>\`; }).join('');
  document.getElementById('settings').innerHTML = \`<div class="card"><b>Autopilot</b><div class="muted">ON karne pe schedule chalega; review mode mein bina approve kuch post nahi hota.</div>
    <div class="row"><button class="act \${s.autopilot ? 'ghost' : ''}" onclick="auto(true)">ON</button><button class="act \${s.autopilot ? '' : 'ghost'}" onclick="auto(false)">OFF</button></div></div>
    <div class="card"><b>Instagram post time</b><select onchange="time('instagram','all','photo',this.value)">\${opts(s.times.instagram)}</select></div>
    \${['short','long','documentary'].map(k => { const first = Object.values(s.times.week).flat().find(x => x.kind === k);
      return first ? \`<div class="card"><b>YouTube \${k} time</b><select onchange="time('youtube','all','\${k}',this.value)">\${opts(first.time)}</select></div>\` : ''; }).join('')}
    <div class="muted">Aur kuch badalna ho to bot ko normal message likh do.</div>\`;
}
async function add(kind) { const el = document.getElementById(kind === 'topic' ? 'topic' : 'wish'); if (!el.value.trim()) return;
  await api({op: kind === 'topic' ? 'topic' : 'remember', text: el.value}); toast('Save ho gaya'); load(); }
async function forget(i) { await api({op: 'forget', index: i}); load(); }
async function auto(on) { if (on && !confirm('Autopilot ON karun?')) return; const r = await api({op: 'autopilot', on}); toast(r.note); load(); }
async function time(platform, day, kind, value) { const r = await api({op: 'time', platform, day, kind, time: value}); toast(r.note); }
load();
</script></body></html>`;
