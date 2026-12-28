// Pure calendar logic, kept free of Worker APIs so it can be unit tested in Node.

import moments from '../../config/moments.json' with {type: 'json'};

const DAYS = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'];

// Local wall-clock parts for an instant, using the fixed offset from settings (IST = 330).
export function localParts(instant, offsetMinutes) {
  const shifted = new Date(instant.getTime() + offsetMinutes * 60_000);
  return {
    year: shifted.getUTCFullYear(), month: shifted.getUTCMonth() + 1, day: shifted.getUTCDate(),
    hour: shifted.getUTCHours(), minute: shifted.getUTCMinutes(), weekday: DAYS[shifted.getUTCDay()],
    date: shifted.toISOString().slice(0, 10),
  };
}

// The UTC instant of a local date (YYYY-MM-DD) and time (HH:MM).
export function localToUtc(date, time, offsetMinutes) {
  const [hour, minute] = time.split(':').map(Number);
  const utc = Date.parse(`${date}T00:00:00Z`) + (hour * 60 + minute - offsetMinutes) * 60_000;
  return new Date(utc);
}

export function addDays(date, days) {
  return new Date(Date.parse(`${date}T00:00:00Z`) + days * 86_400_000).toISOString().slice(0, 10);
}

// YouTube slots planned for one local date, from settings.youtube.week.
export function youtubeSlots(date, settings) {
  const weekday = DAYS[new Date(`${date}T00:00:00Z`).getUTCDay()];
  // A slot with `from` starts on that date; its index (and so every id) stays the same before and after.
  return (settings.youtube.week[weekday] || []).map((slot, index) => ({
    ...slot,
    platform: 'youtube',
    id: `yt-${date}-${index}`,
    date,
    publish_at: localToUtc(date, slot.time, settings.timezone_offset_minutes).toISOString(),
  })).filter(slot => !slot.from || slot.from <= date);
}

export function instagramSlots(date, settings) {
  const day = Math.floor(Date.parse(`${date}T00:00:00Z`) / 86_400_000);
  const themes = settings.instagram.themes;
  if (settings.instagram.paused) return [];  // owner, 2026-12-21: no Instagram jobs at all while paused
  if (settings.instagram.daily === 'post_story') {  // a feed post in the morning and a story in the evening
    // Owner, 2026-12-29: nothing before a full week is ready; then the prepared moments run in order from start_date.
    const start = settings.instagram.start_date;
    if (!start || date < start) return [];
    const plan = moments[(day - Math.floor(Date.parse(`${start}T00:00:00Z`) / 86_400_000)) % moments.length];
    const festival = (settings.instagram.festivals || {})[date];
    const at = time => localToUtc(date, time, settings.timezone_offset_minutes).toISOString();
    const slots = [
      {platform: 'instagram', kind: 'photo', id: `ig-${date}-0`, date,
        theme: festival ? festival.name : plan.theme || themes[day % themes.length],
        publish_at: at(settings.instagram.post_time)},
    ];
    if (festival || settings.instagram.story !== false) {  // festival days always get their story
      slots.push({platform: 'instagram', kind: 'story', id: `ig-${date}-1`, date,
        theme: festival ? festival.name : plan.story || plan.theme || 'zindagi',
        publish_at: at(settings.instagram.story_time || '19:00')});
    }
    if (settings.instagram.reel_daily) {  // owner, 2026-12-20: a reel every day too, its look alternating by day
      const looks = settings.instagram.reel_looks || ['doodle', 'stage'];
      slots.push({platform: 'instagram', kind: 'reel', id: `ig-${date}-2`, date,
        look_style: looks[day % looks.length], publish_at: at(settings.instagram.reel_time || '20:00')});
    }
    return slots;
  }
  if (settings.instagram.daily === 'reel') {  // the daily stage shayari reel (its shayari is written ahead)
    const topics = settings.instagram.reel_topics;
    const ordinal = day + 719163;  // days since 0001-01-01, as Python's date.toordinal() counts them
    return [{
      platform: 'instagram', kind: 'reel', id: `ig-${date}-0`, date, topic: topics[ordinal % topics.length],
      publish_at: localToUtc(date, settings.instagram.reel_time || settings.instagram.post_time,
        settings.timezone_offset_minutes).toISOString(),
    }];
  }
  return [{
    platform: 'instagram', kind: 'photo', id: `ig-${date}-0`, date,
    theme: themes[day % themes.length],
    publish_at: localToUtc(date, settings.instagram.post_time, settings.timezone_offset_minutes).toISOString(),
  }];
}

// Whether a 15-minute cron tick at `instant` falls in the given local hour's first quarter.
export function isTickHour(instant, hour, offsetMinutes) {
  const local = localParts(instant, offsetMinutes);
  return local.hour === hour && local.minute < 15;
}

// "@19:30", "@kal 19:30", "abhi" or nothing -> publish instant (null means now).
export function parseWhen(text, now, offsetMinutes) {
  const match = /(?:^|\s)@(?:(kal|aaj)\s*)?([01]?\d|2[0-3]):([0-5]\d)\s*$/i.exec(text);
  if (!match) return {topic: text.replace(/\s+abhi\s*$/i, '').trim(), at: null};
  const local = localParts(now, offsetMinutes);
  let date = local.date;
  const time = `${match[2].padStart(2, '0')}:${match[3]}`;
  let at = localToUtc(date, time, offsetMinutes);
  if (match[1]?.toLowerCase() === 'kal' || (!match[1] && at <= now)) {
    date = addDays(date, 1);
    at = localToUtc(date, time, offsetMinutes);
  }
  return {topic: text.slice(0, match.index).trim(), at};
}

// "/banao [short|long|doc|reel|photo] <topic> [@time]" -> job request.
export function parseMake(text, now, offsetMinutes) {
  const body = text.replace(/^\/(banao|make)(@\w+)?\s*/i, '');
  const kindMatch = /^(short|long|doc|reel|photo)\s+/i.exec(body);
  const kind = kindMatch ? kindMatch[1].toLowerCase() : 'short';
  const rest = kindMatch ? body.slice(kindMatch[0].length) : body;
  const {topic, at} = parseWhen(rest, now, offsetMinutes);
  if (topic.length < 3 || topic.length > 400) return null;
  const platform = kind === 'reel' || kind === 'photo' ? 'instagram' : 'youtube';
  return {platform, kind: kind === 'doc' ? 'documentary' : kind, topic, publish_at: at ? at.toISOString() : null};
}

export function isSensitive(topic, settings) {
  const lower = topic.toLowerCase();
  return settings.youtube.sensitive_keywords.some(word => lower.includes(word));
}
