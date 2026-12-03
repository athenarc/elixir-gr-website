#!/usr/bin/env python3
"""
One-off: turn the JSON written by extract.php into Hugo content files.

Usage:
  python3 build_content.py <drupal.json> <old_files_dir> <project_root>

  <drupal.json>    output of extract.php
  <old_files_dir>  the old site's sites/default/files folder (uploads)
  <project_root>   this repository (content/ and static/ are written there)

Needs: markdownify, PyYAML (pip install markdownify pyyaml).

What it does:
  * one file per page / news item / service / partner / training activity,
    in content/en and content/el, with front matter (title, translation key,
    redirects from the old /node/N addresses, sidebar menu, listing blocks);
  * simple bodies become Markdown (.md); bodies with layout markup (grids,
    images, tables, inline styles) are kept as HTML (.html), unchanged;
  * links to old /node/N pages and listing pages are rewritten to the new URLs;
  * only the uploaded files actually referenced are copied to
    static/sites/default/files (same paths as before, so old links still work).
"""
import json
import os
import re
import shutil
import sys
import unicodedata
from collections import defaultdict
from urllib.parse import unquote

import yaml
from markdownify import markdownify

src_json, old_files, root = sys.argv[1:4]
data = json.load(open(src_json, encoding="utf-8"))
nodes = {n["nid"]: n for n in data["nodes"]}
LANGS = ("en", "el")

# ---------------------------------------------------------------- page paths
# Basic pages: English nid -> (path, sidebar menu, listing blocks, kind)
# kind "section" = the page is the index of a folder that also holds other pages.
PAGES = {
    13: ("", None, [], "home"),
    1: ("about", "about", [], "section"),
    3: ("about/the-node", "about", [], "page"),
    209: ("about/organization", "about", [], "page"),
    251: ("about/agreement-documents", "about", [], "page"),
    307: ("about/sac", "about", [], "page"),
    88: ("partners", "about", ["partners_universities", "partners_research", "partners_special"], "section"),
    93: ("associated-organisations", "about", ["partners_societies"], "page"),
    86: ("pilot-actions", "pilot", [], "section"),
    177: ("pilot-actions/marine", None, [], "page"),
    181: ("pilot-actions/metabolomics", None, [], "page"),
    183: ("pilot-actions/nc-biomarkers", None, [], "page"),
    185: ("pilot-actions/pathogens", None, [], "page"),
    120: ("calls", None, [], "page"),
    175: ("events", None, ["training_upcoming", "training_upcoming_europe"], "section"),
    187: ("training", "services", [], "section"),
    189: ("training/events", "services", ["training_upcoming", "training_upcoming_europe"], "page"),
    190: ("training/archive", "services", ["training_archive", "training_archive_europe"], "page"),
    191: ("training/e-learning", "services", ["elearning", "elearning_europe"], "page"),
    192: ("training/materials", "services", ["materials", "materials_europe"], "page"),
    262: ("galaxy", None, [], "page"),
    264: ("eg-ci-pilot", None, [], "page"),
    268: ("data-management", None, [], "page"),
}
SKIP = {2}  # the Drupal login page

# Old Drupal listing ("Views") paths -> new paths
VIEW_PATHS = {
    "services": "services", "compute": "compute", "computational": "compute",
    "data": "data", "tools": "tools", "standards": "standards",
    "news": "news", "partners": "partners", "home": "", "calls": "calls",
}

# ------------------------------------------------------------------ helpers
GREEK = dict(zip("αβγδεζηθικλμνξοπρστυφχψωάέήίόύώϊϋΐΰς",
                 ["a", "v", "g", "d", "e", "z", "i", "th", "i", "k", "l", "m", "n", "x", "o", "p", "r", "s", "t", "y", "f", "ch", "ps", "o",
                  "a", "e", "i", "i", "o", "y", "o", "i", "y", "i", "y", "s"]))


def slugify(text):
    text = "".join(GREEK.get(c, c) for c in text.lower())
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    if len(text) > 60:
        text = text[:60].rsplit("-", 1)[0]
    return text or "item"


def norm_title(t):
    return re.sub(r"\s+", " ", t).strip().lower()


