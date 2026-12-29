# Official Dredd XXX — clone

A working look-alike of officialdreddxxx.com (white/black with #F63000, Anton + Roboto Condensed, sticky logo header, hero slider, New Releases / Legendary Scenes listings, Featured Pornstars, CTA bands, category tiles, legal footer) — with every playable scene being a complete, free, full-length Dredd scene.

Plain static site, no build step:

- `index.html`, `css/style.css`, `js/app.js` — hash-routed front end (`#/`, `#/scene/<slug>`, `#/scenes/<page>`, `#/categories`, `#/category/<slug>/<page>`, `#/pornstar/<slug>/<page>`, `#/join`, `#/official`)
- `data/site.json` — generated catalogue: official scene metadata (blurbs, dates, categories, pornstars, posters) married to free full-length copies; every scene ≥ 20 min
- `data/scrape-report.txt` — last crawl report
- `scrape/build_catalog.py` — crawler that rebuilds `data/site.json` from:
  - `officialdreddxxx.com` — WP REST: all official scenes (title, date, blurb, categories, pornstar, poster, trailer) + taxonomies + hero videos
  - `fullporner.com` — DREDD tag (full-length Dredd scenes, stabler player iframes)
  - `porntrex.com` — Dredd model page (embed players)

A GitHub Actions workflow (`.github/workflows/scrape.yml`) re-runs the crawl on push to `scrape/**`, on demand, and daily, then commits the refreshed catalogue.

Run: serve the folder with any static server, or publish it with Run.
