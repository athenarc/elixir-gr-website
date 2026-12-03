# ELIXIR-GR website (static interim version)

This repository rebuilds the public pages of the old ELIXIR-GR website
(Drupal 7, taken offline for security reasons) as a **static website**:

- The content is plain files: Markdown (`.md`) or HTML (`.html`) pages with a short header. There is no database and no admin backend.
- [Hugo](https://gohugo.io), a single program, turns these files into plain HTML.
- The web server (nginx or Apache) only serves the generated files. No PHP or other code runs on the server.
- English is served at `/`, Greek at `/el/`, as on the old site. Old addresses such as `/node/13`, `/el/node/95`, `/services` and `/compute` still work.

Contents:

1. [Repository layout](#1-repository-layout)
2. [Preview on your own computer](#2-preview-on-your-own-computer)
3. [Editing content](#3-editing-content)
4. [Deploying on a server](#4-deploying-on-a-server)
5. [Updating the live site](#5-updating-the-live-site)
6. [Rolling back](#6-rolling-back)
7. [Differences from the old site](#7-differences-from-the-old-site)
8. [How the content was migrated](#8-how-the-content-was-migrated)

---

## 1. Repository layout

```
config/_default/hugo.toml       site settings (domain, languages)
config/_default/menus.en.yaml   English menus (top bar and left sidebars)
config/_default/menus.el.yaml   Greek menus
content/en/                     English pages
content/el/                     Greek pages (same file names as English)
  _index.html                     home page
  about/ ...                      About section
  news/                           one file per news item
  services/                       one file per service or tool
  partners/                       one file per partner institution
  training-activities/            one file per training event or material
  compute.md, data.md, tools.md, standards.md   service lists by type
data/labels.yaml                Greek names of institutions, service types and so on
i18n/en.yaml, i18n/el.yaml      interface text (buttons, column titles, ...)
layouts/                        HTML templates
static/                         files served as they are:
  css/site.css                    the stylesheet
  js/services-filter.js           search and filters of the services table
  images/logo.png                 header logo
  sites/default/files/            uploaded files (logos, images, PDFs), at
                                  the same addresses as on the old site
  vendor/                         Bootstrap grid and Font Awesome (local copies)
deploy/                         server scripts and web server configuration
tools/migration/                the one-off scripts that converted the old site
```

## 2. Preview on your own computer

Install Hugo, version 0.156 or newer. The site is built and tested with **0.171.0**.

- macOS: `brew install hugo`
- Linux: see [step 4.2](#42-install-hugo)
- Windows: `winget install Hugo.Hugo`

Then, inside the repository:

```bash
hugo server
```

Open <http://localhost:1313/>. The preview reloads by itself every time you save a file.

To produce the final files once, without the preview server, run `hugo --minify`. The result is in `public/`, which git ignores.

## 3. Editing content

Every page is one file. It starts with a header ("front matter") between `---` lines, followed by the text:

```markdown
---
title: About the node
translationKey: node-3        # same value in the English and Greek file = translations of each other
sidebar: about                # left menu to show: about | services | pilot | partners_about (optional)
aliases:                      # old addresses that redirect here (keep them)
- /node/3
---
Text in **Markdown**. [A link](/services/), [a file](/sites/default/files/news/foo.pdf).
```

- **Markdown or HTML.** Simple pages became `.md` files. Pages with layout markup (grids, images, tables) stayed `.html` files, with the same header. Edit the HTML directly, or rewrite the page in Markdown and rename the file to `.md`.
- **Greek version.** The Greek version of `content/en/X` is `content/el/X`. Keep the same `translationKey` in both, so the language switcher links them.
- **Links.** Write internal links as site paths. English pages have no prefix (`/about/the-node/`); Greek pages start with `/el/` (`/el/about/the-node/`).
- **Files and images.** Put new files under `static/` (for example `static/sites/default/files/news/2027-poster.jpg`). Link to them without the `static` part: `/sites/default/files/news/2027-poster.jpg`.

### Common tasks

**Add a news item.** Create `content/en/news/<short-name>.md` and, if there is a Greek version, `content/el/news/<short-name>.md`:

```markdown
---
title: ELIXIR-GR workshop on FAIR data
translationKey: news-fair-workshop-2027
date: 2027-03-15
---
Text of the news item. The first paragraph is used as the summary on the News page.
```

The newest 5 items also appear on the home page.

**Add a service or tool.** Create `content/en/services/<name>.md`, and the same file under `content/el/services/` for Greek:

```markdown
---
title: MyTool
translationKey: service-mytool
service_url: https://bio.tools/mytool
service_type: [Tools]            # Computational | Data | Tools | Interoperability/Standards | Training
institutions: [University of Crete]
tags: [Genomics]                 # Genomics | Proteomics | Transcriptomics | Metabolomic | Metagenomics | Modelling | Other
sidebar: services_individual
---
One-paragraph description.
```

The service then appears on `/services/` and on its type's page (`/tools/`, `/data/`, ...). The name search and the tag and institution filters update automatically. For a new institution name, also add its Greek name in `data/labels.yaml`.

**Add a partner.** Create a file in `content/en/partners/` and `content/el/partners/`. Copy an existing partner file as a template. The `institution_type` decides the group on the Partners pages:

| `institution_type` | Group | Shown on |
|---|---|---|
| `University` | Universities | Partners page |
| `Research Center` | Research Centers | Partners page |
| `Special Status1` | Technological Institutions | Partners page |
| `Special Status2` | Societies | Associated Organisations page |

**Add a training event.** Create a file in `content/en/training-activities/` (and `el/`). Copy an existing one as a template. Set `start` and `end`. Each build sorts events by these dates:

- events that haven't started yet are listed on *Training → Events*;
- past events are listed on *Training → Events Archive*.

The grouping is decided when the site is built. Rebuild after an event has passed to move it to the archive (see [section 5](#5-updating-the-live-site)).

**Change a menu.** Edit `config/_default/menus.en.yaml` and `menus.el.yaml`. Use `pageRef` for site pages and `url` for external links.

**Hide a page without deleting it.** Add `draft: true` to its header.

After editing, preview with `hugo server`, commit, push, and update the server ([section 5](#5-updating-the-live-site)).

## 4. Deploying on a server

The server needs only:

- a web server: **nginx** (recommended for a new server) **or Apache**;
- **git**, to fetch the content;
- **Hugo**: one program file, no dependencies;
- **certbot**, for the free HTTPS certificate.

These instructions use Debian/Ubuntu commands and the folder `/srv/elixir-gr`:

```
/srv/elixir-gr/repo       git checkout of this repository
/srv/elixir-gr/releases/  one folder per build, e.g. 20270315-101500-a1b2c3d
/srv/elixir-gr/current    symlink to the live build: the web server serves this
```

### 4.1 Prepare the server

```bash
sudo apt update
sudo apt install -y git
# then ONE of:
sudo apt install -y nginx  python3-certbot-nginx     # nginx
sudo apt install -y apache2 python3-certbot-apache   # Apache
```

Create a user that owns the site files, and the folder:

```bash
sudo adduser --system --group --home /srv/elixir-gr elixirgr
sudo mkdir -p /srv/elixir-gr/releases
sudo chown -R elixirgr:elixirgr /srv/elixir-gr
```

The web server only needs read access, which it has by default (the files are world-readable).

### 4.2 Install Hugo

Don't use `apt install hugo`: Debian/Ubuntu packages are usually too old. Install the exact release instead, as one file in `/usr/local/bin`:

```bash
HUGO_VERSION=0.171.0
ARCH=amd64        # use arm64 on ARM servers (check with: uname -m)
cd /tmp
curl -fLO "https://github.com/gohugoio/hugo/releases/download/v${HUGO_VERSION}/hugo_${HUGO_VERSION}_linux-${ARCH}.tar.gz"
tar -xzf "hugo_${HUGO_VERSION}_linux-${ARCH}.tar.gz" hugo
sudo install -m 0755 hugo /usr/local/bin/hugo
hugo version      # should print v0.171.0
```

To upgrade later, repeat these commands with a newer version number. To remove Hugo, delete `/usr/local/bin/hugo`.

### 4.3 Get the content

Clone the repository as the site user. Replace the URL with the real repository (GitHub, GitLab or your institution's git server):

```bash
sudo -u elixirgr git clone https://github.com/<organisation>/elixir-gr.git /srv/elixir-gr/repo
```

For a private repository, give the server read-only access: on GitHub, add a "deploy key"; on GitLab, a "deploy token".

### 4.4 First build

```bash
sudo -u elixirgr /srv/elixir-gr/repo/deploy/build.sh --no-pull
ls -l /srv/elixir-gr/current     # -> /srv/elixir-gr/releases/<date>-<commit>
```

The script builds into a new folder under `releases/` and switches the `current` symlink to it only if the build succeeds. A failed build never affects the live site.

**Domain.** By default the build uses `https://elixir-greece.org/`. To build for another domain (for example a test domain), set `BASE_URL`:

```bash
sudo -u elixirgr BASE_URL=https://test.example.org/ /srv/elixir-gr/repo/deploy/build.sh --no-pull
```

Links between pages work on any domain. The domain appears only in a few page headers (canonical and language links).

### 4.5a Web server: nginx

```bash
sudo cp /srv/elixir-gr/repo/deploy/nginx.conf /etc/nginx/sites-available/elixir-gr
sudo nano /etc/nginx/sites-available/elixir-gr      # check server_name
sudo ln -s /etc/nginx/sites-available/elixir-gr /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default         # only if nothing else uses it
sudo nginx -t && sudo systemctl reload nginx
```

### 4.5b Web server: Apache

```bash
sudo cp /srv/elixir-gr/repo/deploy/apache.conf /etc/apache2/sites-available/elixir-gr.conf
sudo nano /etc/apache2/sites-available/elixir-gr.conf   # check ServerName / ServerAlias
sudo a2enmod headers expires
sudo a2ensite elixir-gr
sudo a2dissite 000-default                              # only if nothing else uses it
sudo apachectl configtest && sudo systemctl reload apache2
```

Apache doesn't need PHP for this site. If the server only hosts this site, you can remove PHP (`sudo apt remove 'libapache2-mod-php*'`).

### 4.6 DNS and HTTPS

1. Point the DNS records of `elixir-greece.org` and `www.elixir-greece.org` (A, and AAAA if the server has IPv6) to the server. Open ports 80 and 443 in any firewall.
2. Check that <http://elixir-greece.org/> shows the site.
3. Get a certificate. certbot also configures the redirect from http to https, and renews the certificate automatically:

```bash
sudo certbot --nginx  -d elixir-greece.org -d www.elixir-greece.org    # nginx
sudo certbot --apache -d elixir-greece.org -d www.elixir-greece.org    # Apache
sudo certbot renew --dry-run                                           # check that renewal works
```

### 4.7 Check the deployment

- <https://elixir-greece.org/> and <https://elixir-greece.org/el/> show the home page.
- <https://elixir-greece.org/node/13> redirects to the home page.
- <https://elixir-greece.org/el/node/96> redirects to the Greek "About the Node" page.
- <https://elixir-greece.org/services> lists the services, and typing in the search box filters the table.
- <https://elixir-greece.org/sites/default/files/agreement_documents/Ratification_2025.pdf> opens the PDF.
- <https://elixir-greece.org/does-not-exist> shows the "Page not found" page.

## 5. Updating the live site

After changes are pushed to the repository, run on the server:

```bash
sudo -u elixirgr /srv/elixir-gr/repo/deploy/build.sh
```

This pulls the latest commit, builds it, and switches the live site to the new build. The script keeps the last 5 builds; set `KEEP=10` to keep more.

Optional: rebuild every night, so that training events move to the archive once they have passed:

```bash
sudo crontab -u elixirgr -e
# add:
30 3 * * * /srv/elixir-gr/repo/deploy/build.sh >> /srv/elixir-gr/build.log 2>&1
```

## 6. Rolling back

To put the previous build back online:

```bash
sudo -u elixirgr /srv/elixir-gr/repo/deploy/rollback.sh
```

Each run goes one build further back. To go to a specific build, name its folder:

```bash
ls -1t /srv/elixir-gr/releases
sudo -u elixirgr /srv/elixir-gr/repo/deploy/rollback.sh /srv/elixir-gr/releases/20270315-101500-a1b2c3d
```

To fix a bad commit for good, revert it in git (`git revert <commit>`), push, and run `build.sh` again.

## 7. Differences from the old site

The new site reproduces the old public pages, menus and layout. Some things differ:

- **No login, admin pages or site search.** Content is edited in the files.
- **Twitter feed removed.** The old right-hand Twitter widget no longer works.
- **Full lists, no paging.** Training, partner and service lists show all items on one page. The old site showed 5–20 per page.
- **Services filters run in the browser** instead of on the server. They search the same fields.
- **Hidden sections stay reachable.** News, Calls, Events and Pilot Actions were published but not in the old main menu. They stay out of the menu but still work at their addresses: `/news/`, `/calls/`, `/events/`, `/pilot-actions/`.
- **One missing logo.** The University of Crete partner logo (`partner_logos/UoC_logo_1.jpg`) was not in the backup, so that partner has no logo.
- **Empty lists.**
  - No upcoming training events: all events are from 2018–2020, so *Training → Events* shows only its introduction and the past events are under *Events Archive*.
  - *Standards / Interoperability Services*, *E-learning* and *Materials* had no entries on the old site either.
- **New page addresses, old ones redirect.** Pages have readable addresses, for example `/about/the-node/` instead of `/node/3`. Every old `/node/N` and `/el/node/N` address redirects to the new page, and so do the old listing paths (`/services`, `/compute`, `/computational`, `/data`, `/tools`, `/standards`, `/news`, `/home`, `/calls`).
- **Files keep their old addresses.** Uploaded files keep their old paths (`/sites/default/files/...`), so links to PDFs from other websites keep working.

## 8. How the content was migrated

`tools/migration/` holds the two scripts that produced `content/` and `static/sites/default/files/` from the old backups. They were run once. **Don't re-run them after the content has been edited by hand**: `build_content.py` deletes and regenerates `content/en`, `content/el` and `static/sites`.

1. Import the database dump into a local MySQL/MariaDB database (named `elixir_tmp_review` below). Skip the `accesslog`, `cache*`, `search_*`, `watchdog` and `sessions` tables. They are about 98% of the dump and hold no content.
2. `php tools/migration/extract.php <old www folder> elixir_tmp_review drupal.json`
   reads the published content and applies the old site's text filters (line breaks → paragraphs, URLs → links), using Drupal 7's own filter code from the old files.
3. `python3 tools/migration/build_content.py drupal.json <old www>/sites/default/files .`
   (needs `pip install markdownify pyyaml`)
   - writes one file per page, news item, service, partner and training activity;
   - rewrites internal links to the new addresses;
   - adds redirects from the old addresses;
   - copies only the uploaded files the content actually uses.

**Security of the backups.** The old archives (`elixir_db_*.sql.gz`, `elixir_files_*.tgz`) contain user password hashes, session data and the old database password. Keep them out of git (`.gitignore` already excludes them) and never copy them to the web server. Keep them only in a private, access-controlled place.
