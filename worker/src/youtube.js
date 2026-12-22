// Small YouTube calls the Worker makes itself, so "Rok do" works at once on a video already scheduled there.

async function token(env) {
  const saved = await env.STATE.get('memory:google', 'json');
  const refresh = saved?.refresh_token || env.YT_REFRESH_TOKEN;
  if (!refresh || !env.YT_CLIENT_ID || !env.YT_CLIENT_SECRET) throw new Error('YouTube juda nahi hai (/connect youtube)');
  const reply = await fetch('https://oauth2.googleapis.com/token', {method: 'POST', body: new URLSearchParams({
    client_id: env.YT_CLIENT_ID, client_secret: env.YT_CLIENT_SECRET, refresh_token: refresh, grant_type: 'refresh_token'})})
    .then(r => r.json()).catch(() => ({}));
  if (!reply.access_token) throw new Error('YouTube login kaam nahi kar raha (/connect youtube)');
  return reply.access_token;
}

export const youtubeWorks = env => token(env).then(() => '', error => String(error.message || error));

// 'private' clears a planned publish time; 'public' releases the video now.
export async function setPrivacy(env, id, privacy) {
  const response = await fetch('https://www.googleapis.com/youtube/v3/videos?part=status', {method: 'PUT',
    headers: {Authorization: `Bearer ${await token(env)}`, 'Content-Type': 'application/json'},
    body: JSON.stringify({id, status: {privacyStatus: privacy, selfDeclaredMadeForKids: false, containsSyntheticMedia: true}})});
  if (!response.ok) throw new Error(`YouTube ne ${privacy} nahi kiya (${response.status})`);
}

export async function privacyOf(env, id) {
  const response = await fetch(`https://www.googleapis.com/youtube/v3/videos?part=status&id=${encodeURIComponent(id)}`,
    {headers: {Authorization: `Bearer ${await token(env)}`}});
  if (!response.ok) throw new Error(`YouTube se status nahi mila (${response.status})`);
  const item = (await response.json()).items?.[0];
  return item ? item.status.privacyStatus : 'missing';
}
