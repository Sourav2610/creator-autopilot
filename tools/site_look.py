"""Open chosen homepages once in real Chrome at phone size. Sites are chosen by hash, so no name reaches the public log.
Challenge pages are recorded as blocked and left alone. The result is encrypted to the given certificate."""
import asyncio, base64, gzip, hashlib, json, os, subprocess, time
from collections import Counter
from urllib.parse import urlparse
from playwright.async_api import async_playwright
from site_survey import places

WANT = set(os.environ['PICK'].split())
JS = """() => { const q = s => document.querySelectorAll(s).length, h = document.documentElement.outerHTML.toLowerCase(), t = document.body ? document.body.innerText : '';
 const m = document.querySelector('meta[name=description i]');
 return {title: document.title.slice(0, 100), desc: !!(m && m.content.trim()), viewport: q('meta[name=viewport i]') > 0, inner: innerWidth, wide: document.documentElement.scrollWidth,
  tel: q('a[href^="tel:" i]'), h1: q('h1'), schema: h.includes('ld+json') || q('[itemtype*="schema.org"]') > 0, form: q('form'), frames: q('iframe'), imgs: q('img'),
  noalt: [...document.images].filter(i => !i.alt.trim()).length, broken: [...document.images].filter(i => i.complete && !i.naturalWidth && i.currentSrc).length,
  ga: /googletagmanager|google-analytics/.test(h), text: t.length, years: (t.match(/(?:©|copyright)[^\\n]{0,60}/gi) || []).flatMap(x => (x.match(/20[0-2]\\d/g) || []).map(Number)), ranges: true,
  parked: /domain (is )?for sale|buy this domain|domain not claimed|reconnect your domain|domain registered|site unavailable|domain has expired|parked free|account suspended|this domain|coming soon|under construction/i.test(document.title + ' ' + t.slice(0, 1500)),
  blocked: /just a moment|verify you are human|checking your browser|attention required|access denied|are you a robot|captcha/i.test(document.title + ' ' + t.slice(0, 600))} }"""


async def look(browser, gate, domain):
    async with gate:
        o = {}
        for url in ('https://' + domain, 'https://www.' + domain, 'http://' + domain):
            ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=1, locale='en-US',
                                            user_agent='Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36')
            try:
                page = await ctx.new_page(); t = time.time()
                resp = await page.goto(url, wait_until='domcontentloaded', timeout=20000)
                try:
                    await page.wait_for_load_state('load', timeout=12000)
                    o['load'] = round(time.time() - t, 1)
                except Exception:
                    o['load'] = 99
                await page.wait_for_timeout(1500)
                o.update(await page.evaluate(JS)); o['status'] = resp.status if resp else 0
                o['final'] = urlparse(page.url).netloc; o['https'] = page.url.startswith('https'); o.pop('error', None)
                return domain, o
            except Exception as e:
                msg = str(e)
                o.setdefault('tries', []).append(msg.split('net::')[1].split(' ')[0] if 'net::' in msg else type(e).__name__)
            finally:
                await ctx.close()
        return domain, o


async def main():
    picked = [r['domain'] for r in places() if hashlib.sha256(r['domain'].encode()).hexdigest()[:8] in WANT]
    print('checking', len(picked), 'of', len(WANT), flush=True); t = time.time()
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel='chrome'); gate = asyncio.Semaphore(8)
        out = dict(await asyncio.gather(*(look(browser, gate, d) for d in picked)))
        await browser.close()
    print('done', round(time.time() - t), 's', Counter(o.get('status', 'none') for o in out.values()).most_common(8), flush=True)
    open('cert.pem', 'wb').write(base64.b64decode(os.environ['CERT']))
    gzip.open('survey.gz', 'wt', encoding='utf-8').write(json.dumps(out))
    subprocess.run('openssl smime -encrypt -binary -aes256 -outform DER -in survey.gz -out survey.der cert.pem', shell=True, check=True)

asyncio.run(main())
