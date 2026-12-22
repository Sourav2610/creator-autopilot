"""Survey small-business websites from open Overture Maps data. One homepage request per site, nothing else.

The result is encrypted to the given certificate because this repository is public.
Addresses are not collected for countries whose spam law bans harvested lists (CA, AU, NZ, IE).
"""
import gzip, json, os, re, subprocess, sys, time, base64
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
import duckdb, requests
requests.packages.urllib3.disable_warnings()

CAPS = json.loads(os.environ.get('CAPS') or '{"US":9000,"GB":2500,"CA":1800,"AU":1300,"NZ":300,"IE":300}')
SKIP_ROWS = int(os.environ.get('SKIP_ROWS') or 0)  # start after the sites an earlier run already took
EMAIL_OK = {'US', 'GB'}
BOX = {'US': (-125, -66, 24, 49.5), 'GB': (-8.7, 2, 49.8, 61), 'CA': (-141, -52, 41.6, 62),
       'AU': (112, 154, -44, -10), 'NZ': (166, 179, -48, -34), 'IE': (-10.8, -5.9, 51.3, 55.5)}
KINDS = ('plumb|roof|hvac|heating|air_condition|electrician|landscap|lawn|tree_serv|pest|garage_door|painter|painting_|'
         'remodel|kitchen_and_bath|flooring|fenc|concrete|paving|pool_clean|pool_serv|septic|water_damage|damage_rest|locksmith|mover|moving_|'
         'house_clean|home_clean|cleaning_serv|carpet_clean|window_install|window_wash|handyman|contractor|dentist|dental|orthodont|chiropract|'
         'physical_ther|physiother|med_spa|medical_spa|veterinar|law_firm|lawyer|attorney|legal_serv|accountant|bookkeep|auto_repair|'
         'automotive_repair|auto_body|auto_detail|towing|wedding_plan|photograph|optometr|podiatr|day_care|martial_arts|pet_groom|solar')
SKIP = re.compile(r'facebook|instagram|yelp|google|linktr|wixsite|angi\.|houzz|booksy|vagaro|square\.site|business\.site|yellowpages|bbb\.org|twitter|youtube|\.gov|\.edu|nhs\.uk|mydentist|bupadental|servicemaster|servpro|mrrooter|rotorooter|midas|firestone|jiffylube|aspendental|banfield|statefarm|hrblock', re.I)
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36', 'Accept-Language': 'en'}


def places():
    release = sorted(set(re.findall(r'release/(\d[\d.-]*\d)/', requests.get(
        'https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/', timeout=30).text)))[-1]
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2'; SET enable_progress_bar=false;")
    src = f"read_parquet('s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*')"
    print('release', release, [c[0] for c in con.execute(f'DESCRIBE SELECT * FROM {src}').fetchall()], flush=True)
    rows = []
    for country, cap in CAPS.items():
        x0, x1, y0, y1 = BOX[country]
        got = con.execute(f"""
          WITH p AS (SELECT id, names.primary AS name, coalesce(taxonomy.primary, basic_category) AS kind, websites[1] AS site,
                 phones[1] AS phone, emails[1] AS email, addresses[1].locality AS city, addresses[1].region AS region, confidence
                 FROM {src} WHERE bbox.xmin BETWEEN {x0} AND {x1} AND bbox.ymin BETWEEN {y0} AND {y1}
                 AND addresses[1].country = '{country}' AND len(websites) > 0 AND len(phones) > 0
                 AND confidence >= 0.8 AND brand.names.primary IS NULL AND coalesce(operating_status, 'open') = 'open'),
          k AS (SELECT * FROM p WHERE regexp_matches(kind, '{KINDS}')),
          d AS (SELECT *, regexp_extract(lower(site), '^(?:https?://)?(?:www\\.)?([^/:?#]+)', 1) AS domain FROM k),
          u AS (SELECT *, count(*) OVER (PARTITION BY domain) AS n, row_number() OVER (PARTITION BY domain ORDER BY confidence DESC) AS r FROM d)
          SELECT id, name, kind, domain, phone, email, city, region FROM u WHERE r = 1 AND n <= 2 ORDER BY md5(id) LIMIT {cap} OFFSET {SKIP_ROWS}""").fetchall()
        print(country, len(got), flush=True)
        rows += [dict(zip(('id', 'name', 'kind', 'domain', 'phone', 'email', 'city', 'region'), g), country=country) for g in got]
    return [r for r in rows if r['domain'] and not SKIP.search(r['domain'])]


