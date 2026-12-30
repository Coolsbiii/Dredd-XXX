#!/usr/bin/env python3
"""Build the Official Dredd XXX catalogue.

Pulls the official site's own WordPress catalogue (officialdreddxxx.com: 172 scenes with
Dredd's blurbs, dates, categories, pornstars and posters) and marries it to the free
full-length copies of Dredd's scenes on the mirrors that carry them (fullporner's DREDD
tag, porntrex's Dredd model page). Every playable record is a complete scene (>= 20 min);
nothing shorter ships.

Output: data/site.json
"""

import concurrent.futures
import datetime
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")

SITE = "https://officialdreddxxx.com"
# Complete scene floor: anything shorter than this is a clip/trailer and never ships.
MIN_FULL_SEC = 20 * 60
# Bounded crawls.
MAX_OFFICIAL_PAGES = 4
MAX_FULLPORNER_PAGES = 20
MAX_PORNTRex_PAGES = 6
MAX_FPO_PAGES = 40
MAX_BUBBLECUM_PAGES = 10
MAX_VIRAL_PAGES = 20
MAX_WATCHPORN_PAGES = 40
MAX_HOOPORN_PAGES = 30
MAX_TRAHKINO_PAGES = 4

# Compilation reuploads (best-of, collections, volumes) never ship: every entry is one scene.
COMPILATION_RE = re.compile(
    r"\b(compilation|compilations|cumpilation|cumpilations|best[ -]?of|collection|anthology"
    r"|mega ?pack|marathon|mixtape|vol\.? ?\d|volume ?\d|scenes? ?\d+ ?- ?\d+|part ?\d+ ?of ?\d+)\b",
    re.I,
)
# Mirror preference when the same scene exists on several sites.
SOURCE_RANK = {"curated": 9, "fullporner": 7, "watchporn": 6, "hooporn": 5, "fpo": 4, "viral": 3,
               "bubblecum": 2, "trahkino": 2, "porntrex": 1}

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# Words that never help identify a performer when matching titles to mirrors.
GENERIC = {
    "pov", "anal", "porn", "scene", "video", "xxx", "dredd", "and", "the", "a", "an",
    "with", "her", "his", "big", "butt", "ass", "tits", "boobs", "orgy", "threesome",
    "compilation", "full", "hd", "4k", "part", "upcoming", "new", "official",
}

# Free-mirror scenes without an official blurb still need categories: keyword map over
# the official category vocabulary.
CATEGORY_WORDS = {
    "anal": ["anal", "assfuck", "ass fuck", "ass to mouth", "atm"],
    "anal-cream-pie": ["creampie", "cream pie", "cum inside", "creampied"],
    "ball-sucking": ["ball sucking", "balls", "sucking balls", "licking balls"],
    "big-boobs": ["big tits", "big boobs", "busty", "huge tits", "big boob"],
    "big-butt": ["big ass", "big butt", "pawg", "bubble butt", "thick ass", "big booty"],
    "deep-throat": ["deep throat", "deepthroat", "deep-throated", "throat"],
    "gaping": ["gaping", "gape", "gaped"],
    "natural-body": ["natural", "no implants"],
    "nice-body": ["nice body", "slim", "petite", "athletic"],
    "oral-swallow": ["swallow", "cum swallow", "oral", "blowjob"],
    "pov-blowjob": ["pov blowjob", "pov", "blowjob"],
    "puffy-pussy": ["puffy pussy"],
    "red-hair": ["redhead", "red hair", "ginger"],
    "red-head": ["redhead", "red hair"],
    "rimming": ["rimming", "rimjob", "eat ass", "ass eating"],
    "small-girl": ["petite", "small", "tiny"],
    "interracial": ["interracial", "bbc", "big black cock", "black cock"],
    "milf": ["milf", "mature", "mom"],
    "teen": ["teen", "college"],
    "brunette": ["brunette"],
    "blonde": ["blonde", "blond"],
    "latina": ["latina", "latin"],
    "asian": ["asian"],
    "ebony": ["ebony", "black girl", "black babe"],
    "squirt": ["squirt"],
    "facial": ["facial", "cum on face", "cumshot"],
    "hardcore": ["hardcore"],
    "onlyfans": ["onlyfans"],
    "bbw": ["bbw", "chubby", "curvy"],
    "feet": ["feet", "footjob"],
}
# Map the homepage-official slugs onto the keyword slugs above so both share names.
SLUG_ALIASES = {
    "anal-cream-pie": ["creampie"],
    "big-boobs": ["big tits", "big boobs"],
    "big-butt": ["big ass", "big butt"],
    "oral-swallow": ["oral", "swallow"],
    "pov-blowjob": ["pov", "blowjob"],
    "red-hair": ["redhead"],
    "red-head": ["redhead"],
    "small-girl": ["petite"],
}

REPORT = []


def report(line):
    REPORT.append(line)


def http_get(url, timeout=30, tries=3):
    """GET a page with retries; returns text ("" on final failure)."""
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                charset = r.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="ignore")
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as e:
            last = e
            time.sleep(1.5 * (attempt + 1))
    print(f"  ! GET failed {url}: {last}", flush=True)
    return ""


def clean_text(s):
    out = html.unescape(s or "")
    for _ in range(2):
        un = html.unescape(out)
        if un == out:
            break
        out = un
    return re.sub(r"\s+", " ", out).strip()


