#!/usr/bin/env python3
"""
Gridlock Holmes blog builder
=============================
This script reads posts.json (the list of every blog post) and updates:
  - blog.html                         (hero spotlight + post grid + sidebar counts)
  - blog/archive.html                 (full chronological list + sidebar counts)
  - blog/category/*.html              (per-category post list + sidebar counts)
  - blog/<slug>.html for every post    (byline, author box, prev/next links,
                                        sidebar counts, Article + breadcrumb JSON-LD)
  - index.html                        (Organization + WebSite JSON-LD)
  - <path>/level-*/lesson*.html        (breadcrumb JSON-LD, see LESSON_FOLDERS)
  - tool pages in TOOL_PAGES          (SoftwareApplication JSON-LD)

The lesson lists on learn.html (one per path card) and learn/<path>.html are
rebuilt from each lesson page's own <h1>, so lesson titles can't drift apart.

It also checks every page's links: any link whose text mentions "generator"
and points at the homepage or old /generator goes to GENERATOR_URL, the logo
goes to HOME_URL, and Cookie Preferences gets a real fallback. Any link left
pointing at "#" or "" is printed as a WARNING.

Structured data goes in a BUILD:SCHEMA block (BUILD:ARTICLE_SCHEMA on posts)
just before </head>. If a page doesn't have the block yet, it is added.

It only ever touches the text between matching
    <!-- BUILD:SOMETHING -->  ...  <!-- /BUILD:SOMETHING -->
comments. Everything else in every file (design, nav, footer, article text)
is left completely untouched.

HOW TO USE:
  1. Add a new entry to posts.json for your new post.
  2. Create blog/<slug>.html for the new post (copy new-post-template.html).
  3. Run:  python3 build.py
  4. Check the terminal output, then check the site in a browser.

That's it - category counts, the archive list, the hub's post grid, and every
post's "previous/next" links are recalculated automatically.
"""

import html
import json
import os
import re
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
POSTS_JSON = os.path.join(ROOT, "posts.json")

# The five categories this site supports. To add a new category, add it here
# AND create a matching blog/category/<slug>.html file (copy an existing one).
CATEGORIES = [
    {"slug": "tutorials",         "label": "Tutorials",         "color": "var(--purple)"},
    {"slug": "platform-updates",  "label": "Platform Updates",  "color": "var(--teal)"},
    {"slug": "grid-detective",    "label": "Grid Detective",    "color": "var(--purple)"},
    {"slug": "for-educators",     "label": "For Educators",     "color": "var(--teal)"},
    {"slug": "gradient-tool",     "label": "Gradient Tool",     "color": "var(--pink)"},
]
CATEGORY_BY_SLUG = {c["slug"]: c for c in CATEGORIES}

# Blog author. Used for the post byline, the author box at the end of every
# post, the post cards on the blog pages and the Article structured data.
# Bio uses only facts that are on the About page - do not add credentials here
# that are not also shown there.
SITE_URL = "https://gridlock-holmes.com"
AUTHOR = {
    "name": "Jon Ellisdon",
    "about_url": f"{SITE_URL}/about#jon-ellisdon",
    "linkedin": "https://uk.linkedin.com/in/jon-ellisdon-80b90644",
    "photo": "assets/images/Jon-Ellisdon.jpg",
    "bio": ("Jon is the creator of Gridlock Holmes. He has a background in quality "
            "assurance, project management and transformation, and is ISTQB Certified "
            "and PRINCE2 Foundation certified. He built Gridlock Holmes to break "
            "technical concepts down into clear, practical steps."),
}

MONTHS = ["January","February","March","April","May","June","July",
          "August","September","October","November","December"]

ORG_ID = f"{SITE_URL}/#org"

# Homepage only: who runs the site, and the site itself.
HOME_SCHEMA = {
    "@context": "https://schema.org",
    "@graph": [
        {
            "@type": "Organization",
            "@id": ORG_ID,
            "name": "Gridlock Holmes",
            "url": f"{SITE_URL}/",
            "logo": f"{SITE_URL}/assets/images/gholmes.png",
            "founder": {"@type": "Person", "name": AUTHOR["name"], "url": AUTHOR["about_url"]},
            "sameAs": [AUTHOR["linkedin"]],
        },
        {
            "@type": "WebSite",
            "@id": f"{SITE_URL}/#website",
            "url": f"{SITE_URL}/",
            "name": "Gridlock Holmes",
            "publisher": {"@id": ORG_ID},
            "inLanguage": "en-GB",
        },
    ],
}

