"""Job hours. Uses Postgres when DATABASE_URL is set (needs psycopg), else SQLite in memory."""
import os, sqlite3

SCHEMA = """CREATE TABLE IF NOT EXISTS jobs (
 id TEXT PRIMARY KEY, job_date TEXT NOT NULL, type TEXT NOT NULL, size REAL NOT NULL,
 enquiry TEXT NOT NULL, quoted_hours REAL NOT NULL, actual_hours REAL)"""


class Jobs:
    def __init__(self, rows=()):
        url = os.environ.get("DATABASE_URL")
        if url:
            import psycopg
            self.c, self.p = psycopg.connect(url, autocommit=True), "%s"
        else:
            self.c, self.p = sqlite3.connect(":memory:"), "?"
        self.c.execute(SCHEMA)
        for r in rows:
            self.add(r)

    def q(self, sql, args=()):
        return self.c.execute(sql.replace("?", self.p), args).fetchall()

    def add(self, r):
        self.c.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?) ON CONFLICT (id) DO NOTHING".replace("?", self.p),
            (r["id"], r["date"], r["type"], r["size"], r["enquiry"], r["quoted_hours"], r["actual_hours"]))

    def similar(self, kind, size, limit=8):
        """The nearest past jobs of the same type, by size."""
        return [dict(zip(("id", "date", "size", "enquiry", "quoted", "actual"), r)) for r in self.q(
            "SELECT id, job_date, size, enquiry, quoted_hours, actual_hours FROM jobs "
            "WHERE type = ? AND actual_hours IS NOT NULL ORDER BY ABS(size - ?), id LIMIT ?", (kind, size, limit))]

    def by_ids(self, ids):
        ids = sorted({i for i in ids if i})
        if not ids: return []
        rows = self.q(f"SELECT id, job_date, size, enquiry, quoted_hours, actual_hours FROM jobs "
                      f"WHERE id IN ({','.join('?' * len(ids))}) ORDER BY id", ids)
        return [dict(zip(("id", "date", "size", "enquiry", "quoted", "actual"), r)) for r in rows]

    def close(self): self.c.close()
    def __del__(self):
        try: self.close()
        except Exception: pass
