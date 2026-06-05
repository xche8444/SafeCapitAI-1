"""
Blog / Insights routes for SEO content system.

Public endpoints  : GET /v1/articles, GET /v1/articles/{slug}
Admin endpoints   : CRUD under /v1/admin/articles
Render endpoints  : /render/insights, /render/insights/{slug}, /render/sitemap.xml
"""

from fastapi import APIRouter, HTTPException, Depends, Query, UploadFile, File
from fastapi.responses import HTMLResponse, Response
from psycopg2.extras import RealDictCursor
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List
import json as _json
import re
import os
import uuid

from . import models
from .routes import get_current_user_from_bearer, _ensure_admin, security
from database.db_pool import get_conn, release_conn, get_cursor

router = APIRouter()

BASE_URL = os.getenv("BASE_URL", "https://www.safecapitai.com")
UPLOAD_DIR = Path(os.getenv("ARTICLE_UPLOAD_DIR", "/usr/share/nginx/html/uploads/blog"))

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _slugify(text: str) -> str:
    """Convert text to URL-friendly slug."""
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug


def _row_to_response(row: dict, include_body: bool = False) -> dict:
    """Convert a DB row dict to an ArticleResponse-compatible dict."""
    data = {
        "article_id": row["article_id"],
        "slug": row["slug"],
        "title": row["title"],
        "excerpt": row.get("excerpt"),
        "cover_image": row.get("cover_image"),
        "author_name": row["author_name"],
        "meta_title": row.get("meta_title"),
        "meta_desc": row.get("meta_desc"),
        "keywords": row.get("keywords") or [],
        "category": row["category"],
        "tags": row.get("tags") or [],
        "status": row["status"],
        "published_at": str(row["published_at"]) if row.get("published_at") else None,
        "language": row.get("language", "en"),
        "created_at": str(row["created_at"]) if row.get("created_at") else None,
        "updated_at": str(row["updated_at"]) if row.get("updated_at") else None,
    }
    if include_body:
        data["body_html"] = row.get("body_html")
    return data


# ---------------------------------------------------------------------------
# Public endpoints
# ---------------------------------------------------------------------------

@router.get("/articles", tags=["Articles"])
async def list_published_articles(
    page: int = Query(1, ge=1),
    per_page: int = Query(12, ge=1, le=50),
    category: Optional[str] = None,
    tag: Optional[str] = None,
    language: str = "en",
):
    """List published articles (public, no auth)."""
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        where = "WHERE status = 'published' AND language = %s"
        params: list = [language]

        if category:
            where += " AND category = %s"
            params.append(category)
        if tag:
            where += " AND %s = ANY(tags)"
            params.append(tag)

        # Count
        cur.execute(f"SELECT COUNT(*) AS total FROM content.articles {where}", params)
        total = cur.fetchone()["total"]

        # Fetch page
        offset = (page - 1) * per_page
        cur.execute(
            f"""
            SELECT * FROM content.articles
            {where}
            ORDER BY published_at DESC
            LIMIT %s OFFSET %s
            """,
            params + [per_page, offset],
        )
        rows = cur.fetchall()

        return {
            "articles": [_row_to_response(r) for r in rows],
            "total": total,
            "page": page,
            "per_page": per_page,
        }
    finally:
        if conn:
            release_conn(conn)


