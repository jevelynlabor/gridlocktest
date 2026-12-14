#!/usr/bin/env python3
"""
Gridlock Holmes blog builder
=============================
This script reads posts.json (the list of every blog post) and updates:
  - blog.html                         (hero spotlight + post grid + sidebar counts)
  - blog/archive.html                 (full chronological list + sidebar counts)
  - blog/category/*.html              (per-category post list + sidebar counts)
  - blog/<slug>.html for every post    (prev/next links + sidebar counts)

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


# ---------------------------------------------------------------------------
# Load + validate data
# ---------------------------------------------------------------------------

def load_posts():
    if not os.path.exists(POSTS_JSON):
        sys.exit(f"ERROR: could not find {POSTS_JSON}")
    with open(POSTS_JSON) as f:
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
          <span class="post-meta">By {AUTHOR['name']} &bull; {p['date_display']}</span>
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


def write_if_changed(fpath, new_content, changed_flags):
    if not any(changed_flags):
        return
    old = open(fpath).read()
    if old != new_content:
        with open(fpath, "w") as f:
            f.write(new_content)
        print(f"  updated: {os.path.relpath(fpath, ROOT)}")
    else:
        print(f"  unchanged: {os.path.relpath(fpath, ROOT)}")


# ---------------------------------------------------------------------------
# blog.html  (hero spotlight + grid + sidebar)
# ---------------------------------------------------------------------------

def build_hub(posts):
    fpath = os.path.join(ROOT, "blog.html")
    content = open(fpath).read()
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
          <span class="post-meta">By {AUTHOR['name']} &bull; {newest['date_display']}</span>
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
    content = open(fpath).read()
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
          <div class="archive-row-date">{p['date_display']} &bull; {p['read_time']}</div>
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
        content = open(fpath).read()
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

def render_byline(p):
    return f'''      <span>By <a href="../about#jon-ellisdon" rel="author">{AUTHOR['name']}</a></span>
      <span><time datetime="{p['date']}">{p['date_display']}</time></span>
      <span>{p['read_time']}</span>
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


def render_article_schema(p, content):
    """Article JSON-LD. Description and image come from the post's own meta tags."""
    data = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": p["title"],
        "description": _meta(content, r'<meta name="description" content="([^"]*)"') or p["excerpt"],
        "image": _meta(content, r'<meta property="og:image" content="([^"]*)"') or f"{SITE_URL}/assets/images/gholmes.png",
        "datePublished": p["date"],
        "author": {
            "@type": "Person",
            "name": AUTHOR["name"],
            "url": AUTHOR["about_url"],
        },
        "publisher": {
            "@type": "Organization",
            "name": "Gridlock Holmes",
            "logo": {
                "@type": "ImageObject",
                "url": f"{SITE_URL}/assets/images/gholmes.png",
            },
        },
        "mainEntityOfPage": f"{SITE_URL}/blog/{p['slug']}",
    }
    return ('<script type="application/ld+json">\n'
            + json.dumps(data, indent=2, ensure_ascii=False)
            + '\n</script>\n')


def build_post_pages(posts):
    for i, p in enumerate(posts):
        # posts is sorted newest-first; "previous" chronologically = older = higher index
        older = posts[i + 1] if i + 1 < len(posts) else None   # published before this one
        newer = posts[i - 1] if i > 0 else None                # published after this one

        fpath = os.path.join(ROOT, "blog", f"{p['slug']}.html")
        if not os.path.exists(fpath):
            continue
        content = open(fpath).read()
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

def main():
    print("Gridlock Holmes blog builder\n" + "-" * 30)
    posts = load_posts()
    print(f"Loaded {len(posts)} posts from posts.json\n")
    check_post_files_exist(posts)

    print("Updating blog.html ...")
    build_hub(posts)

    print("Updating blog/archive.html ...")
    build_archive(posts)

    print("Updating category pages ...")
    build_category_pages(posts)

    print("Updating individual post pages (prev/next + sidebar) ...")
    build_post_pages(posts)

    print("\nDone. Open blog.html in a browser to check the result.")


if __name__ == "__main__":
    main()