# Lesson folders. Every <folder>/level-*/lesson*.html page gets breadcrumbs
# Home > Learn > <path name> > <lesson title>. The path name is read from the
# <title> of learn/<folder>.html (e.g. "CSS Path - Learn CSS Grid" -> "CSS Path").
LESSON_FOLDERS = ["css", "tailwind", "scss", "jscript"]

# Tool pages that get SoftwareApplication markup. URL and description are read
# from each page's canonical link and meta description.
# The generator and gradient pages are left out until their merges are done.
TOOL_PAGES = [
    {"file": "grid-detective.html", "name": "Gridlock Holmes Grid Detective"},
]

# Site-wide links. The site has no shared header, so every build checks every
# page and puts these links back on the right target if one has drifted.
# Change a URL here, run the build, and every page follows.
GENERATOR_URL = "/css-grid-generator"   # any link whose text mentions "generator"
HOME_URL = "/"                          # the site logo
LOGO_LABEL = "Gridlock Holmes home"     # accessible name for the logo link
COOKIE_PREFS_FALLBACK = "/cookies"      # "Cookie Preferences" link if CookieYes doesn't load

# Google AdSense loader. Every page gets exactly one copy, straight after the
# CookieYes block (which itself comes after consent.js). Any other copy on the
# page is removed. The publisher ID must match ads.txt.
ADSENSE_CLIENT = "ca-pub-5252260984864192"
ADSENSE_TAG = (f'<script async src="https://pagead2.googlesyndication.com/pagead/js/'
               f'adsbygoogle.js?client={ADSENSE_CLIENT}" crossorigin="anonymous"></script>')
ADSENSE_AFTER = "<!-- End cookieyes banner -->"


# ---------------------------------------------------------------------------
# Load + validate data
# ---------------------------------------------------------------------------

def load_posts():
    if not os.path.exists(POSTS_JSON):
        sys.exit(f"ERROR: could not find {POSTS_JSON}")
    with open(POSTS_JSON, encoding="utf-8") as f:
        posts = json.load(f)

    for p in posts:
        required = ["slug", "title", "category_slug", "badge", "date",
                    "date_display", "read_time", "words", "excerpt",
                    "image", "image_alt"]
        missing = [k for k in required if k not in p]
        if missing:
            sys.exit(f"ERROR: post '{p.get('slug','?')}' is missing fields: {missing}")
        if p["category_slug"] not in CATEGORY_BY_SLUG:
            sys.exit(f"ERROR: post '{p['slug']}' has unknown category_slug "
                      f"'{p['category_slug']}'. Must be one of: "
                      f"{', '.join(CATEGORY_BY_SLUG)}")
        try:
            datetime.strptime(p["date"], "%Y-%m-%d")
        except ValueError:
            sys.exit(f"ERROR: post '{p['slug']}' has date '{p['date']}' - "
                      f"must be in YYYY-MM-DD format.")
        # Optional: "date_modified": "YYYY-MM-DD" when a post is substantially
        # edited. It is shown in the byline as "Updated ..." and used as
        # dateModified in the structured data. Without it, dateModified = date.
        if "date_modified" in p:
            try:
                datetime.strptime(p["date_modified"], "%Y-%m-%d")
            except ValueError:
                sys.exit(f"ERROR: post '{p['slug']}' has date_modified "
                          f"'{p['date_modified']}' - must be in YYYY-MM-DD format.")

    # newest first
    posts.sort(key=lambda p: p["date"], reverse=True)
    return posts


def check_post_files_exist(posts):
    missing = []
    for p in posts:
        path = os.path.join(ROOT, "blog", f"{p['slug']}.html")
        if not os.path.exists(path):
            missing.append(path)
    if missing:
        print("WARNING: posts.json references files that don't exist yet:")
        for m in missing:
            print(f"   - {m}")
        print("  Create these files (copy new-post-template.html) before publishing.\n")


