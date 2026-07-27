import re

import psycopg2
from psycopg2.extras import RealDictCursor

from config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER


def _get_connection():
    """Create a PostgreSQL connection using env-driven settings."""
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
    )


def _pg_extension_available(cursor, extension_name: str) -> bool:
    """Check whether a PostgreSQL extension is installed in the current DB."""
    cursor.execute(
        """
        SELECT EXISTS(
            SELECT 1
            FROM pg_extension
            WHERE extname = %s
        );
        """,
        (extension_name,),
    )
    row = cursor.fetchone()
    if not row:
        return False
    if isinstance(row, dict):
        return bool(row.get("exists"))
    return bool(row[0])


def _column_exists(cursor, table_name: str, column_name: str) -> bool:
    """Check whether a given column exists in the public schema table."""
    cursor.execute(
        """
        SELECT EXISTS(
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = %s
              AND column_name = %s
        );
        """,
        (table_name, column_name),
    )
    row = cursor.fetchone()
    if not row:
        return False
    if isinstance(row, dict):
        return bool(row.get("exists"))
    return bool(row[0])


def _extract_ci_candidates(query_text: str) -> list[str]:
    """Extract likely CI-like tokens such as postgres-primary-01 from text."""
    text = (query_text or "").lower()
    if not text:
        return []

    # CI-like pattern: hyphenated technical names with at least one digit.
    raw_matches = re.findall(r"\b[a-z][a-z0-9]*(?:-[a-z0-9]+){1,6}\b", text)
    candidates: list[str] = []
    seen = set()

    for token in raw_matches:
        if not any(ch.isdigit() for ch in token):
            continue
        if token in seen:
            continue
        seen.add(token)
        candidates.append(token)

    return candidates


def _extract_search_tokens(query_text: str, max_terms: int = 12) -> list[str]:
    """Extract normalized search tokens for tolerant matching and ranking."""
    text = (query_text or "").lower()
    if not text:
        return []

    raw_tokens = re.findall(r"[a-z0-9][a-z0-9\-]{1,}", text)
    stop_words = {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "into",
        "after",
        "before",
        "over",
        "under",
        "prod",
        "production",
        "staging",
        "incident",
        "service",
    }

    tokens: list[str] = []
    seen = set()

    for token in raw_tokens:
        if token in stop_words:
            continue

        candidates = [token]
        if "-" in token:
            candidates.extend(part for part in token.split("-") if part)

        for candidate in candidates:
            if len(candidate) < 3:
                continue
            if candidate in stop_words:
                continue
            if candidate in seen:
                continue
            seen.add(candidate)
            tokens.append(candidate)
            if len(tokens) >= max_terms:
                return tokens

    return tokens


def fetch_resolution_steps(error_keyword: str) -> str:
    """Fetch matching playbook steps from a local PostgreSQL database.

    This is a simple helper tool for the agent. If the database is unavailable,
    it returns a friendly message instead of crashing the whole app.
    """
    try:
        connection = _get_connection()
        cursor = connection.cursor()

        query = """
            SELECT resolution_steps
            FROM error_playbooks
            WHERE LOWER(error_keyword) = LOWER(%s)
            LIMIT 1;
        """
        cursor.execute(query, (error_keyword,))
        row = cursor.fetchone()

        if row and row[0]:
            result = row[0]
        else:
            result = "No matching playbook found in the local database."

        cursor.close()
        connection.close()
        return result

    except Exception as exc:
        return f"Database lookup failed: {exc}"