def strip_tags(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return clean_text(s)


def parse_duration(text):
    """HH:MM:SS / MM:SS / H:MM:SS -> seconds (0 when unparseable)."""
    if not text:
        return 0
    m = re.search(r"(\d+):(\d{1,2})(?::(\d{1,2}))?", text)
    if not m:
        return 0
    a, b, c = m.groups()
    if c is not None:
        return int(a) * 3600 + int(b) * 60 + int(c)
    return int(a) * 60 + int(b)


def slug_tokens(title):
    t = clean_text(title).lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return {w for w in t.split() if len(w) > 1 and w not in GENERIC}


# --------------------------------------------------------------------------- official site

def fetch_taxonomy(tax):
    """id -> {name, slug, count} for a WP taxonomy."""
    out = {}
    for page in range(1, 6):
        url = f"{SITE}/wp-json/wp/v2/{tax}?per_page=100&page={page}&_fields=id,name,slug,count"
        body = http_get(url)
        if not body:
            break
        try:
            arr = json.loads(body)
        except ValueError:
            break
        if not isinstance(arr, list) or not arr:
            break
        for t in arr:
            out[t.get("id")] = {
                "name": clean_text(t.get("name", "")),
                "slug": t.get("slug", ""),
                "count": int(t.get("count") or 0),
            }
        if len(arr) < 100:
            break
    print(f"taxonomy {tax}: {len(out)} terms", flush=True)
    return out


def fetch_official_scenes(categories, pornstars):
    """All official scenes from the WP REST API, with Dredd's blurb, poster and terms."""
    scenes = []
    for page in range(1, MAX_OFFICIAL_PAGES + 1):
        url = (
            f"{SITE}/wp-json/wp/v2/scene?per_page=100&page={page}"
            "&_fields=id,slug,date,link,title,content,pornstar,scene-category,yoast_head_json"
        )
        body = http_get(url)
        if not body:
            break
        try:
            arr = json.loads(body)
        except ValueError:
            break
        if not isinstance(arr, list) or not arr:
            break
        for p in arr:
            content = (p.get("content") or {}).get("rendered", "")
            # Blurb = first paragraph before the player embed.
            pre = content.split("kgvid_wrapper")[0]
            m = re.search(r"<p>(.*?)</p>", pre, re.S)
            blurb = strip_tags(m.group(1)) if m else ""
            blurb = blurb.replace("BECOME A MEMBER AND WATCH THE ENTIRE SCENE!", "").strip()
            og = ((p.get("yoast_head_json") or {}).get("og_image") or [])
            thumb = og[0].get("url", "") if og else ""
            tm = re.search(r'https://[^"\s]+\.mp4', content)
            cats = [(categories.get(i) or {}) for i in (p.get("scene-category") or [])]
            stars = [(pornstars.get(i) or {}) for i in (p.get("pornstar") or [])]
            scenes.append({
                "officialId": str(p.get("id", "")),
                "slug": p.get("slug", ""),
                "title": clean_text((p.get("title") or {}).get("rendered", "")),
                "date": (p.get("date") or "")[:10],
                "link": p.get("link", ""),
                "blurb": blurb,
                "thumb": thumb,
                "trailer": tm.group(0) if tm else "",
                "categories": [c for c in cats if c.get("name")],
                "pornstars": [s for s in stars if s.get("name")],
                "upcoming": any((c.get("slug") == "upcoming") for c in cats),
            })
        print(f"official scenes page {page}: {len(arr)} (total {len(scenes)})", flush=True)
        report(f"official scenes page {page}: {len(arr)}")
        if len(arr) < 100:
            break
    return scenes


def fetch_home_assets():
    """Hero slider videos from the official homepage HTML (RevSlider data-mp4 attrs)."""
    body = http_get(SITE + "/")
    out = {"hero": [], "cta": []}
    if not body:
        return out
    vids = re.findall(r'(?:https?:)?//officialdreddxxx\.com/wp-content/uploads/[^"\'\s<>]+\.(?:mp4|webm)', body)
    seen = set()
    for v in vids:
        if v.startswith("//"):
            v = "https:" + v
        if v not in seen and "trailer" not in v.lower():
            seen.add(v)
            out["hero"].append(v)
    out["hero"] = out["hero"][:5]
    print(f"home assets: hero {len(out['hero'])}, cta {len(out['cta'])}", flush=True)
    return out


# --------------------------------------------------------------------------- free mirrors

def parse_fullporner_listing(body):
    items = []
    for block in body.split('<div class="video-card">')[1:]:
        b = block[:4000]
        m_link = re.search(r'href="/watch/([0-9a-f]+)"', b)
        if not m_link:
            continue
        m_img = re.search(r'data-src="([^"]+)"', b)
        m_title = re.search(r'class="video-title">\s*<a[^>]*>([^<]+)</a>', b) or re.search(r'<img[^>]*alt="([^"]*)"', b)
        m_dur = re.search(r'<div class="time">([^<]+)</div>', b)
        view = b.split('class="video-view">', 1)[1] if 'class="video-view">' in b else ""
        divs = re.findall(r'<div[^>]*>([^<]*)</div>', view)
        tag = clean_text(divs[0]) if divs else ""
        models = clean_text(divs[1]) if len(divs) > 1 else ""
        items.append({
            "id": m_link.group(1),
            "url": f"https://fullporner.com/watch/{m_link.group(1)}",
            "title": clean_text(m_title.group(1)) if m_title else "",
            "dur": parse_duration(m_dur.group(1) if m_dur else ""),
            "thumb": m_img.group(1) if m_img else "",
            "tag": tag,
            "models": [clean_text(x) for x in models.split(",") if clean_text(x)],
        })
    return items


def fullporner_player(watch_id):
    body = http_get(f"https://fullporner.com/watch/{watch_id}", timeout=25, tries=2)
    if not body:
        return ""
    m = re.search(r'fullporner\.com/player/([0-9a-f]+)/(\d+)', body)
    if not m:
        return ""
    return f"https://fullporner.com/player/{m.group(1)}/{m.group(2)}"


def fetch_fullporner_dredd():
    listed = []
    seen = set()
    for page in range(1, MAX_FULLPORNER_PAGES + 1):
        url = "https://fullporner.com/search?q=dredd" + (f"&p={page}" if page > 1 else "")
        body = http_get(url)
        if not body:
            break
        items = parse_fullporner_listing(body)
        # Keep only DREDD-tagged uploads (the tag is the studio; search also returns noise).
        items = [it for it in items if "dredd" in (it.get("tag", "") + " " + " ".join(it.get("models", [])) + " " + it["title"]).lower()]
        fresh = [it for it in items if it["id"] not in seen]
        for it in fresh:
            seen.add(it["id"])
            listed.append(it)
        print(f"fullporner dredd page {page}: {len(items)} items ({len(fresh)} new, total {len(listed)})", flush=True)
        report(f"fullporner dredd page {page}: {len(items)} items, {len(fresh)} new")
        if not items or not fresh:
            break
    keep = [it for it in listed if it["dur"] >= MIN_FULL_SEC]
    players = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = {ex.submit(fullporner_player, it["id"]): it["id"] for it in keep}
        for fut in concurrent.futures.as_completed(futs):
            wid = futs[fut]
            try:
                players[wid] = fut.result()
            except Exception as e:
                print(f"  ! fullporner player {wid}: {e}", flush=True)
    out = []
    for it in keep:
        p = players.get(it["id"], "")
        if not p:
            continue
        it["source"] = "fullporner"
        it["play"] = {"kind": "iframe", "url": p, "page": it["url"]}
        out.append(it)
    print(f"fullporner dredd: {len(out)} playable of {len(listed)} listed", flush=True)
    return out


def parse_porntrex_listing(body):
    items = []
    for block in body.split('<div class="video-preview-screen video-item')[1:]:
        b = block[:8000]
        m_id = re.search(r'data-item-id="(\d+)"', b)
        m_href = re.search(r'href="(https://www\.porntrex\.com/video/[^"]+)"', b)
        m_alt = re.search(r'<img[^>]*alt="([^"]*)"', b)
        m_thumb = re.search(r'data-src="([^"]+)"', b)
        m_dur = re.search(r'class="durations"[^>]*>(?:<i[^>]*></i>)?\s*([^<]+)<', b)
        if not (m_id and m_href):
            continue
        thumb = m_thumb.group(1) if m_thumb else ""
        if thumb.startswith("//"):
            thumb = "https:" + thumb
        items.append({
            "id": m_id.group(1),
            "url": m_href.group(1),
            "title": clean_text(m_alt.group(1)) if m_alt else "",
            "dur": parse_duration(m_dur.group(1) if m_dur else ""),
            "thumb": thumb,
            "models": ["Dredd"],
            "tag": "DREDD",
        })
    return items


def fetch_porntrex_dredd():
    out = []
    seen = set()
    for page in range(1, MAX_PORNTRex_PAGES + 1):
        url = "https://www.porntrex.com/models/dredd/" + (f"{page}/" if page > 1 else "")
        body = http_get(url)
        if not body:
            break
        items = parse_porntrex_listing(body)
        fresh = [it for it in items if it["id"] not in seen and it["dur"] >= MIN_FULL_SEC]
        for it in fresh:
            seen.add(it["id"])
            it["source"] = "porntrex"
            it["play"] = {"kind": "iframe", "url": f"https://www.porntrex.com/embed/{it['id']}", "page": it["url"]}
            out.append(it)
        print(f"porntrex dredd page {page}: {len(items)} items ({len(fresh)} kept, total {len(out)})", flush=True)
        report(f"porntrex dredd page {page}: {len(items)} items, {len(fresh)} kept")
        if not items or not fresh:
            break
    return out


# --------------------------------------------------------------------------- fpo.xxx

def parse_fpo_listing(body):
    items = []
    for block in re.split(r'<div class="item\s*">', body)[1:]:
        b = block[:4000]
        m = re.search(r'href="(https://www\.fpo\.xxx/video/(\d+)/[^"]*)"', b)
        if not m:
            continue
        m_title = re.search(r'title="([^"]*)"', b)
        m_thumb = re.search(r'data-original="([^"]+)"', b)
        m_dur = re.search(r'<span class="duration">([^<]+)</span>', b)
        items.append({
            "id": m.group(2),
            "url": m.group(1),
            "title": clean_text(m_title.group(1)) if m_title else "",
            "dur": parse_duration(m_dur.group(1) if m_dur else ""),
            "thumb": m_thumb.group(1) if m_thumb else "",
            "models": ["Dredd"],
            "tag": "DREDD",
        })
    return items


def fetch_fpo_dredd():
    """fpo.xxx's Dredd model page (KVS: /video/<id>/ pages, /embed/<id>/ iframe player)."""
    out = []
    seen = set()
    for page in range(1, MAX_FPO_PAGES + 1):
        url = "https://www.fpo.xxx/models/dredd/" + (f"{page}/" if page > 1 else "")
        body = http_get(url)
        if not body:
            break
        items = parse_fpo_listing(body)
        new_ids = [it for it in items if it["id"] not in seen]
        if not items or not new_ids:
            break
        for it in items:
            seen.add(it["id"])
        fresh = [it for it in new_ids if it["dur"] >= MIN_FULL_SEC]
        for it in fresh:
            it["source"] = "fpo"
            it["play"] = {"kind": "iframe", "url": f"https://www.fpo.xxx/embed/{it['id']}/", "page": it["url"]}
            out.append(it)
        print(f"fpo dredd page {page}: {len(items)} items ({len(fresh)} kept, total {len(out)})", flush=True)
        report(f"fpo dredd page {page}: {len(items)} items, {len(fresh)} kept")
    print(f"fpo dredd: {len(out)} full-length kept", flush=True)
    return out


# --------------------------------------------------------------------------- bubblecum.to

def parse_bubblecum_listing(body):
    items = []
    parts = re.split(r'<a class="card" href="(https://www\.bubblecum\.to/video/[^"]+)"', body)[1:]
    for i in range(0, len(parts) - 1, 2):
        url = parts[i]
        b = parts[i + 1][:4000]
        m_title = re.search(r'title="([^"]*)"', b)
        m_thumb = re.search(r'data-original="([^"]+)"', b)
        m_dur = re.search(r'<div class="sticky">([^<]+)</div>', b)
        slug = url.rstrip("/").rsplit("/", 1)[-1]
        items.append({
            "id": slug,
            "url": url,
            "title": clean_text(m_title.group(1)) if m_title else "",
            "dur": parse_duration(m_dur.group(1) if m_dur else ""),
            "thumb": m_thumb.group(1) if m_thumb else "",
            "models": ["Dredd"],
            "tag": "DREDD",
        })
    return items


def bubblecum_embed(item):
    """The embed needs the numeric video id, which only the watch page carries."""
    body = http_get(item["url"], timeout=25, tries=2)
    if not body:
        return ""
    m = re.search(r"video_id:\s*'(\d+)'", body)
    return f"https://www.bubblecum.to/embed/{m.group(1)}" if m else ""


def fetch_bubblecum_dredd():
    listed = []
    seen = set()
    for page in range(1, MAX_BUBBLECUM_PAGES + 1):
        base = "https://www.bubblecum.to/models/dredd/"
        url = base if page == 1 else base + f"{page}/"
        body = http_get(url)
        if not body and page > 1:
            body = http_get(base + f"?page={page}")
        if not body:
            break
        items = parse_bubblecum_listing(body)
        fresh = [it for it in items if it["id"] not in seen]
        for it in fresh:
            seen.add(it["id"])
            listed.append(it)
        print(f"bubblecum dredd page {page}: {len(items)} items ({len(fresh)} new, total {len(listed)})", flush=True)
        report(f"bubblecum dredd page {page}: {len(items)} items, {len(fresh)} new")
        if not items or not fresh:
            break
    keep = [it for it in listed if it["dur"] >= MIN_FULL_SEC]
    embeds = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = {ex.submit(bubblecum_embed, it): it["id"] for it in keep}
        for fut in concurrent.futures.as_completed(futs):
            sid = futs[fut]
            try:
                embeds[sid] = fut.result()
            except Exception as e:
                print(f"  ! bubblecum embed {sid}: {e}", flush=True)
    out = []
    for it in keep:
        e = embeds.get(it["id"], "")
        if not e:
            continue
        it["source"] = "bubblecum"
        it["play"] = {"kind": "iframe", "url": e, "page": it["url"]}
        out.append(it)
    print(f"bubblecum dredd: {len(out)} playable of {len(listed)} listed", flush=True)
    return out


# --------------------------------------------------------------------------- viralxxxporn.com

def parse_viral_listing(body):
    items = []
    parts = re.split(r'<a class="vx-media" href="(https://viralxxxporn\.com/video/(\d+)/[^"]+)" title="([^"]*)"', body)
    # re.split with 3 groups -> [pre, url, id, title, tail, url, id, title, ...]
    for i in range(1, len(parts) - 3, 4):
        url, vid, title = parts[i], parts[i + 1], parts[i + 2]
        b = parts[i + 3][:4000]
        m_thumb = re.search(r'data-original="([^"]+)"', b)
        m_dur = re.search(r'<div class="vx-duration">([^<]+)</div>', b)
        items.append({
            "id": vid,
            "url": url,
            "title": clean_text(title),
            "dur": parse_duration(m_dur.group(1) if m_dur else ""),
            "thumb": m_thumb.group(1) if m_thumb else "",
            "models": ["Dredd"],
            "tag": "DREDD",
        })
    return items


def fetch_viral_dredd():
    out = []
    seen = set()
    for page in range(1, MAX_VIRAL_PAGES + 1):
        url = "https://viralxxxporn.com/models/dredd/" + (f"{page}/" if page > 1 else "")
        body = http_get(url)
        if not body:
            break
        items = parse_viral_listing(body)
        new_ids = [it for it in items if it["id"] not in seen]
        if not items or not new_ids:
            break
        for it in items:
            seen.add(it["id"])
        fresh = [it for it in new_ids if it["dur"] >= MIN_FULL_SEC]
        for it in fresh:
            it["source"] = "viral"
            it["play"] = {"kind": "iframe", "url": f"https://viralxxxporn.com/embed/{it['id']}/", "page": it["url"]}
            out.append(it)
        print(f"viral dredd page {page}: {len(items)} items ({len(fresh)} kept, total {len(out)})", flush=True)
        report(f"viral dredd page {page}: {len(items)} items, {len(fresh)} kept")
    print(f"viral dredd: {len(out)} full-length kept", flush=True)
    return out


# --------------------------------------------------------------------------- watchporn.to

def parse_watchporn_listing(body):
    items = []
    parts = re.split(r'<a class="wp-card__link" href="(https://watchporn\.to/video/(\d+)/[^"]+)" title="([^"]*)"', body)
    for i in range(1, len(parts) - 3, 4):
        url, vid, title = parts[i], parts[i + 1], parts[i + 2]
        b = parts[i + 3][:4000]
        m_dur = re.search(r'<span class="wp-dur">([^<]+)</span>', b)
        m_thumb = re.search(r'<img class="thumb" src="([^"]+)"', b)
        items.append({
            "id": vid,
            "url": url,
            "title": clean_text(title),
            "dur": parse_duration(m_dur.group(1) if m_dur else ""),
            "thumb": m_thumb.group(1) if m_thumb else "",
            "models": ["Dredd"],
            "tag": "DREDD",
        })
    return items


def fetch_watchporn_dredd():
    out = []
    seen = set()
    for page in range(1, MAX_WATCHPORN_PAGES + 1):
        url = "https://watchporn.to/models/dredd/" + (f"{page}/" if page > 1 else "")
        body = http_get(url)
        if not body:
            break
        items = parse_watchporn_listing(body)
        new_ids = [it for it in items if it["id"] not in seen]
        if not items or not new_ids:
            break
        for it in items:
            seen.add(it["id"])
        fresh = [it for it in new_ids if it["dur"] >= MIN_FULL_SEC]
        for it in fresh:
            it["source"] = "watchporn"
            it["play"] = {"kind": "iframe", "url": f"https://watchporn.to/embed/{it['id']}/", "page": it["url"]}
            out.append(it)
        print(f"watchporn dredd page {page}: {len(items)} items ({len(fresh)} kept, total {len(out)})", flush=True)
        report(f"watchporn dredd page {page}: {len(items)} items, {len(fresh)} kept")
    print(f"watchporn dredd: {len(out)} full-length kept", flush=True)
    return out


# --------------------------------------------------------------------------- hooporn.com

def parse_hooporn_listing(body):
    """Cards are /watch/<hex> anchors with the alt title, a data-src thumb and a .time div."""
    items = {}
    for m in re.finditer(r'href="(/watch/[a-f0-9]+)"', body):
        path = m.group(1)
        wid = path.rsplit("/", 1)[-1]
        window = body[m.end(): m.end() + 800]
        alt = re.search(r'alt="([^"]{3,200})"', window)
        txt = re.search(r">([^<]{3,200})</a>", window)
        dur = re.search(r'class="time">([^<]+)<', window)
        thumb = re.search(r'data-src="([^"]+)"', window)
        title = clean_text(alt.group(1)) if alt else (clean_text(txt.group(1)) if txt else "")
        cur = items.get(wid)
        thumb_url = thumb.group(1) if thumb else ""
        if thumb_url.startswith("//"):
            thumb_url = "https:" + thumb_url
        if cur is None:
            items[wid] = {
                "id": wid,
                "url": "https://hooporn.com" + path,
                "title": title,
                "dur": parse_duration(dur.group(1) if dur else ""),
                "thumb": thumb_url,
                "models": ["Dredd"],
                "tag": "DREDD",
            }
        else:
            if not cur["title"] and title:
                cur["title"] = title
            if not cur["dur"] and dur:
                cur["dur"] = parse_duration(dur.group(1))
            if not cur["thumb"] and thumb_url:
                cur["thumb"] = thumb_url
    return list(items.values())


def hooporn_embed(item):
    """hooporn wraps its player: the watch page carries the vid.hooporn.com iframe."""
    body = http_get(item["url"], timeout=25, tries=2)
    if not body:
        return ""
    m = re.search(r'<iframe[^>]+src="([^"]+)"', body)
    if not m:
        return ""
    src = m.group(1)
    if src.startswith("//"):
        src = "https:" + src
    return src if ("hooporn" in src or "/embed" in src) else ""


def fetch_hooporn_dredd():
    listed = {}
    base = "https://hooporn.com/studio/dredd"
    for page in range(1, MAX_HOOPORN_PAGES + 1):
        items = []
        if page == 1:
            body = http_get(base)
            items = parse_hooporn_listing(body) if body else []
        else:
            # Pagination shape varies between KVS forks: take the first URL that yields
            # watch ids we have not seen yet.
            for url in (base + f"/{page}/", base + f"/{page}", base + f"?page={page}", base + f"/page/{page}/"):
                body = http_get(url)
                if not body:
                    continue
                got = parse_hooporn_listing(body)
                if got and any(it["id"] not in listed for it in got):
                    items = got
                    break
        fresh = [it for it in items if it["id"] not in listed]
        for it in fresh:
            listed[it["id"]] = it
        print(f"hooporn dredd page {page}: {len(items)} items ({len(fresh)} new, total {len(listed)})", flush=True)
        report(f"hooporn dredd page {page}: {len(items)} items, {len(fresh)} new")
        if not items or not fresh:
            break
    keep = [it for it in listed.values() if it["dur"] >= MIN_FULL_SEC]
    embeds = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(hooporn_embed, it): it["id"] for it in keep}
        for fut in concurrent.futures.as_completed(futs):
            sid = futs[fut]
            try:
                embeds[sid] = fut.result()
            except Exception as e:
                print(f"  ! hooporn embed {sid}: {e}", flush=True)
    out = []
    for it in keep:
        e = embeds.get(it["id"], "")
        if not e:
            continue
        it["source"] = "hooporn"
        it["play"] = {"kind": "iframe", "url": e, "page": it["url"]}
        out.append(it)
    print(f"hooporn dredd: {len(out)} playable of {len(listed)} listed", flush=True)
    return out