# ---------------------------------------------------------------------------
# Small render helpers
# ---------------------------------------------------------------------------

def category_counts(posts):
    counts = {c["slug"]: 0 for c in CATEGORIES}
    for p in posts:
        counts[p["category_slug"]] += 1
    return counts


def render_sidebar_categories(posts, cat_href):
    """cat_href(slug) -> href string, differs depending on which file we're writing into."""
    counts = category_counts(posts)
    lines = ['    <div class="sidebar-card">', '      <h3>Categories</h3>']
    for c in CATEGORIES:
        lines.append(
            f'      <a class="cat-link" href="{cat_href(c["slug"])}">{c["label"]} '
            f'<span style="float:right;">{counts[c["slug"]]}</span></a>'
        )
    lines.append('    </div>')
    return "\n".join(lines) + "\n"


def render_post_card(p, image_href, post_href):
    color = CATEGORY_BY_SLUG[p["category_slug"]]["color"]
    return f'''    <div class="post-card">
      <div class="post-img">
        <img src="{image_href}" alt="{p['image_alt']}" loading="lazy">
      </div>
      <div class="post-body">
        <div class="post-cat" style="color:{color};">{p['badge']}</div>
        <h3>{p['title']}</h3>
        <p style="font-size:0.85rem;color:var(--muted);margin:8px 0 14px;">{p['excerpt']}</p>
        <div style="display:flex;gap:16px;align-items:center;">
          <span class="post-meta">By {AUTHOR['name']} &bull; <time datetime="{p['date']}">{p['date_display']}</time></span>
          <a href="{post_href}" style="font-size:0.85rem;font-weight:600;color:var(--teal);">Read post &rarr;</a>
        </div>
      </div>
    </div>'''


def render_empty_state(label, blog_href):
    return f'''    <div class="empty-state">
      <strong>No {label} posts yet</strong>
      We have not published in this category yet, but it is on the roadmap. Check the <a href="{blog_href}" style="color:var(--teal);">full blog</a> for other posts in the meantime.
    </div>'''


def replace_between(content, marker, new_inner, fpath):
    """Replace everything between <!-- BUILD:marker --> and <!-- /BUILD:marker -->."""
    pattern = re.compile(
        r'(<!-- BUILD:' + re.escape(marker) + r' -->\n)(.*?)(\s*<!-- /BUILD:' + re.escape(marker) + r' -->)',
        re.DOTALL
    )
    # Trailing newlines are dropped because group(3) already starts with the
    # whitespace before the closing marker; keeping them added a blank line
    # on every run.
    # A block that started out empty has no newline before its closing
    # marker, so add one to keep the marker on its own line.
    new_inner = new_inner.rstrip("\n")

    def _sub(m):
        closing = m.group(3)
        if new_inner and not closing.startswith(("\n", "\r\n")):
            closing = "\n" + closing
        return m.group(1) + new_inner + closing

    new_content, n = pattern.subn(_sub, content, count=1)
    if n != 1:
        print(f"  WARNING: marker '{marker}' not found (or found more than once) in {fpath} - skipped.")
        return content, False
    return new_content, True


def read_file(fpath):
    with open(fpath, encoding="utf-8") as f:
        return f.read()


def write_if_changed(fpath, new_content, changed_flags):
    if not any(changed_flags):
        return
    old = read_file(fpath)
    if old != new_content:
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(new_content)
        print(f"  updated: {os.path.relpath(fpath, ROOT)}")
    else:
        print(f"  unchanged: {os.path.relpath(fpath, ROOT)}")


# ---------------------------------------------------------------------------
# blog.html  (hero spotlight + grid + sidebar)
# ---------------------------------------------------------------------------

