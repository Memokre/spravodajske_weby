from typing import Dict, Any, List, Tuple
from datetime import datetime
from .core import init_db, get_connection, get_root_domain

# --- SCRAPER & ORCHESTRATOR SUPPORT FUNCTIONS ---

def save_article(article_data: Dict[str, Any]) -> bool:
    init_db()
    
    title = (article_data.get('title') or "").strip()
    body = (article_data.get('full_content') or article_data.get('body') or "").strip()
    
    # VALIDATION: Reject incomplete or junk data
    if len(title) <= 20 or title.upper() == "N/A":
        return False
    if len(body) < 200:
        return False
        
    conn = get_connection()
    c = conn.cursor()
    try:
        domain = get_root_domain(article_data['url'])
        scraped_at = str(article_data.get('scraped_at') or "").strip()
        if not scraped_at:
            scraped_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        raw_date = str(article_data.get('date') or article_data.get('date_published') or "").strip()
        if not raw_date or raw_date.lower() in ("n/a", "?", "nan", "none", "null", "unknown"):
            date_pub = scraped_at
        else:
            from Addons.Czech_journals.utils.corpus import parse_date_value
            dt_pub = parse_date_value(raw_date)
            date_pub = dt_pub.strftime("%Y-%m-%d %H:%M:%S") if dt_pub is not None else scraped_at
        has_tags = 'tagged_content' in article_data
        
        if has_tags:
            c.execute('''
                INSERT INTO articles (url, domain, title, date_published, scraped_at, author, source, full_content, tagged_content)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    domain = excluded.domain,
                    title = excluded.title,
                    date_published = excluded.date_published,
                    scraped_at = excluded.scraped_at,
                    author = excluded.author,
                    source = excluded.source,
                    full_content = excluded.full_content,
                    tagged_content = excluded.tagged_content
            ''', (
                article_data['url'], domain, title,
                date_pub, scraped_at,
                article_data.get('author'), domain, body,
                article_data['tagged_content']
            ))
        else:
            c.execute('''
                INSERT INTO articles (url, domain, title, date_published, scraped_at, author, source, full_content)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    domain = excluded.domain,
                    title = excluded.title,
                    date_published = excluded.date_published,
                    scraped_at = excluded.scraped_at,
                    author = excluded.author,
                    source = excluded.source,
                    full_content = excluded.full_content
            ''', (
                article_data['url'], domain, title,
                date_pub, scraped_at,
                article_data.get('author'), domain, body
            ))
        conn.commit()
        return True
    finally:
        conn.close()

def update_article_tags(url: str, tagged_content: str, mode: str = "fast") -> bool:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            """
            INSERT OR REPLACE INTO model_cache (url, task_type, model_hash, outputs, last_accessed)
            VALUES (?, 'STANZA', ?, ?, CURRENT_TIMESTAMP)
            """,
            (url, mode, tagged_content),
        )
        conn.commit()
        return c.rowcount > 0
    except Exception:
        return False
    finally:
        conn.close()


def update_article_tags_batch(records: List[Tuple[str, str]], mode: str = "fast") -> bool:
    if not records:
        return True
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        rows = [(url, mode, tags_json) for tags_json, url in records if url and tags_json]
        if rows:
            c.executemany(
                """
                INSERT OR REPLACE INTO model_cache (url, task_type, model_hash, outputs, last_accessed)
                VALUES (?, 'STANZA', ?, ?, CURRENT_TIMESTAMP)
                """,
                rows,
            )
            conn.commit()
        return True
    finally:
        conn.close()


def filter_new_urls(urls: List[str]) -> List[str]:
    if not urls: return []
    unique_candidates = list(set(urls))
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        existing_urls = set()
        for start in range(0, len(unique_candidates), 500):
            chunk = unique_candidates[start:start + 500]
            placeholders = ','.join(['?'] * len(chunk))
            query = f"SELECT url FROM articles WHERE url IN ({placeholders})"
            c.execute(query, chunk)
            existing_urls.update(row[0] for row in c.fetchall())
        return [u for u in unique_candidates if u not in existing_urls]
    finally:
        conn.close()

def classify_urls(urls: List[str]) -> Tuple[List[Dict[str, Any]], List[str]]:
    if not urls: return [], []
    unique_candidates = list(set(urls))
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        found_articles = []
        for start in range(0, len(unique_candidates), 500):
            chunk = unique_candidates[start:start + 500]
            placeholders = ','.join(['?'] * len(chunk))
            query = f"SELECT * FROM articles WHERE url IN ({placeholders})"
            c.execute(query, chunk)
            found_articles.extend(dict(row) for row in c.fetchall())
        found_urls = {a['url'] for a in found_articles}
        missing_urls = [u for u in unique_candidates if u not in found_urls]
        return found_articles, missing_urls
    finally:
        conn.close()

# --- DB TAB & UI SUPPORT FUNCTIONS ---

def get_domain_counts_filtered(start_date: datetime = None, end_date: datetime = None) -> Dict[str, int]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date)
    try:
        c.execute(f"SELECT domain, COUNT(*) FROM articles {where_sql} GROUP BY domain", params)
        return {row[0]: row[1] for row in c.fetchall() if row[0]}
    except: return {}
    finally: conn.close()