def fetch_similar_incidents(query_text: str, limit: int = 5) -> list[dict]:
    """Return top similar incidents using lightweight text matching.

    This intentionally keeps retrieval simple for PoC purposes and does not
    assume pgvector columns are already present.
    """
    if not (query_text or "").strip():
        return []

    try:
        connection = _get_connection()
        cursor = connection.cursor(cursor_factory=RealDictCursor)

        has_pg_trgm = _pg_extension_available(cursor, "pg_trgm")

        if has_pg_trgm:
            sql = """
                SELECT
                    incident_id,
                    COALESCE(title, '') AS title,
                    COALESCE(description, '') AS description,
                    COALESCE(resolution, '') AS resolution,
                    COALESCE(status, 'Unknown') AS status,
                    LEAST(
                        100,
                        GREATEST(
                            1,
                            ROUND(
                                similarity(
                                    LOWER(COALESCE(title, '') || ' ' || COALESCE(description, '')),
                                    LOWER(%s)
                                ) * 100
                            )
                        )
                    )::int AS similarity_percent,
                    similarity(
                        LOWER(COALESCE(title, '') || ' ' || COALESCE(description, '')),
                        LOWER(%s)
                    ) AS raw_score
                FROM incidents
                WHERE COALESCE(title, '') <> '' OR COALESCE(description, '') <> ''
                ORDER BY raw_score DESC
                LIMIT %s;
            """
            cursor.execute(sql, (query_text, query_text, limit))
            rows = cursor.fetchall() or []
            if rows:
                cursor.close()
                connection.close()
                return [dict(row) for row in rows]

        # Fallback 2: full-text ranking with score normalization to 0-100.
        sql = """
            WITH ranked AS (
                SELECT
                    incident_id,
                    COALESCE(title, '') AS title,
                    COALESCE(description, '') AS description,
                    COALESCE(resolution, '') AS resolution,
                    COALESCE(status, 'Unknown') AS status,
                    ts_rank_cd(
                        to_tsvector('english', COALESCE(title, '') || ' ' || COALESCE(description, '')),
                        plainto_tsquery('english', %s)
                    ) AS rank
                FROM incidents
            )
            SELECT
                incident_id,
                title,
                description,
                resolution,
                status,
                LEAST(
                    100,
                    GREATEST(
                        1,
                        ROUND((rank / NULLIF(MAX(rank) OVER (), 0)) * 100)
                    )
                )::int AS similarity_percent,
                rank AS raw_score
            FROM ranked
            WHERE rank > 0
            ORDER BY rank DESC
            LIMIT %s;
        """
        cursor.execute(sql, (query_text, limit))
        rows = cursor.fetchall() or []
        if rows:
            cursor.close()
            connection.close()
            return [dict(row) for row in rows]

        # Fallback 3: SQL token-overlap score (no extensions required).
        sql = """
            WITH q AS (
                SELECT array_remove(regexp_split_to_array(lower(%s), E'\\W+'), '') AS terms
            ),
            scored AS (
                SELECT
                    i.incident_id,
                    COALESCE(i.title, '') AS title,
                    COALESCE(i.description, '') AS description,
                    COALESCE(i.resolution, '') AS resolution,
                    COALESCE(i.status, 'Unknown') AS status,
                    (
                        SELECT COUNT(*)::float
                        FROM unnest(q.terms) t
                        WHERE t <> ''
                          AND POSITION(t IN LOWER(COALESCE(i.title, '') || ' ' || COALESCE(i.description, ''))) > 0
                    ) / GREATEST(1, array_length(q.terms, 1)) AS token_ratio
                FROM incidents i
                CROSS JOIN q
                WHERE COALESCE(i.title, '') <> '' OR COALESCE(i.description, '') <> ''
            )
            SELECT
                incident_id,
                title,
                description,
                resolution,
                status,
                LEAST(100, GREATEST(1, ROUND(token_ratio * 100)))::int AS similarity_percent,
                token_ratio AS raw_score
            FROM scored
            WHERE token_ratio > 0
            ORDER BY token_ratio DESC
            LIMIT %s;
        """
        cursor.execute(sql, (query_text, limit))
        rows = cursor.fetchall() or []

        cursor.close()
        connection.close()
        return [dict(row) for row in rows]
    except Exception:
        return []