def build_hub(posts):
    fpath = os.path.join(ROOT, "blog.html")
    content = read_file(fpath)
    changed = []

    newest = posts[0]
    rest = posts[1:]

    hero = f'''  <div class="hero-featured-wrap">
    <a href="blog/{newest['slug']}" class="hero-featured" style="text-decoration:none;">
      <div class="hero-featured-img">
        <img src="{newest['image']}" alt="{newest['image_alt']}" loading="lazy">
      </div>
      <div class="hero-featured-body">
        <div class="hero-featured-label" style="color:{CATEGORY_BY_SLUG[newest['category_slug']]['color']};">Latest &bull; {newest['badge']}</div>
        <h2>{newest['title']}</h2>
        <p>{newest['excerpt']}</p>
        <div class="hero-featured-meta">
          <span class="post-meta">By {AUTHOR['name']} &bull; <time datetime="{newest['date']}">{newest['date_display']}</time></span>
          <span style="font-size:0.85rem;font-weight:600;color:var(--teal);">Read post &rarr;</span>
        </div>
      </div>
    </a>
  </div>
'''
    content, ok = replace_between(content, "HERO_FEATURED", hero, fpath); changed.append(ok)

    cards = "\n\n".join(
        render_post_card(
            p,
            image_href=f"{p['image']}",
            post_href=f"blog/{p['slug']}",
        )
        for p in rest
    )
    content, ok = replace_between(content, "POST_LIST", cards + "\n", fpath); changed.append(ok)

    sidebar = render_sidebar_categories(posts, lambda slug: f"blog/category/{slug}")
    content, ok = replace_between(content, "SIDEBAR_CATEGORIES", sidebar, fpath); changed.append(ok)

    write_if_changed(fpath, content, changed)


# ---------------------------------------------------------------------------
# blog/archive.html
# ---------------------------------------------------------------------------

def build_archive(posts):
    fpath = os.path.join(ROOT, "blog", "archive.html")
    content = read_file(fpath)
    changed = []

    groups = {}
    for p in posts:
        d = datetime.strptime(p["date"], "%Y-%m-%d")
        key = (d.year, d.month)
        groups.setdefault(key, []).append(p)

    blocks = []
    for (year, month) in sorted(groups.keys(), reverse=True):
        blocks.append(f'    <div class="archive-group">\n      <div class="archive-group-title">{MONTHS[month-1]} {year}</div>\n')
        for p in groups[(year, month)]:
            color = CATEGORY_BY_SLUG[p["category_slug"]]["color"]
            blocks.append(f'''
      <div class="archive-row">
        <a href="{p['slug']}" class="archive-thumb">
          <img src="../{p['image']}" alt="{p['image_alt']}" loading="lazy">
        </a>
        <div class="archive-row-body">
          <div class="archive-row-cat" style="color:{color};">{p['badge']}</div>
          <h3><a href="{p['slug']}" style="color:inherit;">{p['title']}</a></h3>
          <div class="archive-row-date"><time datetime="{p['date']}">{p['date_display']}</time> &bull; {p['read_time']}</div>
        </div>
      </div>''')
        blocks.append("\n    </div>\n")

    content, ok = replace_between(content, "ARCHIVE_LIST", "".join(blocks), fpath); changed.append(ok)

    sidebar = render_sidebar_categories(posts, lambda slug: f"category/{slug}")
    content, ok = replace_between(content, "SIDEBAR_CATEGORIES", sidebar, fpath); changed.append(ok)

    write_if_changed(fpath, content, changed)


# ---------------------------------------------------------------------------
# blog/category/<slug>.html
# ---------------------------------------------------------------------------

def build_category_pages(posts):
    for cat in CATEGORIES:
        fpath = os.path.join(ROOT, "blog", "category", f"{cat['slug']}.html")
        if not os.path.exists(fpath):
            print(f"  WARNING: {fpath} does not exist - skipping. "
                  f"Create it (copy an existing category page) to enable this category.")
            continue
        content = read_file(fpath)
        changed = []

        matching = [p for p in posts if p["category_slug"] == cat["slug"]]
        if matching:
            body = "\n\n".join(
                render_post_card(
                    p,
                    image_href=f"../../{p['image']}",
                    post_href=f"../{p['slug']}",
                )
                for p in matching
            ) + "\n"
        else:
            body = render_empty_state(cat["label"], "../../blog") + "\n"

        content, ok = replace_between(content, "POST_LIST", body, fpath); changed.append(ok)

        sidebar = render_sidebar_categories(posts, lambda slug: f"{slug}")
        content, ok = replace_between(content, "SIDEBAR_CATEGORIES", sidebar, fpath); changed.append(ok)

        write_if_changed(fpath, content, changed)