_STANZA_EXISTS_SQL = "EXISTS (SELECT 1 FROM model_cache mc WHERE mc.url = articles.url AND mc.task_type = 'STANZA')"


def get_domain_breakdown_filtered(start_date: datetime = None, end_date: datetime = None) -> List[Dict[str, Any]]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date)
    try:
        c.execute(f"""
            SELECT domain,
                   COUNT(*) as total_count,
                   SUM(CASE WHEN {_STANZA_EXISTS_SQL} THEN 1 ELSE 0 END) as cached_count
            FROM articles
            {where_sql}
            GROUP BY domain
            ORDER BY domain ASC
        """, params)
        result = []
        for row in c.fetchall():
            if row["domain"]:
                result.append({
                    "domain": row["domain"],
                    "count": row["total_count"],
                    "cached_count": row["cached_count"] or 0
                })
        return result
    except: return []
    finally: conn.close()

def _fold_author_key(name: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", str(name or "").strip())
    stripped = "".join(ch for ch in s if not unicodedata.combining(ch))
    return " ".join(stripped.lower().split())


def _author_variants(name: str) -> List[str]:
    import unicodedata
    s = " ".join(str(name or "").strip().split())
    if not s:
        return []
    folded = "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))
    return [s] if folded == s else [s, folded]


def get_author_breakdown_filtered(start_date: datetime = None, end_date: datetime = None, domains: List[str] = None) -> List[Dict[str, Any]]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date, domains=domains)
    try:
        c.execute(f"""
            SELECT COALESCE(NULLIF(TRIM(author), ''), 'Neznámý') as author,
                   COUNT(*) as total_count,
                   SUM(CASE WHEN {_STANZA_EXISTS_SQL} THEN 1 ELSE 0 END) as cached_count
            FROM articles
            {where_sql}
            GROUP BY COALESCE(NULLIF(TRIM(author), ''), 'Neznámý')
        """, params)
        agg = {}
        for row in c.fetchall():
            raw_auth = row["author"]
            if not raw_auth:
                continue
            tot = int(row["total_count"] or 0)
            cached = int(row["cached_count"] or 0)
            parts = [p.strip() for p in str(raw_auth).split(",") if p.strip()]
            seen_in_row = set()
            for p in parts:
                key = _fold_author_key(p)
                if not key or key in seen_in_row:
                    continue
                seen_in_row.add(key)
                if key not in agg:
                    agg[key] = {"author": p, "count": 0, "cached_count": 0}
                else:
                    cur = agg[key]["author"]
                    if sum(ord(ch) > 127 for ch in p) > sum(ord(ch) > 127 for ch in cur):
                        agg[key]["author"] = p
                agg[key]["count"] += tot
                agg[key]["cached_count"] += cached
        return sorted(agg.values(), key=lambda x: (-x["count"], x["author"].lower()))
    except Exception:
        return []
    finally:
        conn.close()


_EFFECTIVE_DATE_EXPR = "COALESCE(NULLIF(TRIM(date_published), ''), scraped_at)"


def _build_query_parts(start_date=None, end_date=None, sources=None, domain=None, domains=None, authors=None, allow_coauthors=True, cache_filter=2):
    where_clauses = []
    params = []
    if start_date:
        where_clauses.append(f"{_EFFECTIVE_DATE_EXPR} >= ?")
        params.append(start_date.strftime("%Y-%m-%d"))
    if end_date:
        where_clauses.append(f"{_EFFECTIVE_DATE_EXPR} <= ?")
        params.append(end_date.strftime("%Y-%m-%d") + "T23:59:59")
    if sources:
        # Compatibility: treat sources as domains
        placeholders = ','.join(['?'] * len(sources))
        where_clauses.append(f"domain IN ({placeholders})")
        params.extend(sources)
    if domain:
        where_clauses.append("domain = ?")
        params.append(domain)
    if domains:
        placeholders = ','.join(['?'] * len(domains))
        where_clauses.append(f"domain IN ({placeholders})")
        params.extend(domains)
    if authors:
        has_unknown = "Neznámý" in authors
        named_authors = [a for a in authors if a != "Neznámý"]
        auth_clauses = []
        if allow_coauthors:
            if named_authors:
                norm_expr = "(',' || REPLACE(REPLACE(COALESCE(author, ''), ', ', ','), ' ,', ',') || ',')"
                for a in named_authors:
                    variants = _author_variants(a)
                    sub = []
                    for v in variants:
                        escaped = v.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                        sub.append(f"{norm_expr} LIKE ? ESCAPE '\\'")
                        params.append(f"%,{escaped},%")
                    auth_clauses.append("(" + " OR ".join(sub) + ")")
        else:
            if named_authors:
                expanded = []
                for a in named_authors:
                    expanded.extend(_author_variants(a))
                placeholders = ','.join(['?'] * len(expanded))
                auth_clauses.append(f"(COALESCE(author, '') NOT LIKE '%,%' AND TRIM(COALESCE(author, '')) IN ({placeholders}))")
                params.extend(expanded)
        if has_unknown:
            auth_clauses.append("(author IS NULL OR TRIM(author) = '' OR TRIM(author) = 'Neznámý')")
        if auth_clauses:
            where_clauses.append("(" + " OR ".join(auth_clauses) + ")")
    if cache_filter == 0:
        where_clauses.append(_STANZA_EXISTS_SQL)
    elif cache_filter == 1:
        where_clauses.append(f"NOT {_STANZA_EXISTS_SQL}")
    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""
    return where_sql, params

