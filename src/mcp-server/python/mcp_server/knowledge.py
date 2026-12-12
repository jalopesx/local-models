"""Knowledge base: themes, documents, chunks and search (knowledge database)."""

import hashlib

import psycopg
from psycopg import errors

from .embeddings import to_pgvector


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


DOCUMENT_COLUMNS = "d.id, d.theme_id, t.name, d.file_name, d.content_type, d.size_bytes, d.sha256, d.status, d.error_message, d.uploaded_at, d.uploaded_by, d.processed_at"


def _document(row):
    keys = ("id", "theme_id", "theme", "file_name", "content_type", "size_bytes", "sha256", "status", "error_message", "uploaded_at", "uploaded_by", "processed_at")
    return dict(zip(keys, row))


class KnowledgeStore:

    def __init__(self, pool):
        self._pool = pool

    # --- themes ----------------------------------------------------------------------------------

    def list_themes(self):
        with self._pool.connection() as conn:
            rows = conn.execute("""
                SELECT t.id, t.name, t.description, t.created_at, t.created_by,
                       count(d.id) FILTER (WHERE d.status = 'ready'), count(d.id)
                FROM themes t LEFT JOIN documents d ON d.theme_id = t.id
                GROUP BY t.id ORDER BY t.name""").fetchall()
        return [{"id": r[0], "name": r[1], "description": r[2], "created_at": r[3], "created_by": r[4], "ready_documents": r[5], "documents": r[6]} for r in rows]

    def create_theme(self, name, description, user_name):
        name = (name or "").strip()
        if not name:
            raise ValueError("the theme name is required")
        try:
            with self._pool.connection() as conn:
                row = conn.execute("INSERT INTO themes (name, description, created_by) VALUES (%s, %s, %s) RETURNING id",
                                   (name, (description or "").strip(), user_name)).fetchone()
        except errors.UniqueViolation:
            raise Conflict("a theme with this name already exists")
        return {"id": row[0], "name": name, "description": (description or "").strip()}

    def update_theme(self, theme_id, name, description):
        name = (name or "").strip()
        if not name:
            raise ValueError("the theme name is required")
        try:
            with self._pool.connection() as conn:
                row = conn.execute("UPDATE themes SET name = %s, description = %s WHERE id = %s RETURNING id",
                                   (name, (description or "").strip(), theme_id)).fetchone()
        except errors.UniqueViolation:
            raise Conflict("a theme with this name already exists")
        if row is None:
            raise NotFound("theme not found")
        return {"id": theme_id, "name": name, "description": (description or "").strip()}

    def delete_theme(self, theme_id):
        try:
            with self._pool.connection() as conn:
                row = conn.execute("DELETE FROM themes WHERE id = %s RETURNING id", (theme_id,)).fetchone()
        except errors.ForeignKeyViolation:
            raise Conflict("the theme still has documents: remove them first")
        if row is None:
            raise NotFound("theme not found")

    # --- documents -------------------------------------------------------------------------------

    def add_document(self, theme_id, file_name, content_type, data, user_name):
        sha256 = hashlib.sha256(data).hexdigest()
        try:
            with self._pool.connection() as conn:
                row = conn.execute("""
                    INSERT INTO documents (theme_id, file_name, content_type, size_bytes, sha256, content, uploaded_by)
                    VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                    (theme_id, file_name, content_type, len(data), sha256, data, user_name)).fetchone()
        except errors.UniqueViolation:
            raise Conflict("this document was already uploaded to the theme")
        except errors.ForeignKeyViolation:
            raise NotFound("theme not found")
        return {"id": row[0], "status": "processing", "sha256": sha256}

    def list_documents(self, theme_id=None):
        with self._pool.connection() as conn:
            rows = conn.execute("SELECT " + DOCUMENT_COLUMNS + " FROM documents d JOIN themes t ON t.id = d.theme_id"
                                " WHERE %(theme)s::bigint IS NULL OR d.theme_id = %(theme)s ORDER BY d.uploaded_at DESC, d.id DESC",
                                {"theme": theme_id}).fetchall()
        return [_document(r) for r in rows]

    def get_document(self, document_id):
        with self._pool.connection() as conn:
            row = conn.execute("SELECT " + DOCUMENT_COLUMNS + ", (SELECT count(*) FROM chunks c WHERE c.document_id = d.id)"
                               " FROM documents d JOIN themes t ON t.id = d.theme_id WHERE d.id = %s", (document_id,)).fetchone()
        if row is None:
            raise NotFound("document not found")
        document = _document(row[:-1])
        document["chunks"] = row[-1]
        return document

    def delete_document(self, document_id):
        """Removes the document and its chunks. A document being processed holds a row lock: refused."""
        try:
            with self._pool.connection() as conn:
                with conn.transaction():
                    conn.execute("SET LOCAL lock_timeout = '2s'")
                    row = conn.execute("DELETE FROM documents WHERE id = %s RETURNING id", (document_id,)).fetchone()
        except errors.LockNotAvailable:
            raise Conflict("the document is being processed: try again when its status is ready or error")
        if row is None:
            raise NotFound("document not found")

    # --- search ----------------------------------------------------------------------------------

    def theme_names(self):
        with self._pool.connection() as conn:
            return [r[0] for r in conn.execute("SELECT name FROM themes ORDER BY name")]

    def search(self, query_vector, themes, top_k):
        """Most similar chunks of ready documents, optionally only in the given themes (by name)."""
        vector = to_pgvector(query_vector)
        with self._pool.connection() as conn:
            with conn.transaction():
                # Filtered HNSW search: keep scanning the index until enough rows pass the filter.
                conn.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
                rows = conn.execute("""
                    SELECT c.text, 1 - (c.embedding <=> %(v)s::vector) AS score, d.id, d.file_name, t.name, c.page, c.section
                    FROM chunks c JOIN documents d ON d.id = c.document_id JOIN themes t ON t.id = d.theme_id
                    WHERE d.status = 'ready' AND (%(themes)s::text[] IS NULL OR t.name = ANY(%(themes)s))
                    ORDER BY c.embedding <=> %(v)s::vector LIMIT %(k)s""",
                    {"v": vector, "themes": themes, "k": top_k}).fetchall()
        return [{"text": r[0], "score": round(float(r[1]), 4), "document_id": r[2], "document": r[3], "theme": r[4], "page": r[5], "section": r[6]} for r in rows]

    # --- ingestion -------------------------------------------------------------------------------

    def process_next(self, handler):
        """Takes the oldest document waiting to be processed (FOR UPDATE SKIP LOCKED) and runs
        handler(document, content) -> chunks with embeddings inside the same transaction. The
        chunks and the status ready are committed together; on failure everything is rolled back
        and the document gets status error. Returns the document id, or None when nothing waits."""
        with self._pool.connection() as conn:
            try:
                with conn.transaction():
                    row = conn.execute("SELECT id, file_name, content_type, content FROM documents WHERE status = 'processing'"
                                       " ORDER BY uploaded_at, id LIMIT 1 FOR UPDATE SKIP LOCKED").fetchone()
                    if row is None:
                        return None
                    document = {"id": row[0], "file_name": row[1], "content_type": row[2]}
                    chunks = handler(document, bytes(row[3]))
                    with conn.cursor() as cur:
                        cur.executemany("INSERT INTO chunks (document_id, chunk_index, text, page, section, token_count, embedding)"
                                        " VALUES (%s, %s, %s, %s, %s, %s, %s::vector)",
                                        [(row[0], c.index, c.text, c.page, c.section, c.token_count, to_pgvector(v)) for c, v in chunks])
                    conn.execute("UPDATE documents SET status = 'ready', error_message = NULL, processed_at = now() WHERE id = %s", (row[0],))
                return row[0]
            except Exception as error:
                if "document" not in locals():
                    raise
                message = str(error) or error.__class__.__name__
                conn.execute("UPDATE documents SET status = 'error', error_message = %s, processed_at = now() WHERE id = %s AND status = 'processing'",
                             (message[:1000], document["id"]))
                conn.commit()
                raise DocumentFailed(document["id"], message) from error

    # --- housekeeping ----------------------------------------------------------------------------

    def delete_audit_records_older_than(self, days):
        with self._pool.connection() as conn:
            with conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(72000002)")
                cur = conn.execute("DELETE FROM mcp_audit_log WHERE \"timestamp\" < now() - make_interval(days => %s)", (days,))
                return cur.rowcount


class DocumentFailed(Exception):
    def __init__(self, document_id, message):
        super().__init__(message)
        self.document_id = document_id