# ---------------------------------------------------------------------------
# blog/<slug>.html - prev/next nav + sidebar counts only
# ---------------------------------------------------------------------------

def display_date(iso):
    d = datetime.strptime(iso, "%Y-%m-%d")
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def date_modified(p):
    return p.get("date_modified", p["date"])


def render_byline(p):
    updated = ""
    if date_modified(p) != p["date"]:
        updated = (f'      <span>Updated <time datetime="{date_modified(p)}">'
                   f'{display_date(date_modified(p))}</time></span>\n')
    return f'''      <span>By <a href="../about#jon-ellisdon" rel="author">{AUTHOR['name']}</a></span>
      <span><time datetime="{p['date']}">{p['date_display']}</time></span>
{updated}      <span>{p['read_time']}</span>
'''


def render_author_box():
    """The author box shown at the end of every post. One definition, every post."""
    return f'''      <aside class="author-box" aria-label="About the author">
        <img src="../{AUTHOR['photo']}" class="author-box-img" alt="{AUTHOR['name']}" width="72" height="72" loading="lazy">
        <div class="author-box-body">
          <div class="author-box-label">Written by</div>
          <div class="author-box-name"><a href="../about#jon-ellisdon">{AUTHOR['name']}</a></div>
          <p>{AUTHOR['bio']}</p>
          <div class="author-box-links">
            <a href="../about#jon-ellisdon">More about Jon</a>
            <a href="{AUTHOR['linkedin']}" target="_blank" rel="noopener noreferrer">LinkedIn</a>
          </div>
        </div>
      </aside>
'''


def _meta(content, pattern):
    m = re.search(pattern, content)
    return html.unescape(m.group(1)) if m else None


def meta_description(content):
    return _meta(content, r'<meta name="description" content="([^"]*)"')


def canonical_url(content):
    return _meta(content, r'<link rel="canonical" href="([^"]*)"')


def page_title(content):
    return _meta(content, r'<title>([^<]*)</title>')


def h1_text(content):
    """The visible main heading, with inner tags removed (e.g. <em>)."""
    m = re.search(r'<h1[^>]*>(.*?)</h1>', content, re.DOTALL)
    if not m:
        return None
    text = re.sub(r'<[^>]+>', '', m.group(1))
    return html.unescape(re.sub(r'\s+', ' ', text)).strip()


def ld_script(data):
    """A JSON-LD <script> block. '</' is escaped so text can never close the tag."""
    body = json.dumps(data, indent=2, ensure_ascii=False).replace("</", "<\\/")
    return '<script type="application/ld+json">\n' + body + '\n</script>\n'


def ensure_marker(content, marker):
    """Add an empty BUILD block just before </head> if the page doesn't have one,
    so new pages of a type pick up their structured data automatically."""
    if f"<!-- BUILD:{marker} -->" in content:
        return content
    block = f"<!-- BUILD:{marker} -->\n<!-- /BUILD:{marker} -->\n"
    return content.replace("</head>", block + "</head>", 1)


def breadcrumbs(items):
    """items: list of (name, url). The last item (the current page) has no url."""
    elements = []
    for i, (name, url) in enumerate(items, start=1):
        el = {"@type": "ListItem", "position": i, "name": name}
        if url:
            el["item"] = url
        elements.append(el)
    return {"@type": "BreadcrumbList", "itemListElement": elements}


def render_article_schema(p, content):
    """Article + breadcrumbs. Headline is the visible <h1>; description and
    image come from the post's own meta tags."""
    title = h1_text(content) or p["title"]
    data = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Article",
                "headline": title,
                "description": meta_description(content) or p["excerpt"],
                "image": _meta(content, r'<meta property="og:image" content="([^"]*)"') or f"{SITE_URL}/assets/images/gholmes.png",
                "datePublished": p["date"],
                "dateModified": date_modified(p),
                "mainEntityOfPage": f"{SITE_URL}/blog/{p['slug']}",
                "author": {"@type": "Person", "name": AUTHOR["name"], "url": AUTHOR["about_url"]},
                "publisher": {"@id": ORG_ID},
            },
            breadcrumbs([
                ("Home", f"{SITE_URL}/"),
                ("Blog", f"{SITE_URL}/blog"),
                (title, None),
            ]),
        ],
    }
    return ld_script(data)


