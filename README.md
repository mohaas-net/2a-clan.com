# 2a-clan — static website

A GitHub Pages-ready static archive of **2a-clan.com**, the home of the
`={2A?}=` Medal of Honor: Allied Assault clan.

The site keeps the content, history, roster, rules and news of the original
PHP site. It also keeps the original visual language — the blue-grey striped
background, `#344C74` navy, grey `#CCC` panels, green section bars, the full
logo masthead and the old menu colours — while replacing the old table layout
with a responsive HTML5 shell that works on phones, desktops and GitHub Pages.

The clan's game-server rental service (2a-server) has been retired. The original
website, including its old 2a-server pages, is preserved as a read-only archive
in `docs/archive/` and linked from the footer. The community still runs one
active Countdown server shared with KLM at `cd.mohaas.net:12203`; it is linked
in the site header.

## What is in this repository

```
.
├── .github/workflows/     ← PR build check + GitHub Pages deploy
├── docs/                  ← generated static site (GitHub Pages artifact)
│   ├── index.html
│   ├── assets/
│   │   ├── css/site.css
│   │   ├── js/site.js
│   │   └── img/           ← original logo + textures + flags
│   ├── archive/           ← full read-only copy of the original website
│   ├── *.html             ← one file per published original page
│   ├── 404.html
│   └── .nojekyll
├── src/
│   ├── build.py           ← the generator (Python 3, no dependencies)
│   ├── news.md            ← edit this to add news
│   ├── legacy/            ← original website snapshot copied into docs/archive
│   └── content/           ← HTML fragments captured from the original site
└── README.md
```

`docs/` is the generated site and is uploaded by the Pages workflow. `src/`
contains the source fragments, `news.md` and the generator so the site can be
rebuilt later. Empty or retired original pages are omitted; the old `diary` URL
redirects to the diary section of `history.html`.

## Preview locally

```bash
cd docs
python3 -m http.server 8000
# open http://localhost:8000
```

No build step is needed to view the committed site. After editing `src/news.md`,
run the build once for the local preview; the GitHub Action rebuilds on merge.

## Rebuild the site

```bash
python3 src/build.py
```

The generator reads `src/news.md`, `src/content/*.html` and `src/legacy/`,
cleans the legacy markup, rewrites links and assets, and writes the pages into
`docs/`. The old website snapshot is copied to `docs/archive/` with a read-only
banner and its original navigation. It uses only the Python standard library.

## Adding news

News lives in one cleartext file: **`src/news.md`**.

Add a block at the top (entries are sorted by date anyway):

```markdown
## Short title
Date: 2026-12-14
ID: 2026-12-14-short-title

First paragraph. You can use **bold**, *italic*, `code`, and [links](https://example.com).

Second paragraph.

---
```

Rules:

- `Date:` accepts `YYYY-MM-DD` or `YYYY-MM-DD HH:MM`.
- `ID:` is optional. Use a stable short ID if you want the `#news-…` permalink to
  stay fixed; otherwise one is generated from the date and title.
- Separate entries with a line containing only `---`.
- Leave a blank line between paragraphs.
- Basic Markdown only; raw HTML is escaped.
- The homepage automatically shows the three newest entries; `news.html` shows
  all entries.

Open a pull request with only that file changed. The **Check site build**
workflow runs `python3 src/build.py` to validate it. After merging, the
**Deploy site** workflow rebuilds and deploys.

## Deploy to GitHub Pages

### Recommended: GitHub Actions

1. Push this repository to GitHub.
2. Open **Settings → Pages**.
3. Under **Build and deployment → Source**, choose **GitHub Actions**.
4. The **Deploy site** workflow builds `docs/` and deploys on every push to
   `main`.

This is what makes news PRs work: edit `src/news.md`, open a PR, merge, and the
site rebuilds automatically. The **Check site build** workflow validates PRs.

### Alternative: publish the `docs/` folder from a branch

If you prefer **Deploy from a branch → `main` / `docs`**, run
`python3 src/build.py` and commit the regenerated `docs/` together with the news
change. A news-only PR will not update the live site until the generated files
are rebuilt and committed.

For a custom domain, add a `CNAME` file to `docs/` containing the domain (for
example `2a-clan.com`) and point the DNS records at GitHub Pages. See
`CNAME.example`.

## What is preserved, and what changed

| Original feature | Static version |
| --- | --- |
| Homepage news | The five original news posts are preserved in `news.html`; new posts are added in `src/news.md`. |
| Member profiles behind a login | The public names and EU flags from the roster are reproduced, plus public-safe join, tryout, leave and return dates and statuses. Detailed private profiles and reasons are not included. |
| Tryout list | The original 2010–2017 table is preserved with search, status filters, the original colour key and remarks, plus recovered public-safe tryout records from 2007–2019. |
| Calendar (JavaScript/PHP) | Replaced with a static list of anniversary events from the news archive. |
| 2a-server game hosting | The rental service has been retired. The original website, including its old 2a-server pages, is preserved as a full read-only copy under `docs/archive/` and linked from the footer. The active 2A & KLM Countdown server is at `cd.mohaas.net:12203`. |
| Clan rules | A short, current Clan Rules page is active. The original full contract, RCON rules and earlier detailed server rules remain available in the full old-website archive linked from the footer. |
| Contact forms | Replaced with static notices. Current contact is via Discord or Telegram; e-mail addresses from the original imprint are preserved. |
| PayPal | Donation information and the PayPal address are available on the PayPal page. |
| Diary | Integrated into the 2009 and 2010 history sections as "Clan life in 2009" and "Clan life in 2010"; `diary.html` redirects to `history.html#clan-diary`. |
| Screenshots / historical logo gallery | Not included; the original gallery is no longer available. |

The original `?page=...` URLs are mapped to plain `.html` files, so links such
as `?page=history` become `history.html`. All internal links are relative, which
means the site also works from a project subpath such as
`https://username.github.io/2a-clan/`.

## Content fidelity

The original wording is preserved on the historical pages. Minor spelling and
formatting corrections were applied to the custom imprint and roster text, and
duplicate tags in the original member list were normalised. Old discussion links
are intentionally not restored in the current pages. The old-website snapshot in
`docs/archive/` deliberately keeps the original links, including dead forum and
download links. The old 2a-server pages live in that archive as well. The Clan
Rules page is a short modern rewrite; the original contract, RCON rules and
detailed server rules are preserved in the full old-website archive linked from
the footer.

## Assets and copyright

The logo, background textures, partner logo, flags and smilies are the original
2a-clan assets. The site content and images remain copyright 2a-clan; the static
conversion and the code in `src/` are provided for the clan's use.

Some historical logos and screenshots are not included in this archive.


## Archive

The Archive link is in the footer and opens `docs/archive/`, a read-only copy of
the original website. Every archived page carries a small banner explaining that
it is archived, read-only and outdated. The snapshot deliberately keeps the old
navigation, dead links and retired service information.