def check(r):
    o = r['audit'] = {}
    if r['country'] not in EMAIL_OK:
        r['email'] = None
    t0, resp = time.time(), None
    for scheme in ('https://', 'http://'):
        try:
            resp = requests.get(scheme + r['domain'], headers=UA, timeout=(8, 15), stream=True)
            body = resp.raw.read(2_500_000, decode_content=True)
            o['https'] = resp.url.startswith('https://')
            break
        except requests.exceptions.SSLError:
            o['ssl_error'] = True
        except Exception as e:
            o['error'] = type(e).__name__
            if 'NameResolution' in str(e) or 'not known' in str(e):
                o['no_dns'] = True
        resp = None
    if resp is None:
        return r
    o.pop('error', None)
    try:
        h = body.decode(resp.encoding or 'utf-8', 'replace')
    except LookupError:
        h = body.decode('utf-8', 'replace')
    low = h.lower()
    imgs = re.findall(r'<img\b[^>]*>', h, re.I)
    title = re.search(r'<title[^>]*>(.*?)</title>', h, re.I | re.S)
    years = [int(y) for y in re.findall(r'(?:©|&copy;|copyright)[^<]{0,40}?(20[0-2]\d)', h, re.I)]
    gen = re.search(r'<meta[^>]+generator[^>]+content=["\']([^"\']{1,60})', h, re.I)
    o.update(status=resp.status_code, sec=round(time.time() - t0, 1), kb=len(body) // 1024, final=urlparse(resp.url).netloc,
             title=re.sub(r'\s+', ' ', title[1]).strip()[:100] if title else '',
             desc=bool(re.search(r'<meta[^>]+(?:name|property)=["\']?(?:og:)?description', h, re.I)),
             mobile='viewport' in low, h1=len(re.findall(r'<h1\b', low)), schema='ld+json' in low, tel='tel:' in low, form='<form' in low,
             imgs=len(imgs), noalt=sum(not re.search(r'\balt=["\'][^"\']+', i, re.I) for i in imgs), scripts=low.count('<script'),
             wp='wp-content' in low, gen=gen[1] if gen else '', year=max(years) if years else None,
             ga='googletagmanager' in low or 'google-analytics' in low, pixel='fbevents' in low, callrail='callrail' in low,
             hsts='strict-transport-security' in resp.headers, mixed=len(re.findall(r'src=["\']http://', low)),
             parked=bool(re.search(r'domain (?:is )?for sale|buy this domain|connectyourdomain|parked free|coming soon|under construction', low)) and len(body) < 400_000)
    if r['country'] in EMAIL_OK and not r['email']:
        mails = [m.lower() for m in re.findall(r'mailto:([\w.+-]+@[\w-]+\.[\w.]{2,12})', h)]
        r['email'] = mails[0] if mails else None
    return r


def safe_check(r):
    try:
        return check(r)
    except Exception as e:  # one odd site must not stop the survey
        r['audit'] = {'error': type(e).__name__}
        return r


def mail_ok(domain):
    try:
        out = subprocess.run(['dig', '+short', '+time=3', '+tries=1', 'MX', domain], capture_output=True, text=True, errors='replace').stdout
    except Exception:
        return False
    return bool(re.search(r'\d+ \S+\.', out))


if __name__ == '__main__':
    rows = places()
    print('checking', len(rows), flush=True)
    t = time.time()
    with ThreadPoolExecutor(90) as pool:
        rows = list(pool.map(safe_check, rows))
        domains = sorted({r['email'].split('@')[1] for r in rows if r['email'] and '@' in r['email']})
        good = dict(zip(domains, pool.map(mail_ok, domains)))
    for r in rows:
        r['mx'] = good.get(r['email'].split('@')[1]) if r['email'] and '@' in r['email'] else None
    print('done', round(time.time() - t), 's', Counter((r['country'], bool(r['audit'].get('status'))) for r in rows), 'emails', sum(bool(r['mx']) for r in rows))
    open('cert.pem', 'wb').write(base64.b64decode(os.environ['CERT']))
    gzip.open('survey.gz', 'wt', encoding='utf-8').write(json.dumps(rows))
    subprocess.run('openssl smime -encrypt -binary -aes256 -outform DER -in survey.gz -out survey.der cert.pem', shell=True, check=True)