def build_post_pages(posts):
    for i, p in enumerate(posts):
        # posts is sorted newest-first; "previous" chronologically = older = higher index
        older = posts[i + 1] if i + 1 < len(posts) else None   # published before this one
        newer = posts[i - 1] if i > 0 else None                # published after this one

        fpath = os.path.join(ROOT, "blog", f"{p['slug']}.html")
        if not os.path.exists(fpath):
            continue
        content = read_file(fpath)
        changed = []

        prev_html = ""
        if older:
            prev_html = f'''<a href="{older['slug']}" class="post-nav-link prev">
          <span class="post-nav-label">&larr; Previous post</span>
          <span class="post-nav-title">{older['title']}</span>
        </a>'''
        else:
            prev_html = "<span></span>"

        next_html = ""
        if newer:
            next_html = f'''<a href="{newer['slug']}" class="post-nav-link next">
          <span class="post-nav-label">Next post &rarr;</span>
          <span class="post-nav-title">{newer['title']}</span>
        </a>'''
        else:
            next_html = "<span></span>"

        nav = f'''      <div class="post-nav">
        {prev_html}
        {next_html}
      </div>
'''
        content, ok = replace_between(content, "POST_NAV", nav, fpath); changed.append(ok)

        sidebar = render_sidebar_categories(posts, lambda slug: f"category/{slug}")
        content, ok = replace_between(content, "SIDEBAR_CATEGORIES", sidebar, fpath); changed.append(ok)

        content, ok = replace_between(content, "BYLINE", render_byline(p), fpath); changed.append(ok)
        content, ok = replace_between(content, "AUTHOR_BOX", render_author_box(), fpath); changed.append(ok)
        content, ok = replace_between(content, "ARTICLE_SCHEMA", render_article_schema(p, content), fpath); changed.append(ok)

        write_if_changed(fpath, content, changed)


# ---------------------------------------------------------------------------
# Structured data for the homepage, lessons and tool pages
# ---------------------------------------------------------------------------

def update_schema_block(fpath, data):
    content = read_file(fpath)
    content = ensure_marker(content, "SCHEMA")
    content, ok = replace_between(content, "SCHEMA", ld_script(data), fpath)
    write_if_changed(fpath, content, [True] if ok else [])


def learn_path_name(folder):
    """'CSS Path - Learn CSS Grid | Gridlock Holmes' -> 'CSS Path'."""
    title = page_title(read_file(os.path.join(ROOT, "learn", f"{folder}.html"))) or ""
    return title.split(" - ")[0].split(" | ")[0].strip()


def build_site_schema():
    update_schema_block(os.path.join(ROOT, "index.html"), HOME_SCHEMA)

    for folder in LESSON_FOLDERS:
        path_name = learn_path_name(folder)
        folder_path = os.path.join(ROOT, folder)
        for level in sorted(os.listdir(folder_path)):
            level_path = os.path.join(folder_path, level)
            if not (level.startswith("level-") and os.path.isdir(level_path)):
                continue
            for name in sorted(os.listdir(level_path)):
                if not re.fullmatch(r"lesson\d+\.html", name):
                    continue
                fpath = os.path.join(level_path, name)
                title = h1_text(read_file(fpath))
                if not title:
                    print(f"  WARNING: no <h1> in {fpath} - skipped.")
                    continue
                update_schema_block(fpath, {
                    "@context": "https://schema.org",
                    **breadcrumbs([
                        ("Home", f"{SITE_URL}/"),
                        ("Learn", f"{SITE_URL}/learn"),
                        (path_name, f"{SITE_URL}/learn/{folder}"),
                        (title, None),
                    ]),
                })

    for tool in TOOL_PAGES:
        fpath = os.path.join(ROOT, tool["file"])
        content = read_file(fpath)
        update_schema_block(fpath, {
            "@context": "https://schema.org",
            "@type": "SoftwareApplication",
            "name": tool["name"],
            "url": canonical_url(content),
            "description": meta_description(content),
            "applicationCategory": "DeveloperApplication",
            "operatingSystem": "Web",
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "GBP"},
            "publisher": {"@id": ORG_ID},
        })