# ------------------------------------------------------- translation groups
# Drupal links translations through tnid; some EN/EL pairs were never linked,
# so pair those by identical title within the same content type.
groups = {}  # key -> {"en": node, "el": node}
for n in data["nodes"]:
    if n["nid"] in SKIP:
        continue
    if n["tnid"]:
        groups.setdefault(n["tnid"], {})[n["language"]] = n
unpaired = defaultdict(list)
for n in data["nodes"]:
    if n["nid"] in SKIP or n["tnid"]:
        continue
    if n["language"] == "und":
        groups[n["nid"]] = {"en": n, "el": n}  # language-neutral: show in both
    else:
        unpaired[(n["type"], norm_title(n["title"]))].append(n)
for (_, _), lst in unpaired.items():
    en = [x for x in lst if x["language"] == "en"]
    el = [x for x in lst if x["language"] == "el"]
    while en and el:
        a, b = en.pop(0), el.pop(0)
        groups[a["nid"]] = {"en": a, "el": b}
    for x in en + el:
        groups[x["nid"]] = {x["language"]: x}

group_of = {}
for key, g in groups.items():
    for n in g.values():
        group_of[n["nid"]] = key

# ------------------------------------------------------------- assign paths
SECTION_OF_TYPE = {"news": "news", "services": "services", "partner": "partners",
                   "training_services": "training-activities", "events": "events"}
paths = {}       # group key -> path (without language prefix, no slashes at ends)
page_meta = {}   # group key -> (sidebar, blocks, kind)
used = set(p for p, *_ in PAGES.values())
for key, g in sorted(groups.items()):
    nids = {n["nid"] for n in g.values()}
    page = next((PAGES[nid] for nid in nids if nid in PAGES), None)
    any_node = g.get("en") or g.get("el")
    if any_node["type"] == "page":
        if not page:
            sys.exit(f"page without a path mapping: {nids} {any_node['title']}")
        paths[key] = page[0]
        page_meta[key] = page[1:]
        continue
    section = SECTION_OF_TYPE[any_node["type"]]
    base = slugify((g.get("en") or any_node)["title"])
    path, i = f"{section}/{base}", 2
    while path in used:
        path, i = f"{section}/{base}-{i}", i + 1
    used.add(path)
    paths[key] = path


def url_of(path, lang):
    prefix = "/el" if lang == "el" else ""
    return f"{prefix}/{path}/" if path else f"{prefix}/"


def url_for_nid(nid, lang):
    """New URL of an old node, preferring the version in `lang`."""
    key = group_of.get(nid)
    if key is None:
        return None
    g = groups[key]
    use = lang if lang in g else next(iter(g))
    return url_of(paths[key], use)


# ---------------------------------------------------------- body rewriting
HOSTS = re.compile(r"^(?:https?:)?//(?:www\.)?(?:elixir-greece\.org|elixir\.imis\.athena-innovation\.gr)(?=/|$)", re.I)
used_files = set()
warnings = []


def rewrite_url(url, lang, where):
    original = url
    url = url.strip()
    if url.startswith("hhttps://"):        # typo in one old page
        url = url[1:]
    url = HOSTS.sub("", url) or "/"
    if re.match(r"^(?:[a-z]+:|#)", url, re.I):  # external, mailto:, anchors
        return url
    path, _, frag = url.partition("#")
    frag = f"#{frag}" if frag else ""
    p = path.lstrip("/")
    if p.startswith("sites/default/files/"):
        used_files.add(unquote(p[len("sites/default/files/"):].split("?")[0]))
        return "/" + p + frag
    link_lang = lang
    if p.startswith("el/"):
        p, link_lang = p[3:], "el"
    m = re.fullmatch(r"node/(\d+)/?", p)
    if m:
        new = url_for_nid(int(m.group(1)), link_lang)
        if new:
            return new + frag
        warnings.append(f"{where}: link to unknown/unpublished node {original}")
        return original
    if p.rstrip("/") in VIEW_PATHS:
        return url_of(VIEW_PATHS[p.rstrip("/")], link_lang) + frag
    if p in ("", "/"):
        return url_of("", link_lang) + frag
    if re.fullmatch(r"\d+", p):              # bare "94" = node/94
        new = url_for_nid(int(p), link_lang)
        if new:
            return new + frag
    warnings.append(f"{where}: left unchanged: {original}")
    return original