def fetch_knowledge_articles(query_text: str, limit: int = 5) -> list[dict]:
    """Return relevant knowledge articles using PostgreSQL full-text search."""
    if not (query_text or "").strip():
        return []

    try:
        connection = _get_connection()
        cursor = connection.cursor(cursor_factory=RealDictCursor)

        has_keywords_column = _column_exists(cursor, "knowledge_articles", "keywords")
        has_pg_trgm = _pg_extension_available(cursor, "pg_trgm")
        token_terms = _extract_search_tokens(query_text)
        or_tsquery = " | ".join(token_terms)

        if has_keywords_column:
            document_expr = (
                "COALESCE(title, '') || ' ' || COALESCE(content, '') || ' ' || COALESCE(keywords, '')"
            )
        else:
            document_expr = "COALESCE(title, '') || ' ' || COALESCE(content, '')"

        sql = f"""
            SELECT
                article_id,
                COALESCE(title, 'Untitled') AS title,
                LEFT(COALESCE(content, ''), 300) AS snippet,
                ts_rank_cd(
                    to_tsvector('english', {document_expr}),
                    plainto_tsquery('english', %s)
                ) AS rank
            FROM knowledge_articles
            WHERE to_tsvector('english', {document_expr}) @@ plainto_tsquery('english', %s)
            ORDER BY rank DESC
            LIMIT %s;
        """
        cursor.execute(sql, (query_text, query_text, limit))
        rows = cursor.fetchall() or []
        if rows:
            cursor.close()
            connection.close()
            return [dict(row) for row in rows]

        # Fallback 1b: OR-style full-text query to improve recall for multi-signal prompts.
        if or_tsquery:
            sql_or = f"""
                SELECT
                    article_id,
                    COALESCE(title, 'Untitled') AS title,
                    LEFT(COALESCE(content, ''), 300) AS snippet,
                    ts_rank_cd(
                        to_tsvector('english', {document_expr}),
                        to_tsquery('english', %s)
                    ) AS rank
                FROM knowledge_articles
                WHERE to_tsvector('english', {document_expr}) @@ to_tsquery('english', %s)
                ORDER BY rank DESC
                LIMIT %s;
            """
            cursor.execute(sql_or, (or_tsquery, or_tsquery, limit))
            rows = cursor.fetchall() or []
            if rows:
                cursor.close()
                connection.close()
                return [dict(row) for row in rows]

        # Fallback 2: token-based lexical ranking across title/content/(optional)keywords.
        if not token_terms:
            token_terms = [query_text.lower()]

        trigram_boost = ""
        trigram_params = []
        if has_pg_trgm:
            trigram_boost = (
                " + (similarity(LOWER(" + document_expr + "), LOWER(%s)) * 2)"
            )
            trigram_params = [query_text]

        if has_keywords_column:
            fallback_sql = f"""
                WITH q AS (
                    SELECT %s::text[] AS terms
                )
                SELECT
                    ka.article_id,
                    COALESCE(ka.title, 'Untitled') AS title,
                    LEFT(COALESCE(ka.content, ''), 300) AS snippet,
                    (
                        SELECT SUM(
                            (CASE WHEN LOWER(COALESCE(ka.title, '')) LIKE '%' || t || '%' THEN 3 ELSE 0 END) +
                            (CASE WHEN LOWER(COALESCE(ka.content, '')) LIKE '%' || t || '%' THEN 2 ELSE 0 END) +
                            (CASE WHEN LOWER(COALESCE(ka.keywords, '')) LIKE '%' || t || '%' THEN 2 ELSE 0 END)
                        )::float
                        FROM unnest(q.terms) AS t
                    ){trigram_boost} AS rank
                FROM knowledge_articles ka
                CROSS JOIN q
                WHERE EXISTS (
                    SELECT 1
                    FROM unnest(q.terms) AS t
                    WHERE LOWER(COALESCE(ka.title, '')) LIKE '%' || t || '%'
                       OR LOWER(COALESCE(ka.content, '')) LIKE '%' || t || '%'
                       OR LOWER(COALESCE(ka.keywords, '')) LIKE '%' || t || '%'
                )
                ORDER BY rank DESC, ka.article_id
                LIMIT %s;
            """
        else:
            fallback_sql = f"""
                WITH q AS (
                    SELECT %s::text[] AS terms
                )
                SELECT
                    ka.article_id,
                    COALESCE(ka.title, 'Untitled') AS title,
                    LEFT(COALESCE(ka.content, ''), 300) AS snippet,
                    (
                        SELECT SUM(
                            (CASE WHEN LOWER(COALESCE(ka.title, '')) LIKE '%' || t || '%' THEN 3 ELSE 0 END) +
                            (CASE WHEN LOWER(COALESCE(ka.content, '')) LIKE '%' || t || '%' THEN 2 ELSE 0 END)
                        )::float
                        FROM unnest(q.terms) AS t
                    ){trigram_boost} AS rank
                FROM knowledge_articles ka
                CROSS JOIN q
                WHERE EXISTS (
                    SELECT 1
                    FROM unnest(q.terms) AS t
                    WHERE LOWER(COALESCE(ka.title, '')) LIKE '%' || t || '%'
                       OR LOWER(COALESCE(ka.content, '')) LIKE '%' || t || '%'
                )
                ORDER BY rank DESC, ka.article_id
                LIMIT %s;
            """

        params = [token_terms] + trigram_params + [limit]
        cursor.execute(fallback_sql, params)
        rows = cursor.fetchall() or []

        cursor.close()
        connection.close()
        return [dict(row) for row in rows]
    except Exception:
        return []