# ---------------------------------------------------------------------------
# Lesson lists on /learn and /learn/<path>
# ---------------------------------------------------------------------------
# The single source of truth is each lesson's own <h1> ("Lesson 4: Spanning
# Columns" -> "Spanning Columns"). Change a lesson's heading, run the build,
# and /learn and the path page both follow. There is no separate list to edit.

LEVEL_NAMES = {1: "The Basics", 2: "Real Layouts", 3: "Advanced Techniques"}


def path_lessons(folder):
    """[{level, num, title, href}] for one path, in lesson order, read from the lesson pages."""
    lessons = []
    folder_path = os.path.join(ROOT, folder)
    for level in sorted(os.listdir(folder_path)):
        m_level = re.fullmatch(r"level-(\d+)", level)
        if not m_level:
            continue
        for name in os.listdir(os.path.join(folder_path, level)):
            m_num = re.fullmatch(r"lesson(\d+)\.html", name)
            if not m_num:
                continue
            h1 = h1_text(read_file(os.path.join(folder_path, level, name))) or ""
            title = re.sub(r"^Lesson\s+\d+\s*:\s*", "", h1).strip()
            if not title:
                print(f"  WARNING: no <h1> in {folder}/{level}/{name} - left out of the lesson lists.")
                continue
            lessons.append({"level": int(m_level.group(1)), "num": int(m_num.group(1)), "title": title,
                            "href": f"{folder}/{level}/lesson{m_num.group(1)}"})
    return sorted(lessons, key=lambda l: l["num"])


def render_path_page_rows(lessons, level):
    return "\n".join(
        f'          <a class="lesson-row" href="../{l["href"]}"><div class="lesson-num">{l["num"]}</div>'
        f'<div class="lesson-title">{html.escape(l["title"], quote=False)}</div>'
        f'<span class="lesson-row-arrow">&rarr;</span></a>'
        for l in lessons if l["level"] == level)


def render_learn_card_lessons(lessons):
    """Collapsible lesson list for a path card on /learn. Only Level 1 is linked."""
    out = ['        <details class="path-lessons">',
           f'          <summary>See all {len(lessons)} lessons</summary>']
    for level in sorted({l["level"] for l in lessons}):
        label = ("" if level == 1 else
                 f' <span class="unlock-label">Unlocks after Level {level - 1}</span>')
        out.append(f'          <div class="path-lessons-level">Level {level}: {LEVEL_NAMES.get(level, "")}{label}</div>')
        out.append(f'          <ol class="path-lessons-list" start="{min(l["num"] for l in lessons if l["level"] == level)}">')
        for l in lessons:
            if l["level"] != level:
                continue
            title = html.escape(l["title"], quote=False)
            out.append(f'            <li><a href="{l["href"]}">{title}</a></li>' if level == 1
                       else f'            <li>{title}</li>')
        out.append("          </ol>")
    out.append("        </details>")
    return "\n".join(out)


def build_learn_pages():
    learn_path = os.path.join(ROOT, "learn.html")
    learn = read_file(learn_path)
    learn_flags = []
    for folder in LESSON_FOLDERS:
        lessons = path_lessons(folder)
        if len(lessons) != 9:
            print(f"  WARNING: {folder} path has {len(lessons)} lessons (expected 9).")

        page_path = os.path.join(ROOT, "learn", f"{folder}.html")
        page = read_file(page_path)
        flags = []
        for level in (1, 2, 3):
            page, ok = replace_between(page, f"LESSONS_L{level}", render_path_page_rows(lessons, level), page_path)
            flags.append(ok)
        write_if_changed(page_path, page, flags)

        learn, ok = replace_between(learn, f"PATH_LESSONS_{folder.upper()}",
                                    render_learn_card_lessons(lessons), learn_path)
        learn_flags.append(ok)
    write_if_changed(learn_path, learn, learn_flags)


# ---------------------------------------------------------------------------
# Site-wide links (generator, logo, cookie preferences) on every page
# ---------------------------------------------------------------------------

A_TAG = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.S)
HREF_ATTR = re.compile(r"""\bhref=(["'])(.*?)\1""")
CLASS_ATTR = re.compile(r"""\bclass=(["'])(.*?)\1""")