ATTR = re.compile(r'\b(href|src)\s*=\s*"([^"]*)"', re.I)


def clean_html(html, lang, where):
    if not html:
        return ""
    html = html.replace("&#13;", "").replace("\r", "")
    html = ATTR.sub(lambda m: f'{m.group(1)}="{rewrite_url(m.group(2), lang, where)}"', html)
    html = re.sub(r'\s*style="text-align:\s*justify;?"', "", html)
    html = re.sub(r'\s*align="justify"', "", html)
    html = re.sub(r"<p>(?:\s|&nbsp;|<br\s*/?>)*</p>\s*", "", html)
    return html.strip() + "\n"


SIMPLE_TAGS = {"p", "br", "a", "strong", "b", "em", "i", "ul", "ol", "li", "h2", "h3", "h4", "blockquote", "code"}


def is_simple(html):
    """True if the HTML can become Markdown without losing anything visible."""
    for tag, attrs in re.findall(r"<([a-zA-Z0-9]+)([^>]*)>", html):
        if tag.lower() not in SIMPLE_TAGS:
            return False
        attrs = re.sub(r'\s*(href|target|rel)="[^"]*"', "", attrs).strip(" /")
        if attrs:
            return False
    if "<!--" in html:
        return False
    return True


def to_body(html):
    """(extension, body text)"""
    if not html.strip():
        return "md", ""
    if is_simple(html):
        md = markdownify(html, heading_style="ATX", bullets="-", strip=["span"])
        md = re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"
        return "md", md
    return "html", html


# ------------------------------------------------------------ file writing
# Start from a clean slate: everything below is regenerated.
for d in (os.path.join(root, "content", "en"), os.path.join(root, "content", "el"),
          os.path.join(root, "static", "sites")):
    shutil.rmtree(d, ignore_errors=True)
written = []


def write(lang, path, kind, front, body_html):
    ext, body = to_body(body_html)
    rel = path or ""
    if kind in ("section", "home") or not rel:
        fn = os.path.join(root, "content", lang, rel, f"_index.{ext}")
    else:
        fn = os.path.join(root, "content", lang, f"{rel}.{ext}")
    os.makedirs(os.path.dirname(fn), exist_ok=True)
    front = {k: v for k, v in front.items() if v not in (None, [], "", {})}
    with open(fn, "w", encoding="utf-8") as f:
        f.write("---\n")
        f.write(yaml.safe_dump(front, allow_unicode=True, sort_keys=False, width=1000))
        f.write("---\n")
        if body:
            f.write(body)
    written.append(fn)


def aliases_for(g, lang):
    """Old addresses that should redirect to this page (Hugo adds /el/ itself)."""
    out = []
    for n in g.values():
        a = f"/node/{n['nid']}"
        if a not in out:
            out.append(a)
    return out