def fetch_articles_filtered(start_date=None, end_date=None, sources=None, limit=None, sort_newest=True, domain=None, domains=None, authors=None, allow_coauthors=True, cache_filter=2, limit_mode=0):
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date, sources, domain=domain, domains=domains, authors=authors, allow_coauthors=allow_coauthors, cache_filter=cache_filter)
    order = "DESC" if sort_newest else "ASC"

    if limit:
        if limit_mode == 1:
            query = f"SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY domain ORDER BY {_EFFECTIVE_DATE_EXPR} {order}) as rn FROM articles {where_sql}) WHERE rn <= ? ORDER BY {_EFFECTIVE_DATE_EXPR} {order}"
            params.append(limit)
        elif limit_mode == 2:
            query = f"SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY author ORDER BY {_EFFECTIVE_DATE_EXPR} {order}) as rn FROM articles {where_sql}) WHERE rn <= ? ORDER BY {_EFFECTIVE_DATE_EXPR} {order}"
            params.append(limit)
        else:
            query = f"SELECT * FROM articles {where_sql} ORDER BY {_EFFECTIVE_DATE_EXPR} {order} LIMIT ?"
            params.append(limit)
    else:
        query = f"SELECT * FROM articles {where_sql} ORDER BY {_EFFECTIVE_DATE_EXPR} {order}"
    try:
        c.execute(query, params)
        rows = []
        for row in c.fetchall():
            d = dict(row)
            d.pop("rn", None)
            if not str(d.get("date_published") or "").strip() and d.get("scraped_at"):
                d["date_published"] = d["scraped_at"]
            for k in ("title", "author", "source", "url", "domain", "full_content", "tagged_content"):
                if k in d and d[k] is None:
                    d[k] = ""
            rows.append(d)
        return rows
    except Exception:
        return []
    finally:
        conn.close()

def delete_articles_by_domain(domains: List[str], start_date: datetime = None, end_date: datetime = None):
    """Deletes articles belonging to the specified domains (optionally within a timeframe)."""
    if not domains: return
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date, domains=domains)
    try:
        c.execute(f"DELETE FROM articles {where_sql}", params)
        conn.commit()
    except Exception as e:
        print(f"Delete error: {e}")
    finally:
        conn.close()


def count_tagged_articles_older_than(days: int) -> int:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            "SELECT COUNT(DISTINCT mc.url) FROM model_cache mc "
            "JOIN articles a ON a.url = mc.url "
            "WHERE mc.task_type = 'STANZA' "
            "AND a.scraped_at IS NOT NULL AND a.scraped_at < datetime('now', ?)",
            (f"-{int(days)} days",),
        )
        row = c.fetchone()
        return int(row[0]) if row else 0
    except Exception:
        return 0
    finally:
        conn.close()


def clear_tagged_articles_older_than(days: int) -> int:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            "DELETE FROM model_cache "
            "WHERE task_type = 'STANZA' "
            "AND url IN (SELECT url FROM articles WHERE scraped_at IS NOT NULL AND scraped_at < datetime('now', ?))",
            (f"-{int(days)} days",),
        )
        deleted = c.rowcount
        conn.commit()
        return int(deleted or 0)
    finally:
        conn.close()

def get_database_stats() -> Dict[str, Any]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    stats = {
        "total_articles": 0,
        "cached_articles": 0,
        "cached_words": 0,
        "model_cache_entries": 0,
        "domain_breakdown": []
    }
    try:
        c.execute("SELECT COUNT(*) FROM articles")
        stats["total_articles"] = c.fetchone()[0] or 0

        c.execute("SELECT COUNT(*) FROM stanza_cache")
        stats["cached_words"] = c.fetchone()[0] or 0

        c.execute("SELECT COUNT(*) FROM model_cache")
        stats["model_cache_entries"] = c.fetchone()[0] or 0

        c.execute(f"""
            SELECT domain,
                   COUNT(*) as total_count,
                   SUM(CASE WHEN {_STANZA_EXISTS_SQL} THEN 1 ELSE 0 END) as cached_count
            FROM articles
            WHERE domain IS NOT NULL
            GROUP BY domain
            ORDER BY total_count DESC
        """)
        total_cached = 0
        for row in c.fetchall():
            cached_count = row["cached_count"] or 0
            total_cached += cached_count
            stats["domain_breakdown"].append({
                "domain": row["domain"],
                "total": row["total_count"],
                "cached": cached_count
            })
        stats["cached_articles"] = total_cached
    except Exception as e:
        print(f"Stats query error: {e}")
    finally:
        conn.close()
    return stats