def fetch_cmdb_context(query_text: str, limit: int = 5) -> list[dict]:
    """Return CMDB context rows likely related to the incident query text."""
    if not (query_text or "").strip():
        return []

    try:
        connection = _get_connection()
        cursor = connection.cursor(cursor_factory=RealDictCursor)

        ci_candidates = _extract_ci_candidates(query_text)

        if ci_candidates:
            exact_ci = ci_candidates
            like_ci = [f"%{name}%" for name in ci_candidates]

            sql = """
                SELECT
                    ci_name,
                    service_name,
                    owner,
                    environment
                FROM cmdb_items
                WHERE
                    LOWER(COALESCE(ci_name, '')) = ANY(%s)
                    OR LOWER(COALESCE(ci_name, '')) LIKE ANY(%s)
                    OR LOWER(COALESCE(service_name, '')) LIKE ANY(%s)
                ORDER BY
                    CASE WHEN LOWER(COALESCE(ci_name, '')) = ANY(%s) THEN 0 ELSE 1 END,
                    ci_name
                LIMIT %s;
            """
            cursor.execute(sql, (exact_ci, like_ci, like_ci, exact_ci, limit))
            rows = cursor.fetchall() or []
            if rows:
                cursor.close()
                connection.close()
                return [dict(row) for row in rows]

        sql = """
            SELECT
                ci_name,
                service_name,
                owner,
                environment
            FROM cmdb_items
            WHERE
                COALESCE(ci_name, '') ILIKE %s
                OR COALESCE(service_name, '') ILIKE %s
                OR COALESCE(owner, '') ILIKE %s
                OR COALESCE(environment, '') ILIKE %s
            LIMIT %s;
        """
        search_term = f"%{query_text}%"
        cursor.execute(sql, (search_term, search_term, search_term, search_term, limit))
        rows = cursor.fetchall() or []

        cursor.close()
        connection.close()
        return [dict(row) for row in rows]
    except Exception:
        return []


def fetch_historical_incident(incident_id: str) -> dict:
    """Return one historical incident record by incident_id for PoC mode."""
    try:
        connection = _get_connection()
        cursor = connection.cursor(cursor_factory=RealDictCursor)

        sql = """
            SELECT
                incident_id,
                COALESCE(title, '') AS title,
                COALESCE(description, '') AS description,
                COALESCE(category, '') AS category,
                COALESCE(status, '') AS status,
                COALESCE(resolution, '') AS resolution
            FROM incidents
            WHERE incident_id = %s
            LIMIT 1;
        """
        cursor.execute(sql, (incident_id,))
        row = cursor.fetchone()

        cursor.close()
        connection.close()
        return dict(row) if row else {}
    except Exception:
        return {}