@router.get("/articles/{slug}", tags=["Articles"])
async def get_article_by_slug(slug: str):
    """Get a single published article by slug (public, no auth)."""
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            "SELECT * FROM content.articles WHERE slug = %s AND status = 'published'",
            (slug,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Article not found")
        return _row_to_response(row, include_body=True)
    finally:
        if conn:
            release_conn(conn)


# ---------------------------------------------------------------------------
# Admin endpoints
# ---------------------------------------------------------------------------

@router.get("/admin/articles", tags=["Admin", "Articles"])
async def admin_list_articles(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    current_user: dict = Depends(get_current_user_from_bearer),
):
    """List all articles including drafts (admin only)."""
    _ensure_admin(current_user)
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        where = "WHERE 1=1"
        params: list = []
        if status:
            where += " AND status = %s"
            params.append(status)

        cur.execute(f"SELECT COUNT(*) AS total FROM content.articles {where}", params)
        total = cur.fetchone()["total"]

        offset = (page - 1) * per_page
        cur.execute(
            f"""
            SELECT * FROM content.articles
            {where}
            ORDER BY updated_at DESC
            LIMIT %s OFFSET %s
            """,
            params + [per_page, offset],
        )
        rows = cur.fetchall()

        return {
            "articles": [_row_to_response(r, include_body=True) for r in rows],
            "total": total,
            "page": page,
            "per_page": per_page,
        }
    finally:
        if conn:
            release_conn(conn)


@router.post("/admin/articles", tags=["Admin", "Articles"])
async def admin_create_article(
    payload: models.ArticleCreateRequest,
    current_user: dict = Depends(get_current_user_from_bearer),
):
    """Create a new article (admin only)."""
    _ensure_admin(current_user)
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        slug = payload.slug or _slugify(payload.title)

        # Check uniqueness
        cur.execute("SELECT 1 FROM content.articles WHERE slug = %s", (slug,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail=f"Slug '{slug}' already exists")

        now = datetime.now(timezone.utc)
        published_at = now if payload.status == "published" else None

        cur.execute(
            """
            INSERT INTO content.articles
                (slug, title, excerpt, body_html, cover_image, author_name,
                 meta_title, meta_desc, keywords, category, tags,
                 status, published_at, language, created_by, updated_by,
                 created_at, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            RETURNING *
            """,
            (
                slug, payload.title, payload.excerpt, payload.body_html,
                payload.cover_image, payload.author_name,
                payload.meta_title, payload.meta_desc,
                payload.keywords or [], payload.category, payload.tags or [],
                payload.status, published_at, payload.language,
                current_user.get("user_id"), current_user.get("user_id"),
                now, now,
            ),
        )
        row = cur.fetchone()
        conn.commit()
        return _row_to_response(row, include_body=True)
    except HTTPException:
        raise
    except Exception as e:
        if conn:
            conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            release_conn(conn)


@router.put("/admin/articles/{article_id}", tags=["Admin", "Articles"])
async def admin_update_article(
    article_id: int,
    payload: models.ArticleUpdateRequest,
    current_user: dict = Depends(get_current_user_from_bearer),
):
    """Update an existing article (admin only)."""
    _ensure_admin(current_user)
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        # Build dynamic SET clause from non-None fields
        updates = payload.model_dump(exclude_none=True)
        if not updates:
            raise HTTPException(status_code=400, detail="No fields to update")

        updates["updated_by"] = current_user.get("user_id")
        updates["updated_at"] = datetime.now(timezone.utc)

        # If slug is being changed, check uniqueness
        if "slug" in updates:
            cur.execute(
                "SELECT 1 FROM content.articles WHERE slug = %s AND article_id != %s",
                (updates["slug"], article_id),
            )
            if cur.fetchone():
                raise HTTPException(status_code=409, detail=f"Slug '{updates['slug']}' already exists")

        set_parts = []
        values = []
        for key, val in updates.items():
            set_parts.append(f"{key} = %s")
            values.append(val)

        values.append(article_id)
        cur.execute(
            f"UPDATE content.articles SET {', '.join(set_parts)} WHERE article_id = %s RETURNING *",
            values,
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Article not found")
        conn.commit()
        return _row_to_response(row, include_body=True)
    except HTTPException:
        raise
    except Exception as e:
        if conn:
            conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            release_conn(conn)


@router.delete("/admin/articles/{article_id}", tags=["Admin", "Articles"])
async def admin_delete_article(
    article_id: int,
    current_user: dict = Depends(get_current_user_from_bearer),
):
    """Delete an article (admin only)."""
    _ensure_admin(current_user)
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("DELETE FROM content.articles WHERE article_id = %s", (article_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Article not found")
        conn.commit()
        return {"success": True, "message": "Article deleted"}
    except HTTPException:
        raise
    except Exception as e:
        if conn:
            conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            release_conn(conn)


@router.post("/admin/articles/{article_id}/publish", tags=["Admin", "Articles"])
async def admin_publish_article(
    article_id: int,
    current_user: dict = Depends(get_current_user_from_bearer),
):
    """Publish an article (admin only)."""
    _ensure_admin(current_user)
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        now = datetime.now(timezone.utc)
        cur.execute(
            """
            UPDATE content.articles
            SET status = 'published', published_at = COALESCE(published_at, %s),
                updated_at = %s, updated_by = %s
            WHERE article_id = %s
            RETURNING *
            """,
            (now, now, current_user.get("user_id"), article_id),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Article not found")
        conn.commit()
        return _row_to_response(row, include_body=True)
    except HTTPException:
        raise
    except Exception as e:
        if conn:
            conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            release_conn(conn)


@router.post("/admin/articles/{article_id}/unpublish", tags=["Admin", "Articles"])
async def admin_unpublish_article(
    article_id: int,
    current_user: dict = Depends(get_current_user_from_bearer),
):
    """Unpublish an article back to draft (admin only)."""
    _ensure_admin(current_user)
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        now = datetime.now(timezone.utc)
        cur.execute(
            """
            UPDATE content.articles
            SET status = 'draft', updated_at = %s, updated_by = %s
            WHERE article_id = %s
            RETURNING *
            """,
            (now, current_user.get("user_id"), article_id),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Article not found")
        conn.commit()
        return _row_to_response(row, include_body=True)
    except HTTPException:
        raise
    except Exception as e:
        if conn:
            conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if conn:
            release_conn(conn)


@router.post("/admin/articles/upload-image", tags=["Admin", "Articles"])
async def admin_upload_image(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user_from_bearer),
):
    """Upload an image for articles (admin only)."""
    _ensure_admin(current_user)

    allowed = {"image/jpeg", "image/png", "image/webp", "image/gif"}
    if file.content_type not in allowed:
        raise HTTPException(status_code=400, detail="Unsupported image type")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    ext = file.filename.rsplit(".", 1)[-1] if "." in (file.filename or "") else "jpg"
    filename = f"{uuid.uuid4().hex}.{ext}"
    filepath = UPLOAD_DIR / filename

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:  # 5MB limit
        raise HTTPException(status_code=400, detail="File too large (max 5MB)")

    with open(filepath, "wb") as f:
        f.write(content)

    return {"url": f"/uploads/blog/{filename}"}


# ---------------------------------------------------------------------------
# Server-rendered HTML endpoints (for SEO crawlers via Nginx proxy)
# ---------------------------------------------------------------------------

def _render_insights_list_html(articles: list, page: int, total: int, per_page: int) -> str:
    """Render the insights listing page as standalone HTML."""
    total_pages = max(1, (total + per_page - 1) // per_page)

    cards_html = ""
    for a in articles:
        pub_date = a.get("published_at", "")[:10] if a.get("published_at") else ""
        cover = a.get("cover_image") or ""
        cover_img = f'<img src="{cover}" alt="{a["title"]}" class="w-full h-48 object-cover">' if cover else '<div class="w-full h-48 bg-gray-800 flex items-center justify-center"><span class="text-gray-500">SafeCapitAI</span></div>'
        cards_html += f"""
        <a href="/insights/{a['slug']}" class="block bg-gray-900 rounded-xl overflow-hidden border border-gray-800 hover:border-cyan-500/50 transition-colors">
            {cover_img}
            <div class="p-5">
                <div class="flex items-center gap-2 mb-2">
                    <span class="text-xs bg-cyan-500/20 text-cyan-400 px-2 py-0.5 rounded">{a.get('category','')}</span>
                    <span class="text-xs text-gray-500">{pub_date}</span>
                </div>
                <h2 class="text-lg font-semibold text-white mb-2">{a['title']}</h2>
                <p class="text-sm text-gray-400 line-clamp-3">{a.get('excerpt','')}</p>
            </div>
        </a>
        """

    # Pagination
    pagination = ""
    if total_pages > 1:
        links = []
        if page > 1:
            links.append(f'<a href="/insights?page={page-1}" class="px-3 py-1 bg-gray-800 rounded text-gray-300 hover:bg-gray-700">&laquo; Prev</a>')
        for p in range(1, total_pages + 1):
            active = "bg-cyan-600 text-white" if p == page else "bg-gray-800 text-gray-300 hover:bg-gray-700"
            links.append(f'<a href="/insights?page={p}" class="px-3 py-1 rounded {active}">{p}</a>')
        if page < total_pages:
            links.append(f'<a href="/insights?page={page+1}" class="px-3 py-1 bg-gray-800 rounded text-gray-300 hover:bg-gray-700">Next &raquo;</a>')
        pagination = f'<nav class="flex justify-center gap-2 mt-10">{"".join(links)}</nav>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SafeCapitAI Insights - Financial Risk Intelligence Blog</title>
    <meta name="description" content="Expert analysis on financial markets, risk management, and AI-driven investment strategies from the SafeCapitAI team.">
    <link rel="canonical" href="{BASE_URL}/insights">
    <meta property="og:type" content="website">
    <meta property="og:title" content="SafeCapitAI Insights">
    <meta property="og:description" content="Expert analysis on financial markets, risk management, and AI-driven investment strategies.">
    <meta property="og:url" content="{BASE_URL}/insights">
    <meta name="twitter:card" content="summary_large_image">
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body {{ background: #07080a; }}
        .line-clamp-3 {{ display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }}
    </style>
</head>
<body class="bg-[#07080a] text-white min-h-screen">
    <header class="border-b border-gray-800 py-4">
        <div class="max-w-6xl mx-auto px-4 flex items-center justify-between">
            <a href="/" class="text-xl font-bold text-cyan-400">SafeCapitAI</a>
            <nav class="flex gap-6 text-sm">
                <a href="/" class="text-gray-400 hover:text-white">Home</a>
                <a href="/insights" class="text-white font-medium">Insights</a>
                <a href="/pricing" class="text-gray-400 hover:text-white">Pricing</a>
                <a href="/contact" class="text-gray-400 hover:text-white">Contact</a>
            </nav>
        </div>
    </header>
    <main class="max-w-6xl mx-auto px-4 py-12">
        <h1 class="text-3xl font-bold mb-2">Insights</h1>
        <p class="text-gray-400 mb-8">Expert analysis on financial markets, risk management, and AI-driven investment strategies.</p>
        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {cards_html}
        </div>
        {pagination}
    </main>
    <footer class="border-t border-gray-800 py-6 mt-12 text-center text-sm text-gray-500">
        &copy; {datetime.now().year} SafeCapitAI. All rights reserved.
    </footer>
</body>
</html>"""


def _render_article_html(article: dict) -> str:
    """Render a single article page as standalone HTML."""
    pub_date = str(article.get("published_at", ""))[:10] if article.get("published_at") else ""
    updated_date = str(article.get("updated_at", ""))[:10] if article.get("updated_at") else pub_date
    title = article["title"]
    meta_title = article.get("meta_title") or title
    description = article.get("meta_desc") or article.get("excerpt") or ""
    cover = article.get("cover_image") or ""
    keywords = ", ".join(article.get("keywords") or [])
    slug = article["slug"]

    cover_img = f'<img src="{cover}" alt="{title}" class="w-full rounded-xl mb-8 max-h-96 object-cover">' if cover else ""

    # JSON-LD structured data
    escaped_desc = description.replace('"', '\\"')
    author_name = article.get('author_name', 'SafeCapitAI')
    json_ld_data = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": title,
        "datePublished": pub_date,
        "dateModified": updated_date,
        "author": {"@type": "Organization", "name": author_name},
        "publisher": {"@type": "Organization", "name": "SafeCapitAI", "url": BASE_URL},
        "description": escaped_desc,
        "mainEntityOfPage": f"{BASE_URL}/insights/{slug}",
    }
    if cover:
        json_ld_data["image"] = cover
    json_ld = _json.dumps(json_ld_data, indent=2)

    return f"""<!DOCTYPE html>
<html lang="{article.get('language', 'en')}">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{meta_title} | SafeCapitAI Insights</title>
    <meta name="description" content="{description}">
    {"<meta name='keywords' content='" + keywords + "'>" if keywords else ""}
    <link rel="canonical" href="{BASE_URL}/insights/{slug}">
    <meta property="og:type" content="article">
    <meta property="og:title" content="{meta_title}">
    <meta property="og:description" content="{description}">
    <meta property="og:url" content="{BASE_URL}/insights/{slug}">
    {"<meta property='og:image' content='" + cover + "'>" if cover else ""}
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{meta_title}">
    <meta name="twitter:description" content="{description}">
    <script type="application/ld+json">{json_ld}</script>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body {{ background: #07080a; }}
        .article-body h2 {{ font-size: 1.5rem; font-weight: 700; margin-top: 2rem; margin-bottom: 0.75rem; color: #e5e7eb; }}
        .article-body h3 {{ font-size: 1.25rem; font-weight: 600; margin-top: 1.5rem; margin-bottom: 0.5rem; color: #d1d5db; }}
        .article-body p {{ margin-bottom: 1rem; line-height: 1.75; color: #9ca3af; }}
        .article-body ul, .article-body ol {{ margin-bottom: 1rem; padding-left: 1.5rem; color: #9ca3af; }}
        .article-body li {{ margin-bottom: 0.25rem; }}
        .article-body a {{ color: #22d3ee; text-decoration: underline; }}
        .article-body blockquote {{ border-left: 3px solid #22d3ee; padding-left: 1rem; margin: 1.5rem 0; color: #6b7280; font-style: italic; }}
        .article-body img {{ max-width: 100%; border-radius: 0.5rem; margin: 1.5rem 0; }}
    </style>
</head>
<body class="bg-[#07080a] text-white min-h-screen">
    <header class="border-b border-gray-800 py-4">
        <div class="max-w-4xl mx-auto px-4 flex items-center justify-between">
            <a href="/" class="text-xl font-bold text-cyan-400">SafeCapitAI</a>
            <nav class="flex gap-6 text-sm">
                <a href="/" class="text-gray-400 hover:text-white">Home</a>
                <a href="/insights" class="text-gray-400 hover:text-white">Insights</a>
                <a href="/pricing" class="text-gray-400 hover:text-white">Pricing</a>
                <a href="/contact" class="text-gray-400 hover:text-white">Contact</a>
            </nav>
        </div>
    </header>
    <main class="max-w-4xl mx-auto px-4 py-12">
        <a href="/insights" class="text-cyan-400 text-sm hover:underline mb-6 inline-block">&larr; Back to Insights</a>
        {cover_img}
        <div class="flex items-center gap-3 mb-4 text-sm">
            <span class="bg-cyan-500/20 text-cyan-400 px-2 py-0.5 rounded">{article.get('category','')}</span>
            <span class="text-gray-500">{pub_date}</span>
            <span class="text-gray-500">by {article.get('author_name', 'SafeCapitAI Team')}</span>
        </div>
        <h1 class="text-3xl md:text-4xl font-bold mb-6">{title}</h1>
        <div class="article-body">
            {article.get('body_html', '')}
        </div>
    </main>
    <footer class="border-t border-gray-800 py-6 mt-12 text-center text-sm text-gray-500">
        &copy; {datetime.now().year} SafeCapitAI. All rights reserved.
    </footer>
</body>
</html>"""


def _render_sitemap_xml(articles: list) -> str:
    """Generate a dynamic sitemap including static pages and articles."""
    static_pages = [
        {"loc": "/", "priority": "1.0", "changefreq": "weekly"},
        {"loc": "/pricing", "priority": "0.9", "changefreq": "monthly"},
        {"loc": "/signup", "priority": "0.8", "changefreq": "monthly"},
        {"loc": "/login", "priority": "0.5", "changefreq": "yearly"},
        {"loc": "/contact", "priority": "0.7", "changefreq": "yearly"},
        {"loc": "/faq", "priority": "0.8", "changefreq": "monthly"},
        {"loc": "/userguide", "priority": "0.7", "changefreq": "monthly"},
        {"loc": "/legal", "priority": "0.4", "changefreq": "yearly"},
        {"loc": "/privacy-policy", "priority": "0.4", "changefreq": "yearly"},
        {"loc": "/insights", "priority": "0.9", "changefreq": "daily"},
    ]

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = ""
    for p in static_pages:
        urls += f"""  <url>
    <loc>{BASE_URL}{p['loc']}</loc>
    <lastmod>{today}</lastmod>
    <changefreq>{p['changefreq']}</changefreq>
    <priority>{p['priority']}</priority>
  </url>\n"""

    for a in articles:
        lastmod = str(a.get("updated_at", a.get("published_at", "")))[:10]
        urls += f"""  <url>
    <loc>{BASE_URL}/insights/{a['slug']}</loc>
    <lastmod>{lastmod}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.7</priority>
  </url>\n"""

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{urls}</urlset>"""


# ---------------------------------------------------------------------------
# Render endpoints (proxied by Nginx for SEO)
# ---------------------------------------------------------------------------

@router.get("/render/insights", response_class=HTMLResponse, include_in_schema=False)
async def render_insights_list(page: int = Query(1, ge=1)):
    """Server-rendered insights listing page for SEO crawlers."""
    per_page = 12
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        cur.execute("SELECT COUNT(*) AS total FROM content.articles WHERE status = 'published'")
        total = cur.fetchone()["total"]

        offset = (page - 1) * per_page
        cur.execute(
            """
            SELECT * FROM content.articles
            WHERE status = 'published'
            ORDER BY published_at DESC
            LIMIT %s OFFSET %s
            """,
            (per_page, offset),
        )
        rows = cur.fetchall()
        html = _render_insights_list_html(rows, page, total, per_page)
        return HTMLResponse(content=html)
    finally:
        if conn:
            release_conn(conn)


@router.get("/render/insights/{slug}", response_class=HTMLResponse, include_in_schema=False)
async def render_insights_article(slug: str):
    """Server-rendered article page for SEO crawlers."""
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            "SELECT * FROM content.articles WHERE slug = %s AND status = 'published'",
            (slug,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Article not found")
        html = _render_article_html(dict(row))
        return HTMLResponse(content=html)
    finally:
        if conn:
            release_conn(conn)


@router.get("/render/sitemap.xml", include_in_schema=False)
async def render_sitemap():
    """Dynamic sitemap.xml including all published articles."""
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            "SELECT slug, published_at, updated_at FROM content.articles WHERE status = 'published' ORDER BY published_at DESC"
        )
        rows = cur.fetchall()
        xml = _render_sitemap_xml(rows)
        return Response(content=xml, media_type="application/xml")
    finally:
        if conn:
            release_conn(conn)