def site_html_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("node_modules", "netlify")]
        for name in sorted(filenames):
            if name.endswith(".html") and not name.startswith("google"):
                yield os.path.join(dirpath, name)


def _points_home_or_old_generator(href):
    """True for '/', './', '../', '../../', 'index.html', 'generator', '../../generator' ..."""
    path = re.sub(r"^(\./|\.\./)+", "", href).lstrip("/")
    return path in ("", "index", "index.html", "generator", "generator.html")


def _fix_link(m):
    attrs, inner = m.group(1), m.group(2)
    href_m = HREF_ATTR.search(attrs)
    if not href_m:
        return m.group(0)
    href = href_m.group(2)
    classes = (CLASS_ATTR.search(attrs) or [None, None, ""])[2].split()
    text = " ".join(re.sub(r"<[^>]+>", "", inner).split()).lower()

    new_href, new_attrs = href, attrs
    if "logo" in classes:
        new_href = HOME_URL
        if "aria-label=" not in attrs:
            new_attrs += f' aria-label="{LOGO_LABEL}"'
    elif "cky-banner-element" in classes:
        if href in ("", "#"):
            new_href = COOKIE_PREFS_FALLBACK
    elif "generator" in text and "gradient" not in text and _points_home_or_old_generator(href):
        new_href = GENERATOR_URL

    if new_href == href and new_attrs == attrs:
        return m.group(0)
    q = href_m.group(1)
    new_attrs = new_attrs.replace(href_m.group(0), f"href={q}{new_href}{q}", 1)
    return f"<a{new_attrs}>{inner}</a>"


ADSENSE_ANY = re.compile(
    r'[ \t]*(?:<!-- Google AdSense[^>]*-->\s*)?'
    r'<script\b[^>]*\bsrc="https://pagead2\.googlesyndication\.com/pagead/js/adsbygoogle\.js[^"]*"[^>]*>\s*</script>'
    r'[ \t]*\n?')


def place_adsense(content, fpath):
    """Remove every adsbygoogle.js loader, then add one right after CookieYes."""
    rel = os.path.relpath(fpath, ROOT)
    for m in re.finditer(r"adsbygoogle\.js\?client=([\w-]+)", content):
        if m.group(1) != ADSENSE_CLIENT:
            print(f"  WARNING: {rel} uses AdSense client {m.group(1)} - replaced with {ADSENSE_CLIENT}.")
    if content.count(ADSENSE_AFTER) != 1:
        print(f"  WARNING: {rel} has no single CookieYes block - AdSense not placed.")
        return content
    content = ADSENSE_ANY.sub("", content)
    block = f"{ADSENSE_AFTER}\n<!-- Google AdSense: one copy per page, after consent.js and CookieYes -->\n{ADSENSE_TAG}"
    return content.replace(ADSENSE_AFTER, block, 1)


def build_site_links():
    for fpath in site_html_files():
        content = read_file(fpath)
        new = A_TAG.sub(_fix_link, content)
        new = place_adsense(new, fpath)
        if new != content:
            write_if_changed(fpath, new, [True])
        for m in A_TAG.finditer(new):
            href_m = HREF_ATTR.search(m.group(1))
            if href_m and href_m.group(2) in ("", "#"):
                print(f"  WARNING: empty or '#' link in {os.path.relpath(fpath, ROOT)}: {m.group(0)[:90]}")


# ---------------------------------------------------------------------------

def main():
    print("Gridlock Holmes blog builder\n" + "-" * 30)
    posts = load_posts()
    print(f"Loaded {len(posts)} posts from posts.json\n")
    check_post_files_exist(posts)

    print("Checking site-wide links and AdSense loader ...")
    build_site_links()

    print("Updating lesson lists on /learn and /learn/<path> (from lesson <h1>s) ...")
    build_learn_pages()

    print("Updating blog.html ...")
    build_hub(posts)

    print("Updating blog/archive.html ...")
    build_archive(posts)

    print("Updating category pages ...")
    build_category_pages(posts)

    print("Updating individual post pages (prev/next + sidebar) ...")
    build_post_pages(posts)

    print("Updating structured data (homepage, lessons, tool pages) ...")
    build_site_schema()

    print("\nDone. Open blog.html in a browser to check the result.")


if __name__ == "__main__":
    main()