def parse_trahkino_listing(body):
    items = []
    for block in body.split('<div class="item')[1:]:
        b = block[:4000]
        m = re.search(r'<a href="(https://trahkino\.cc/video/[^"]+?/(\d+)/)"', b)
        if not m:
            continue
        url, vid = m.group(1), m.group(2)
        tm = re.search(r'<strong class="title">(.*?)</strong>', b, re.S)
        title = strip_tags(tm.group(1)) if tm else ""
        dm = re.search(r'<div class="duration">(.*?)</div>', b, re.S)
        dur = parse_duration(dm.group(1)) if dm else 0
        im = re.search(r'<img class="thumb" src="([^"]+)"', b)
        thumb = im.group(1) if im else ""
        if title and url.startswith("https://trahkino.cc/video/"):
            items.append({"id": vid, "title": title, "dur": dur, "thumb": thumb, "url": url})
    return items


def fetch_trahkino_dredd():
    """Full Dredd XXX OnlyFans scenes reposted on TrahKino (search: dreddxxx)."""
    listed = {}
    base = "https://trahkino.cc/search-1/dreddxxx/"
    for page in range(1, MAX_TRAHKINO_PAGES + 1):
        url = base if page == 1 else base + f"?from_videos={page}"
        body = http_get(url)
        items = parse_trahkino_listing(body) if body else []
        fresh = [it for it in items if it["id"] not in listed]
        for it in fresh:
            listed[it["id"]] = it
        print(f"trahkino dredd page {page}: {len(items)} items ({len(fresh)} new, total {len(listed)})", flush=True)
        report(f"trahkino dredd page {page}: {len(items)} items, {len(fresh)} new")
        if not items or not fresh:
            break
    out = []
    for it in listed.values():
        # The search also returns unrelated clips: only named Dredd scenes ship.
        if "dredd" not in it["title"].lower():
            continue
        if it["dur"] < MIN_FULL_SEC or not scene_tokens(it["title"]):
            continue
        it["source"] = "trahkino"
        it["models"] = []
        it["play"] = {"kind": "iframe", "url": f"https://trahkino.cc/embed/{it['id']}", "page": it["url"]}
        out.append(it)
    print(f"trahkino dredd: {len(out)} full-length of {len(listed)} listed", flush=True)
    return out