def iso(ts_or_str):
    if isinstance(ts_or_str, int):
        import datetime
        return datetime.datetime.fromtimestamp(ts_or_str, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return ts_or_str


def file_url(uri):
    rel = uri.replace("public://", "")
    if not os.path.isfile(os.path.join(old_files, rel)):
        warnings.append(f"file missing from the old archive, not used: {rel}")
        return None
    used_files.add(rel)
    return "/sites/default/files/" + rel


# ----------------------------------------------------------------- export
for key, g in groups.items():
    for lang in LANGS:
        n = g.get(lang)
        if not n:
            continue
        path = paths[key]
        where = f"node {n['nid']} ({lang})"
        front = {"title": n["title"], "translationKey": f"node-{key}"}
        body = clean_html(n.get("body", ""), lang, where)
        kind = "page"
        t = n["type"]
        if t == "page":
            sidebar, blocks, kind = page_meta[key]
            front["sidebar"] = sidebar
            front["blocks"] = blocks
            if n["images"]:
                front["images"] = [u for u in map(file_url, n["images"]) if u]
        elif t == "news":
            front["date"] = iso(n["publish_date"] or n["created"])
        elif t == "services":
            body = clean_html(n.get("description", ""), lang, where)
            front.update({
                "sidebar": "services_individual",
                "service_url": n["url"][0] if n["url"] else None,
                "service_type": n["service_type"],
                "institutions": n["institutions"],
                "tags": n["tags"],
            })
        elif t == "partner":
            front.update({
                "sidebar": "partners_about",
                "logo": file_url(n["logo"][0]) if n["logo"] else None,
                "link": n["link"][0] if n["link"] else None,
                "institution_type": n["institution_type"][0] if n["institution_type"] else None,
                "representatives": [{"name": r["title"], "url": r["url"]} if r["url"] else {"name": r["title"]}
                                    for r in n["representatives"]],
            })
            if n["services_offered"]:
                front["services_offered"] = clean_html(n["services_offered"], lang, where)
        elif t == "training_services":
            types = {"0": "event", "1": "material", "2": "e-learning"}
            d = n["dates"][0] if n["dates"] else {}
            front.update({
                "sidebar": "services_individual",
                "date": iso(n["created"]),
                "training_type": types.get((n["training_type"] or ["0"])[0], "event"),
                "start": d.get("value"),
                "end": d.get("value2") if d.get("value2") != d.get("value") else None,
                "location": n["location"][0] if n["location"] else None,
                "institutions": n["institutions"],
                "categories": n["categories"],
                "audience": [int(a) for a in n["audience"]],
            })
        elif t == "events":
            d = n["dates"][0] if n["dates"] else {}
            body = clean_html(n.get("event_description", "") or n.get("body", ""), lang, where)
            front.update({
                "date": iso(n["created"]),
                "start": d.get("value"),
                "end": d.get("value2") if d.get("value2") != d.get("value") else None,
                "location": n["location"][0] if n["location"] else None,
                "event_type": n["event_type"],
            })
        front["aliases"] = aliases_for(g, lang)
        if t == "page" and path == "":
            front["aliases"] = ["/home"] + front["aliases"]
        write(lang, path, kind, front, body)

# Listing pages that were Drupal Views (intro text came from the view header).
LISTINGS = [
    ("services", "service_page", None, "section", "Services", "Υπηρεσίες", []),
    ("compute", "computational", "Computational", "page", "Compute Services", "Υπολογιστικές Υπηρεσίες", ["/computational"]),
    ("data", "data", "Data", "page", "Data Services", "Υπηρεσίες Δεδομένων", []),
    ("tools", "tools", "Tools", "page", "Tools", "Εργαλεία", []),
    ("standards", "interoperability_standards", "Interoperability/Standards", "page",
     "Standards / Interoperability Services", "Υπηρεσίες Προδιαγραφών / Διαλειτουργικότητας", []),
]
for path, view, stype, kind, t_en, t_el, aliases in LISTINGS:
    for lang, title in (("en", t_en), ("el", t_el)):
        front = {"title": title, "translationKey": f"list-{path}", "layout": "services-list",
                 "sidebar": "services", "service_type": stype}
        if aliases:
            front["aliases"] = aliases
        write(lang, path, kind, front, clean_html(data["view_headers"][view][lang], lang, f"view {view}"))

for lang, title in (("en", "News"), ("el", "Νέα")):
    write(lang, "news", "section", {"title": title, "translationKey": "list-news", "layout": "news-list"}, "")
for lang, title in (("en", "Training activities"), ("el", "Εκπαιδευτικές δραστηριότητες")):
    write(lang, "training-activities", "section",
          {"title": title, "translationKey": "list-training", "layout": "training-list", "sidebar": "services"}, "")

# ------------------------------------------------------------ copy files
# Site-wide files used by the templates (logo, favicon, footer logos).
for f in ("ELIXIR_GREECE_white_background.fw_.png", "favicon.ico", "logo-etpa.png", "logo-espa.jpg"):
    used_files.add(f)
missing = []
dest_root = os.path.join(root, "static", "sites", "default", "files")
for rel in sorted(used_files):
    src = os.path.join(old_files, rel)
    if not os.path.isfile(src):
        missing.append(rel)
        continue
    dst = os.path.join(dest_root, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)

print(f"{len(written)} content files, {len(used_files) - len(missing)} uploaded files copied")
for w in warnings:
    print("WARN", w)
for m in missing:
    print("MISSING FILE", m)
