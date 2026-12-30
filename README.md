# Official Dredd XXX — clone

A working look-alike of officialdreddxxx.com (white/black with #F63000, Anton + Roboto Condensed, sticky logo header, hero slider, New Releases / Legendary Scenes listings, Featured Pornstars, CTA bands, category tiles, legal footer) — with every playable scene being a complete, free, full-length Dredd scene.

Plain static site, no build step:

- `index.html`, `css/style.css`, `js/app.js` — hash-routed front end (`#/`, `#/scene/<slug>`, `#/scenes/<page>`, `#/categories`, `#/category/<slug>/<page>`, `#/pornstar/<slug>/<page>`, `#/join`, `#/official`)
- `data/site.json` — generated catalogue: official scene metadata (blurbs, dates, categories, pornstars, posters) married to free full-length copies; every scene ≥ 20 min
- `data/scrape-report.txt` — last crawl report
- `scrape/build_catalog.py` — crawler that rebuilds `data/site.json` from:
  - `officialdreddxxx.com` — WP REST: all official scenes (title, date, blurb, categories, pornstar, poster, trailer) + taxonomies + hero videos
  - `fullporner.com` — DREDD tag (full-length Dredd scenes, stable player iframes) + performer-name fallback search
  - `fpo.xxx/models/dredd/` — Dredd model page (655 videos, KVS `/embed/<id>/`) + performer-name fallback search
  - `bubblecum.to/models/dredd/` — Dredd model page (124 videos, KVS `/embed/<id>` resolved from the watch page)
  - `viralxxxporn.com/models/dredd/` — Dredd model page (210 videos incl. newest official releases, KVS `/embed/<id>/`)
  - `watchporn.to/models/dredd/` — Dredd model page (full-length Dredd scenes incl. the BluDreamsXXX/OfficialDredd archive, `/embed/<id>/`) + performer-name fallback search
  - `hooporn.com/studio/dredd` — DREDD studio channel (403 videos, watch page carries the vid.hooporn.com iframe) + performer-name fallback search
  - `trahkino.cc` — Dredd OnlyFans reposts (search `dreddxxx`, `/embed/<id>` player), incl. the Abbie Sykes, Maddie Wren and Ana Lingus scenes
  - `porntrex.com` — Dredd model page (embed players)
  - `scrape/extras.json` — hand-verified full-length mirrors the crawls cannot reach, and pinned official matches (Gem Jewels & Dredd; the 38:53 Abbie Sykes solo scene instead of the Backdoorgf threesome)
  - No duplicates (exact title signature, or runtime within 20 s with ≥50% shared title words; unique routes for every scene; official reposts of the same title merged) and no compilations (best-of/collections/volumes dropped); every scene ≥ 20 min
  - Official matching tolerates performer-name typos and variants (`Abbie`/`Abby`, `Ari`/`Aria`, `Annalingus` for `Ana Lingus`)
  - Performers: canonical registry built from official scene titles (the WP `pornstar` tags misspell or point at the wrong person, e.g. UWUTOFU on six recent scenes); mirror model names fold into the canonical star and multi-word stars are matched in mirror scene titles, so every performer page lists only scenes they are in, with a searchable directory at `#/performers` and filtered scene search at `#/search/<query>/<page>`

A GitHub Actions workflow (`.github/workflows/scrape.yml`) re-runs the crawl on push to `scrape/**`, on demand, and daily, then commits the refreshed catalogue.

Run: serve the folder with any static server, or publish it with Run.