def load_extras():
    """Hand-verified full-length mirrors that the site crawls cannot reach (extras.json)."""
    path = os.path.join(HERE, "extras.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        arr = json.load(fh)
    out = []
    for x in arr:
        dur = int(x.get("dur") or 0)
        embed = x.get("embed", "")
        title = clean_text(x.get("title", ""))
        if not title or not embed or dur < MIN_FULL_SEC:
            continue
        vid = "extra-" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        out.append({
            "id": vid,
            "title": title,
            "dur": dur,
            "thumb": x.get("thumb", ""),
            "models": x.get("models", []) or [],
            "source": x.get("source", "curated"),
            "url": x.get("page", embed),
            "play": {"kind": "iframe", "url": embed, "page": x.get("page", embed)},
            "forceOfficialSlug": x.get("officialSlug", ""),
        })
    return out


# --------------------------------------------------------------------------- matching
SIG_STOP = {
    "the", "a", "an", "and", "of", "to", "in", "on", "with", "her", "his", "he", "she", "it",
    "for", "at", "by", "full", "hd", "4k", "xxx", "porn", "porno", "video", "scene", "part",
    "new", "official", "dredd", "onlyfans", "dreddxxx", "romp",
}
DATE_RE = re.compile(r"\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b|\b\d{1,2}[./]\d{1,2}\b")


def scene_tokens(title):
    t = clean_text(title).lower()
    t = re.sub(r"[\[(][^\])]*[\])]", " ", t)
    t = DATE_RE.sub(" ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return {w for w in t.split() if len(w) > 1 and w not in SIG_STOP}


def dedupe_free(free):
    """One copy per scene.

    Exact match on the token signature; or a mirror re-title of the same upload: runtime
    within 20 s and at least half the title words shared (Jaccard >= 0.5). The better copy
    (official-matched, then source rank, then longer) wins.
    """
    def rank(f):
        return (1 if f.get("official") else 0, SOURCE_RANK.get(f.get("source"), 0), f["dur"])

    kept = []
    for f in sorted(free, key=rank, reverse=True):
        toks = scene_tokens(f["title"])
        sig = " ".join(sorted(toks))
        dur = f["dur"]
        dup = False
        for k in kept:
            if sig and k["_sig"] == sig:
                dup = True
                break
            if abs(k["dur"] - dur) <= 20 and toks and k["_toks"]:
                inter = len(toks & k["_toks"])
                union = len(toks | k["_toks"])
                if union and inter / union >= 0.5:
                    dup = True
                    break
        if dup:
            continue
        f["_toks"] = toks
        f["_sig"] = sig
        kept.append(f)
    for k in kept:
        k.pop("_toks", None)
        k.pop("_sig", None)
    return kept


def final_dedupe(scenes):
    """Second sweep over the finished list: mirror re-titles that survived the build
    (same runtime within 4 s and at least a third of title words shared). Official scenes
    are never dropped against each other."""
    def rank(s):
        return (1 if s.get("official") else 0, SOURCE_RANK.get(s.get("source"), 0), s["dur"])

    kept = []
    for s in sorted(scenes, key=rank, reverse=True):
        toks = scene_tokens(s["title"])
        dup = False
        for k in kept:
            if s.get("official") and k.get("official"):
                # The official site itself re-posts a scene under the same title a second time
                # ("Chloe Amour" 2025 and 2026, "Summer Vixen", "Gia Derza"); keep one row, never
                # a distinct scene.
                if toks and toks == k["_toks"] and abs(k["dur"] - s["dur"]) <= 15:
                    dup = True
                    break
                continue
            if abs(k["dur"] - s["dur"]) <= 4 and toks and k["_toks"]:
                inter_set = toks & k["_toks"]
                inter = len(inter_set)
                union = len(toks | k["_toks"])
                if union and inter / union >= 0.34:
                    dup = True
                    break
                if inter >= 2 and inter_set == toks:
                    dup = True
                    break
        if dup:
            continue
        s["_toks"] = toks
        kept.append(s)
    for k in kept:
        k.pop("_toks", None)
    return kept


# --------------------------------------------------------------------------- matching (official)

def performer_groups(title):
    """Performer name token groups from an official scene title ("A and B" / "A & B")."""
    parts = re.split(r"\s*(?:&|,|\+|\band\b)\s*", title or "", flags=re.I)
    groups = []
    for p in parts:
        toks = [w for w in re.findall(r"[a-z0-9]+", p.lower()) if w not in GENERIC and len(w) > 1]
        if toks:
            groups.append(toks)
    return groups


def fuzzy_eq(a, b):
    """True when two name tokens are equal or tolerate typos (the official site has typos:
    "Lily Alocott" for Alcott, "Chloe Amore" for Amour, "Abby"/"Abbie"). Short names allow
    one edit ("Ari"/"Aria"); longer names allow two. Same first letter."""
    if a == b:
        return True
    if not a or not b or a[0] != b[0] or min(len(a), len(b)) < 3 or abs(len(a) - len(b)) > 2:
        return False
    limit = 1 if min(len(a), len(b)) < 5 else 2
    if abs(len(a) - len(b)) > limit:
        return False
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        if min(cur) > limit:
            return False
        prev = cur
    return prev[-1] <= limit


def name_stem(t):
    """Collapse the common -ie/-y spelling split ("Abbie" -> "Abby")."""
    return t[:-2] + "y" if t.endswith("ie") and len(t) > 3 else t


def token_hit(w, toks):
    """True when a performer name token appears in a scene's tokens, tolerating typos,
    short-name variants and run-together spellings ("Annalingus" for "Ana Lingus")."""
    for t in toks:
        if fuzzy_eq(w, t) or fuzzy_eq(name_stem(w), name_stem(t)):
            return True
    if len(w) >= 6:
        for a in toks:
            for b in toks:
                if a != b and fuzzy_eq(w, a + b):
                    return True
    return False


def group_hits(groups, toks):
    """(performer groups fully found, name tokens matched) inside a scene's token set."""
    hit_groups = 0
    hit_tokens = 0
    for g in groups:
        if all(token_hit(w, toks) for w in g):
            hit_groups += 1
            hit_tokens += len(g)
    return hit_groups, hit_tokens


def name_match(groups, toks):
    """All performer groups present in the token set."""
    return all(token_hit(w, toks) for g in groups for w in g)


# --------------------------------------------------------------------------- performers

PERF_DESCRIPTOR = {"anal", "scene", "video", "xxx", "porn", "pov", "part", "upcoming", "round"}
PERF_SKIP = {"dredd", "dreddxxx", "dredd xxx", "onlyfans", "officialdreddxxx"}


def name_tokens(name):
    return re.findall(r"[a-z0-9]+", clean_text(name or "").lower())


def pretty_name(name):
    """Display spelling for a performer name; mirror sites send all-lowercase names and the
    official site occasionally slips one lowercase word into a title ("Jennifer white")."""
    name = re.sub(r"\s+", " ", clean_text(name or "")).strip()
    if not name:
        return ""
    small = {"the", "of", "de", "la", "le", "van", "von", "da", "di"}
    out = []
    for w in name.split(" "):
        if len(w) > 1 and w == w.lower() and w not in small:
            w = w[:1].upper() + w[1:]
        elif w and w[0].islower() and w not in small:
            w = w[:1].upper() + w[1:]
        out.append(w)
    return " ".join(out)


# FullPorner's model line mixes tags in with names; these are never a performer.
MODEL_JUNK = {
    "curvy", "madness", "can't", "cant", "gonzo", "sharing", "eager", "indian", "mammaries",
    "stacked", "thick", "tunnel", "king", "janson", "backdoorgf", "julesjordan", "big", "ass",
    "tits", "pov", "onlyfans", "step", "bbc", "anal", "teen", "milf", "petite", "busty", "ebony",
    "latina", "blonde", "brunette", "amateur", "homemade", "reality", "public", "outdoor",
    "leaked", "exclusive",
}


class PerformerBook:
    """One canonical performer entry per person. Official titles define the canonical spelling;
    mirror model names (lower-case or typo'd) fold into it by token match."""

    def __init__(self):
        self.entries = []

    def _find(self, toks, strict):
        for e in self.entries:
            if e["toks"] == toks:
                return e
        if not toks:
            return None
        if not strict:
            joined = "".join(toks)
            for e in self.entries:
                ej = "".join(e["toks"])
                if ej == joined or (min(len(ej), len(joined)) >= 5 and fuzzy_eq(ej, joined)):
                    return e
        for e in self.entries:
            if len(e["toks"]) != len(toks):
                continue
            ok = True
            for i, (a, b) in enumerate(zip(e["toks"], toks)):
                if a == b:
                    continue
                last = i == len(toks) - 1
                if strict:
                    similar = fuzzy_eq(a, b) and (min(len(a), len(b)) >= 5 or (last and min(len(a), len(b)) >= 4))
                else:
                    similar = fuzzy_eq(a, b) or fuzzy_eq(name_stem(a), name_stem(b))
                if not similar:
                    ok = False
                    break
            if ok:
                return e
        return None

    def add_official(self, name):
        toks = name_tokens(name)
        if not toks:
            return None
        e = self._find(toks, strict=True)
        if e is None:
            e = {"name": name, "slug": "-".join(toks), "toks": toks}
            self.entries.append(e)
        return e

    def add_other(self, name):
        raw = pretty_name(name)
        toks = name_tokens(raw)
        if not toks:
            return None
        e = self._find(toks, strict=False)
        if e is None:
            e = {"name": raw, "slug": "-".join(toks), "toks": toks}
            self.entries.append(e)
        return e


    def add_mined(self, name):
        """Add or match a name mined from an obfuscated mirror title. A lone first name
        resolves to the one roster entry that starts with it ("Lolly" -> Lolly Dames)."""
        toks = name_tokens(name)
        if not toks:
            return None
        if len(toks) == 1 and len(toks[0]) >= 4:
            e = self._find(toks, strict=False)
            if e:
                return e
            hits = []
            for x in self.entries:
                if not x["toks"]:
                    continue
                a = x["toks"][0]
                if a == toks[0] or fuzzy_eq(a, toks[0]) or fuzzy_eq(name_stem(a), name_stem(toks[0])):
                    hits.append(x)
            if len(hits) == 1:
                return hits[0]
            if len(hits) > 1:
                return None  # "Violet" could be Starr or Myers; leave it off this scene
        return self.add_other(name)


# Words that never belong to a performer name in the obfuscated mirror titles (they swap in
# "ded"/"fredd" for Dredd, "porn"/"xxx"/"hot"/"bbc" over other words, etc.).
MINE_STOP = {
    "porn", "porno", "sex", "sexy", "hot", "xxx", "ded", "fredd", "dredd", "dreddxxx", "bbc",
    "rq", "onlyfans", "only4ans", "onlyxxx", "xxx4ans", "xxxy", "sexyy", "video", "videos",
    "full", "romp", "round", "part", "anal", "threesome", "hardcore", "livestream", "stream",
    "live", "sextape", "vs", "and", "with", "her", "his", "gets", "get", "takes", "take", "took",
    "share", "shares", "fucks", "fucked", "fucking", "bangs", "banged", "stretches", "stretched",
    "gaped", "oils", "by", "from", "for", "the", "a", "an", "of", "to", "in", "on", "at", "xsex",
    "xnx", "freex", "milf", "teen", "chick", "bigdick", "goth", "goddess", "redhead", "redheads",
    "asians", "inked", "cum", "cumshot", "facial", "creampie", "doggy", "cowgirl", "missionary",
    "blowjob", "blowjobs", "deepthroat", "interracial", "squirt", "orgy", "gangbang", "step",
    "sister", "daddy", "mom", "mother", "wife", "slut", "whore", "babe", "babes", "girl", "girls",
    "new", "first", "second", "big", "tits", "tit", "ass", "asses", "pussy", "pussies", "boobs",
    "booty", "butt", "hole", "holes", "blonde", "blondes", "brunette", "brunettes", "bombshell",
    "bombshells", "beauty", "beauties", "busty", "petite", "tiny", "temptress", "teacher",
    "teachers", "learns", "dream", "hook", "up", "exotic", "vixen", "sensual", "sensuous",
    "russian", "ebony", "latina", "latinas", "japanese", "pawg", "amateur", "sensation", "queen",
    "loves", "drenched", "tight", "asshole", "fuckdoll", "bitches", "baddie", "cute", "former",
    "tweaking", "aka", "hotwife", "my", "can", "cant", "this", "that", "huge", "massive", "giant",
    "monster", "deep", "hard", "rough", "wild", "time", "woman", "women", "only", "oral", "body",
    "perfect", "pretty", "sweet", "young", "old", "mature", "reality", "public", "outdoor",
    "homemade", "leaked", "exclusive", "official", "scene", "clip", "minute", "minutes", "hour",
    "hours", "min", "mins", "watch", "online", "free", "hd", "tape", "girlfriends", "girlfriend",
    "asian", "dick", "dicks", "cock", "cocks", "sub", "madness", "gonzo", "can't", "cant",
    "sharing", "eager", "mammaries", "stacked", "thick", "tunnel", "king", "janson",
    "backdoorgf", "julesjordan",
}


def clean_mined_name(raw, max_toks=3):
    """Trim a mined name: skip leading filler, cut at the first obfuscation word, tidy
    possessives ("Alexandra Mink's" -> Alexandra Mink) and repeated tokens."""
    c = re.sub(r"[^A-Za-z0-9' ]+", " ", clean_text(raw or ""))
    c = re.sub(r"\b\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?\b", " ", c)
    c = re.sub(r"\b(?:19|20)\d{2}\b", " ", c)
    toks = []
    started = False
    for w in c.split():
        w = w.strip("'")
        if w.lower().endswith("'s"):
            w = w[:-2]
        w = w.strip("'")
        if not w or w.isdigit():
            if started:
                break
            continue
        if w.lower() in MINE_STOP:
            if started:
                break
            continue
        if len(w) < 2 or not re.match(r"^[A-Za-z]", w):
            if started:
                break
            continue
        started = True
        toks.append(w)
        if len(toks) == max_toks:
            break
    while len(toks) > 1 and toks[-1].lower() == toks[0].lower():
        toks.pop()
    if not toks:
        return ""
    if len(toks) == 1 and len(toks[0]) < 4:
        return ""
    return pretty_name(" ".join(toks))


def mine_title_performers(title):
    """Performer names from the explicit shapes mirror titles use ("X vs. Dredd",
    "Dredd - X, Y - OnlyFans", "X Gets Horsecocked", "X & Y")."""
    t = clean_text(title or "")
    t = re.sub(r"\s*[\[(].*?[\])]\s*", " ", t).strip()
    out = []

    def add_parts(s, split_re=r"\s*(?:&|,|\+|\band\b)\s*", max_toks=3):
        parts = [p.strip() for p in re.split(split_re, s, flags=re.I) if p.strip()]
        # "Haley Reed Marilyn and Johnson" -> Haley Reed + Marilyn Johnson
        if len(parts) == 2 and len(name_tokens(parts[1])) == 1 and len(name_tokens(parts[0])) >= 3:
            p0 = parts[0].rsplit(" ", 1)[0]
            moved = parts[0].rsplit(" ", 1)[1] + " " + parts[1]
            parts = [p0, moved]
        for p in parts:
            c = clean_mined_name(p, max_toks)
            if c:
                out.append(c)

    m = re.match(r"^(.+?)\s+vs\.?\s+(?:dredd|ded|fredd)\b", t, re.I)
    if m:
        add_parts(m.group(1))
    m = re.match(r"^(?:dredd|dreddxxx|ded|fredd)\s*[-–:]\s*(.+?)\s*[-–:]\s*(?:only\s*fans?|onlyfans)\b", t, re.I)
    if m:
        add_parts(m.group(1))
    m = re.match(r"^(?:only\s*(?:fans?|4ans?))\s*[-–:]\s*(.+?)\s*[-–:]\s*(?:dredd|ded|fredd|full)\b", t, re.I)
    if m:
        add_parts(m.group(1))
    m = re.match(r"^(?:only\s*(?:fans?|4ans?))\s*[-–:]?\s*(?:\d[\d/ .-]*\s+)?([A-Za-z][A-Za-z' ]+)$", t, re.I)
    if m and len(name_tokens(m.group(1))) <= 5:
        c = clean_mined_name(m.group(1).split(",")[0])
        if c:
            out.append(c)
    m = re.match(r"^(.+?),\s*(?:dredd|ded|fredd)\b", t, re.I)
    if m:
        add_parts(m.group(1))
    m = re.match(r"^([A-Za-z0-9' ]+?)\s+(?:gets?|takes?|took|shares?|oils?|fucks?|bangs?|banged|stretches?|stretched|gaped|live\s*stream|livestream)\b", t, re.I)
    if m:
        add_parts(m.group(1), r"\s*(?:&|\band\b)\s*", max_toks=2)
    m = re.match(r"^([A-Za-z][A-Za-z0-9'. ]+?)\s*&\s*(.+)$", t)
    if m and re.search(r"\b(?:dredd|ded|fredd|onlyfans|bbc|share|shares|gets?|takes?|with|full|anal)\b", t, re.I):
        add_parts(m.group(1))
        c = clean_mined_name(m.group(2))
        if c:
            out.append(c)
    m = re.match(r"^([A-Z][A-Za-z'.-]+(?:\s+[A-Z][A-Za-z'.-]+){1,2})\s+[-–]\s+", t)
    if m:
        add_parts(m.group(1))
    m = re.match(r"^([A-Za-z0-9' ]+?)\s*&\s*([A-Za-z0-9' ]+?)\s*$", t)
    if m:
        add_parts(m.group(1))
        add_parts(m.group(2))
    m = re.match(r"^([A-Za-z0-9'. ]+),\s*([A-Za-z0-9'. ]+)$", t)
    if m and len(name_tokens(t)) <= 6:
        for g in m.groups():
            c = clean_mined_name(g)
            if c:
                out.append(c)
    seen, uniq = set(), []
    for n in out:
        k = " ".join(name_tokens(n))
        if k and k not in seen:
            seen.add(k)
            uniq.append(n)
    return uniq


def title_performer_slugs(title, matcher):
    """Known multi-word performers named in a mirror scene title (mirrors omit the model list
    for most uploads, but the title still carries the star's name, sometimes typo'd)."""
    toks = re.findall(r"[a-z0-9]+", clean_text(title or "").lower())
    n = len(toks)
    out = []
    for e in matcher:
        et = e["toks"]
        m = len(et)
        if m == 1:
            # Run-together alias ("Shinratensei" in a title that says "Shinra Tensei").
            if len(et[0]) < 7:
                continue
            for i in range(n - 1):
                for span in (2, 3):
                    if i + span > n:
                        continue
                    joined = "".join(toks[i:i + span])
                    if fuzzy_eq(et[0], joined) or fuzzy_eq(name_stem(et[0]), name_stem(joined)):
                        out.append(e["slug"])
                        break
                else:
                    continue
                break
            continue
        for i in range(0, n - m + 1):
            ok = True
            for k in range(m):
                a, b = et[k], toks[i + k]
                if a == b or fuzzy_eq(a, b) or fuzzy_eq(name_stem(a), name_stem(b)):
                    continue
                ok = False
                break
            if ok:
                out.append(e["slug"])
                break
    return out


def official_performers(title, tag_names, term_names):
    """Performer display names for an official scene.

    Official titles are the performer line ("Maddie Wren and Iris Leon", "Annalingus Anal").
    The WP `pornstar` tags are unreliable (recent scenes are all tagged UWUTOFU, one is tagged
    Martina Smeraldi for Mei Cornejo, Willow Ryder sits under Diana Lawrence), so tags are only
    used to expand a one-word title part ("Kimmy and Lulu" -> Kimmy Kim / Lulu Chu).
    """
    out = []
    raw_parts = [p.strip(" -–—") for p in re.split(r"\s*(?:&|,|\+|\band\b)\s*", clean_text(title or ""), flags=re.I)]
    parts = []
    for rp in raw_parts:
        m = re.match(r"^(.*?)\s*\((.+)\)\s*$", rp)
        if m:
            parts.extend([m.group(1).strip(), m.group(2).strip()])
        else:
            parts.append(rp)
    for part in parts:
        toks = name_tokens(part)
        if not toks:
            continue
        chosen = part
        best_len = 0
        for tname in list(term_names) + list(tag_names):
            ttoks = name_tokens(tname)
            if not ttoks or len(ttoks) <= best_len:
                continue
            if all(any(fuzzy_eq(w, x) for x in toks) for w in ttoks):
                left = [x for x in toks if not any(fuzzy_eq(w, x) for w in ttoks)]
                if all(x in PERF_DESCRIPTOR or len(x) < 2 for x in left):
                    best_len = len(ttoks)
                    chosen = tname if left else part
        ctoks = name_tokens(chosen)
        for t in tag_names:
            ttoks = name_tokens(t)
            if len(ttoks) > len(ctoks) and ctoks and ttoks[:len(ctoks)] == ctoks:
                chosen = pretty_name(t)
                break
        chosen = re.sub(r"\s+(anal|scene|video|pov)$", "", pretty_name(chosen), flags=re.I).strip()
        if chosen and chosen.lower() not in PERF_SKIP:
            out.append(chosen)
    # De-dupe within a scene while keeping order.
    seen, uniq = set(), []
    for n in out:
        k = " ".join(name_tokens(n))
        if k and k not in seen:
            seen.add(k)
            uniq.append(n)
    return uniq


def match_official(official, free):
    """Greedy match of official scenes to free full-length copies by performer name."""
    used = set()
    matched = 0
    # Curated extras can pin a specific official scene ("officialSlug" in extras.json) when the
    # crawls only find a bundle/threesome that shares the performer's name.
    by_slug = {o["slug"]: i for i, o in enumerate(official)}
    forced_officials = set()
    for j, f in enumerate(free):
        slug = f.get("forceOfficialSlug")
        if slug and slug in by_slug:
            o = official[by_slug[slug]]
            f["official"] = o
            used.add(j)
            forced_officials.add(by_slug[slug])
            matched += 1
    free_toks = [slug_tokens(f["title"] + " " + " ".join(f.get("models", []))) for f in free]
    # Most specific official titles first (multi-performer scenes need the right copy).
    order = sorted(range(len(official)), key=lambda i: -sum(len(g) for g in performer_groups(official[i]["title"])))
    for idx in order:
        if idx in forced_officials:
            continue
        o = official[idx]
        groups = performer_groups(o["title"])
        if not groups:
            continue
        best, best_score = None, (0, 0)
        for j, f in enumerate(free):
            if j in used:
                continue
            hit_groups, hit_tokens = group_hits(groups, free_toks[j])
            if hit_groups == 0:
                continue
            # Prefer a copy that covers every performer, then more name tokens, then longer.
            score = (hit_groups, hit_tokens)
            if score > best_score or (score == best_score and best is not None and f["dur"] > free[best]["dur"]):
                best, best_score = j, score
        if best is None:
            continue
        used.add(best)
        f = free[best]
        f["official"] = o
        matched += 1
    print(f"matched official scenes: {matched}/{len(official)}", flush=True)
    report(f"matched official scenes: {matched}/{len(official)}")
    return matched


def fallback_search(o, existing_ids):
    """Search fullporner by this official scene's performer name for a DREDD full copy."""
    groups = performer_groups(o["title"])
    if not groups:
        return None
    url = "https://fullporner.com/search?q=" + urllib.parse.quote(o["title"])
    body = http_get(url, timeout=25, tries=1)
    if not body:
        return None
    for it in parse_fullporner_listing(body):
        if it["id"] in existing_ids or it["dur"] < MIN_FULL_SEC:
            continue
        hay_raw = it.get("tag", "") + " " + " ".join(it.get("models", [])) + " " + it["title"]
        if "dredd" not in hay_raw.lower():
            continue
        if not name_match(groups, slug_tokens(it["title"] + " " + " ".join(it.get("models", [])))):
            continue
        p = fullporner_player(it["id"])
        if not p:
            continue
        it["source"] = "fullporner"
        it["play"] = {"kind": "iframe", "url": p, "page": it["url"]}
        it["official"] = o
        return it
    return None


def fallback_fpo(o, existing_ids):
    """Search fpo.xxx by performer name + dredd for a full copy of an official scene."""
    groups = performer_groups(o["title"])
    if not groups:
        return None
    url = "https://www.fpo.xxx/search/" + urllib.parse.quote(o["title"] + " dredd") + "/"
    body = http_get(url, timeout=25, tries=1)
    if not body:
        return None
    for it in parse_fpo_listing(body):
        if it["id"] in existing_ids or it["dur"] < MIN_FULL_SEC:
            continue
        if "dredd" not in it["title"].lower():
            continue
        if not name_match(groups, slug_tokens(it["title"])):
            continue
        it["source"] = "fpo"
        it["play"] = {"kind": "iframe", "url": f"https://www.fpo.xxx/embed/{it['id']}/", "page": it["url"]}
        it["official"] = o
        return it
    return None


def fallback_watchporn(o, existing_ids):
    """Search watchporn.to by performer name + dredd for a full copy of an official scene."""
    groups = performer_groups(o["title"])
    if not groups:
        return None
    url = "https://watchporn.to/search/?q=" + urllib.parse.quote(o["title"] + " dredd")
    body = http_get(url, timeout=25, tries=1)
    if not body:
        return None
    for it in parse_watchporn_listing(body):
        if it["id"] in existing_ids or it["dur"] < MIN_FULL_SEC:
            continue
        if "dredd" not in it["title"].lower():
            continue
        if not name_match(groups, slug_tokens(it["title"])):
            continue
        it["source"] = "watchporn"
        it["play"] = {"kind": "iframe", "url": f"https://watchporn.to/embed/{it['id']}/", "page": it["url"]}
        it["official"] = o
        return it
    return None


def fallback_hooporn(o, existing_ids):
    """Search hooporn.com by performer name + dredd for a full copy of an official scene."""
    groups = performer_groups(o["title"])
    if not groups:
        return None
    url = "https://hooporn.com/search?q=" + urllib.parse.quote(o["title"] + " dredd")
    body = http_get(url, timeout=25, tries=1)
    if not body:
        return None
    for it in parse_hooporn_listing(body):
        if it["id"] in existing_ids or it["dur"] < MIN_FULL_SEC:
            continue
        if "dredd" not in it["title"].lower():
            continue
        if not name_match(groups, slug_tokens(it["title"])):
            continue
        e = hooporn_embed(it)
        if not e:
            continue
        it["source"] = "hooporn"
        it["play"] = {"kind": "iframe", "url": e, "page": it["url"]}
        it["official"] = o
        return it
    return None


def keyword_categories(title, official_cat_names):
    """Keyword categories for scenes that have no official taxonomy terms."""
    t = " " + title.lower() + " "
    out = []
    for slug, words in CATEGORY_WORDS.items():
        if any(w in t for w in words):
            out.append(slug)
    return out


# --------------------------------------------------------------------------- main

def main():
    os.makedirs(DATA, exist_ok=True)
    print("== official taxonomies ==", flush=True)
    categories = fetch_taxonomy("scene-category")
    pornstars_tax = fetch_taxonomy("pornstar")

    print("== official scenes ==", flush=True)
    official = fetch_official_scenes(categories, pornstars_tax)
    print(f"official scenes: {len(official)}", flush=True)

    print("== official home assets ==", flush=True)
    home_assets = fetch_home_assets()

    print("== free: fullporner DREDD ==", flush=True)
    try:
        free = fetch_fullporner_dredd()
    except Exception as e:
        print(f"  ! fullporner failed: {e}", flush=True)
        free = []
    print("== free: porntrex Dredd ==", flush=True)
    try:
        free += fetch_porntrex_dredd()
    except Exception as e:
        print(f"  ! porntrex failed: {e}", flush=True)
    print("== free: fpo Dredd ==", flush=True)
    try:
        free += fetch_fpo_dredd()
    except Exception as e:
        print(f"  ! fpo failed: {e}", flush=True)
    print("== free: bubblecum Dredd ==", flush=True)
    try:
        free += fetch_bubblecum_dredd()
    except Exception as e:
        print(f"  ! bubblecum failed: {e}", flush=True)
    print("== free: viralxxxporn Dredd ==", flush=True)
    try:
        free += fetch_viral_dredd()
    except Exception as e:
        print(f"  ! viral failed: {e}", flush=True)
    print("== free: watchporn Dredd ==", flush=True)
    try:
        free += fetch_watchporn_dredd()
    except Exception as e:
        print(f"  ! watchporn failed: {e}", flush=True)
    print("== free: hooporn Dredd ==", flush=True)
    try:
        free += fetch_hooporn_dredd()
    except Exception as e:
        print(f"  ! hooporn failed: {e}", flush=True)
    print("== free: trahkino Dredd ==", flush=True)
    try:
        free += fetch_trahkino_dredd()
    except Exception as e:
        print(f"  ! trahkino failed: {e}", flush=True)
    print("== free: curated extras ==", flush=True)
    try:
        extras = load_extras()
    except Exception as e:
        print(f"  ! extras failed: {e}", flush=True)
        extras = []
    free += extras
    print(f"curated extras: {len(extras)}", flush=True)
    report(f"curated extras: {len(extras)}")

    # No compilations: drop best-ofs, collections and volumes.
    before = len(free)
    free = [f for f in free if not COMPILATION_RE.search(f.get("title") or "")]
    dropped_comp = before - len(free)
    print(f"compilations dropped: {dropped_comp}", flush=True)
    report(f"compilations dropped: {dropped_comp}")

    # No duplicates: one copy per scene (signature or runtime + token similarity).
    before = len(free)
    free = dedupe_free(free)
    dupes_removed = before - len(free)
    print(f"duplicates removed: {dupes_removed} ({before} -> {len(free)})", flush=True)
    report(f"duplicates removed: {dupes_removed} ({before} -> {len(free)})")
    print(f"free full-length candidates: {len(free)}", flush=True)

    match_official(official, free)

    # Fallback: unmatched official scenes get a fullporner title search by performer name.
    matched_links = {s["official"]["link"] for s in free if s.get("official")}
    todo = [o for o in official if o["link"] not in matched_links][:150]
    print(f"== fallback search for {len(todo)} unmatched official scenes ==", flush=True)
    report(f"fallback search: {len(todo)}")
    existing_ids = {f["id"] for f in free}
    found = []
    if todo:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            futs = {}
            for o in todo:
                futs[ex.submit(fallback_search, o, existing_ids)] = o
                futs[ex.submit(fallback_fpo, o, existing_ids)] = o
                futs[ex.submit(fallback_watchporn, o, existing_ids)] = o
                futs[ex.submit(fallback_hooporn, o, existing_ids)] = o
            hit_links = set()
            for fut in concurrent.futures.as_completed(futs):
                o = futs[fut]
                try:
                    res = fut.result()
                except Exception:
                    continue
                if res and o["link"] not in hit_links:
                    hit_links.add(o["link"])
                    found.append(res)
                    existing_ids.add(res["id"])
                    report(f"fallback hit: {o['title']} ({res['source']})")
    if found:
        for f in found:
            if not COMPILATION_RE.search(f.get("title") or ""):
                free.append(f)
    matched = sum(1 for f in free if f.get("official"))
    print(f"fallback found {len(found)}; matched official scenes: {matched}/{len(official)}", flush=True)
    report(f"fallback found: {len(found)}")
    matched_links = {f["official"]["link"] for f in free if f.get("official")}

    # Official taxonomy name -> slug lookup so both sources share category slugs.
    official_names = {}
    for cid, c in categories.items():
        official_names[(c["slug"] or c["name"].lower().replace(" ", "-"))] = c
        official_names[c["name"].lower()] = c

    # Canonical performer registry: official titles first (newest wins the spelling), then mirror
    # model names folded in so "lola grant" and "Lola Grant" are one star, not two.
    book = PerformerBook()
    term_names = [p["name"] for p in pornstars_tax.values()]
    for o in sorted(official, key=lambda x: (x.get("date") or ""), reverse=True):
        tag_names = [s["name"] for s in o.get("pornstars", [])]
        entries = []
        for nm in official_performers(o["title"], tag_names, term_names):
            e = book.add_official(nm)
            if e and e not in entries:
                entries.append(e)
        o["_perf"] = entries

    # Mirror model lists first, so title matching can recognise those performers by name in
    # other uploads that carry no model list at all.
    for f in free:
        if f.get("official"):
            continue
        for m in f.get("models", []):
            if m and clean_text(m).lower() not in PERF_SKIP and clean_text(m).lower() not in MODEL_JUNK:
                book.add_other(m)
    # Titles second: canonical names from the mirrors' model lists win over mined spellings.
    for f in free:
        if f.get("official"):
            continue
        for nm in mine_title_performers(f.get("title", "")):
            if nm.lower() not in MODEL_JUNK:
                book.add_mined(nm)
    title_matcher = book.entries

    scenes = []
    seen_keys = set()
    for f in free:
        o = f.get("official")
        if o:
            cats = [{"name": c["name"], "slug": c["slug"]} for c in o["categories"]]
            stars = [{"name": e["name"], "slug": e["slug"]} for e in o.get("_perf", [])]
            title = o["title"]
            slug = o["slug"]
            date = o["date"]
            blurb = o["blurb"]
            thumb = o["thumb"] or f.get("thumb", "")
            official_id = o["officialId"]
            official_link = o["link"]
        else:
            cats = []
            for slug in keyword_categories(f["title"], official_names):
                info = official_names.get(slug) or {"slug": slug, "name": slug.replace("-", " ").title()}
                cats.append({"name": info["name"], "slug": info["slug"]})
            picked = []
            for m in f.get("models", []):
                if not m or clean_text(m).lower() in PERF_SKIP or clean_text(m).lower() in MODEL_JUNK:
                    continue
                e = book.add_other(m)
                if e and e not in picked:
                    picked.append(e)
            for pslug in title_performer_slugs(f["title"], title_matcher):
                e = next((x for x in book.entries if x["slug"] == pslug), None)
                if e and e not in picked:
                    picked.append(e)
            for nm in mine_title_performers(f.get("title", "")):
                e = book.add_mined(nm)
                if e and e not in picked:
                    picked.append(e)
            # Mirror model lists repeat a short alias next to the full name ("Jade, Jade
            # Valentine"): one performer per scene, so drop the prefix.
            picked = [e for e in picked
                      if not any(len(o["toks"]) > len(e["toks"]) and o["toks"][:len(e["toks"])] == e["toks"] for o in picked)]
            stars = [{"name": e["name"], "slug": e["slug"]} for e in picked]
            title = f["title"]
            slug = "-".join(sorted(slug_tokens(title))[:4]) or f["id"]
            date = ""
            blurb = ""
            thumb = f.get("thumb", "")
            official_id = ""
            official_link = ""
        key = ("o:" + official_id) if o else (" ".join(sorted(scene_tokens(title))) or f["id"])
        if key in seen_keys:
            continue
        seen_keys.add(key)
        scenes.append({
            "id": official_id or f["id"],
            "slug": slug,
            "title": title,
            "official": bool(o),
            "date": date,
            "blurb": blurb,
            "thumb": thumb,
            "dur": f["dur"],
            "categories": cats,
            "pornstars": stars,
            "play": f["play"],
            "officialUrl": official_link,
            "source": f["source"],
        })

    # Second dupe sweep over the finished rows (mirror re-titles).
    before = len(scenes)
    scenes = final_dedupe(scenes)
    sweep_removed = before - len(scenes)
    print(f"duplicate sweep: {sweep_removed} removed ({before} -> {len(scenes)})", flush=True)
    report(f"duplicate sweep: {sweep_removed} ({before} -> {len(scenes)})")

    # Order: official releases by date (newest first), then the rest by runtime.
    offs = [s for s in scenes if s["official"]]
    offs.sort(key=lambda s: (s["date"] or ""), reverse=True)
    rest = [s for s in scenes if not s["official"]]
    rest.sort(key=lambda s: -s["dur"])
    scenes = offs + rest
    # Every scene needs its own route: suffix repeated slugs ("bbc" -> "bbc-2").
    taken_slugs = set()
    for s in scenes:
        base = s["slug"] or s["id"]
        slug, k = base, 2
        while slug in taken_slugs:
            slug = f"{base}-{k}"
            k += 1
        taken_slugs.add(slug)
        s["slug"] = slug
    for i, s in enumerate(scenes):
        s["n"] = i + 1

    # Category and pornstar indexes.
    cat_counts = {}
    star_counts = {}
    for s in scenes:
        for c in s["categories"]:
            cat_counts[c["slug"]] = cat_counts.get(c["slug"], 0) + 1
        for p in s["pornstars"]:
            star_counts[p["slug"]] = star_counts.get(p["slug"], 0) + 1
    cat_index = [
        {"slug": c["slug"], "name": c["name"], "count": n,
         "thumb": next((s["thumb"] for s in scenes if any(x["slug"] == c["slug"] for x in s["categories"])), "")}
        for c in categories.values() for n in [cat_counts.get(c["slug"], 0)]
    ]
    cat_index = [c for c in cat_index if c["count"] > 0]
    cat_index.sort(key=lambda c: -c["count"])
    # Add keyword categories that exist only on mirror scenes.
    for slug, n in cat_counts.items():
        if any(c["slug"] == slug for c in cat_index):
            continue
        info = official_names.get(slug) or {"slug": slug, "name": slug.replace("-", " ").title()}
        cat_index.append({"slug": slug, "name": info["name"], "count": n,
                          "thumb": next((s["thumb"] for s in scenes if any(x["slug"] == slug for x in s["categories"])), "")})
    cat_index.sort(key=lambda c: -c["count"])

    star_index = []
    star_names = {e["slug"]: e["name"] for e in book.entries}
    for slug, n in star_counts.items():
        star_index.append({"slug": slug, "name": star_names.get(slug, slug.replace("-", " ").title()), "count": n,
                           "thumb": next((s["thumb"] for s in scenes if any(x["slug"] == slug for x in s["pornstars"])), "")})
    star_index.sort(key=lambda p: (-p["count"], p["name"].lower()))

    upcoming = [o for o in official if o.get("upcoming")]
    unmatched = [o for o in official if o["link"] not in matched_links]

    out = {
        "generatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stats": {
            "officialTotal": len(official),
            "officialMatched": sum(1 for s in scenes if s["official"]),
            "scenes": len(scenes),
            "categories": len(cat_index),
            "pornstars": len(star_index),
            "duplicatesRemoved": dupes_removed + sweep_removed,
            "compilationsDropped": dropped_comp,
        },
        "hero": home_assets["hero"],
        "ctaBg": home_assets["cta"],
        "categories": cat_index,
        "pornstars": star_index,
        "upcoming": [{"title": o["title"], "date": o["date"], "thumb": o["thumb"], "blurb": o["blurb"],
                      "link": o["link"], "slug": o["slug"]} for o in upcoming],
        "unmatchedOfficial": [{"title": o["title"], "date": o["date"], "thumb": o["thumb"], "link": o["link"]} for o in unmatched],
        "scenes": scenes,
    }
    with open(os.path.join(DATA, "site.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    report("stats: " + json.dumps(out["stats"]))
    report("unmatched official: " + " | ".join(o["title"] for o in unmatched))
    with open(os.path.join(DATA, "scrape-report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(REPORT) + "\n")
    print(json.dumps(out["stats"], indent=2), flush=True)
    print(f"wrote data/site.json ({os.path.getsize(os.path.join(DATA, 'site.json')) // 1024} KB)", flush=True)


if __name__ == "__main__":
    main()
