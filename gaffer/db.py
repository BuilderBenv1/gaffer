"""Job hours. Uses Postgres when DATABASE_URL is set (needs psycopg), else SQLite in memory."""
import os, sqlite3

TESTS = ("heldout", "final", "hard", "desk")

SCHEMA = """CREATE TABLE IF NOT EXISTS jobs (
 id TEXT PRIMARY KEY, job_date TEXT NOT NULL, type TEXT NOT NULL, size DOUBLE PRECISION NOT NULL,
 enquiry TEXT NOT NULL, quoted_hours DOUBLE PRECISION NOT NULL, actual_hours DOUBLE PRECISION)"""


class Jobs:
    def __init__(self, rows=(), url=None):
        url = os.environ.get("DATABASE_URL") if url is None else url
        if url:
            import psycopg
            self.c, self.p = psycopg.connect(url, autocommit=True), "%s"
        else:
            self.c, self.p = sqlite3.connect(":memory:"), "?"
        self.c.execute(SCHEMA)
        if rows: self.add(*rows)

    def q(self, sql, args=()):
        return self.c.execute(sql.replace("?", self.p), args).fetchall()

    def add(self, *rows):
        self.c.cursor().executemany("INSERT INTO jobs VALUES (?,?,?,?,?,?,?) ON CONFLICT (id) DO NOTHING".replace("?", self.p),
            [(r["id"], r["date"], r["type"], r["size"], r["enquiry"], r["quoted_hours"], r["actual_hours"]) for r in rows])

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


def same_answers(url):
    """Load all ten years of job hours into Postgres and check every lookup the tests make matches SQLite."""
    from . import dataset
    jobs = dataset.build_decade()[0]
    pg, lite = Jobs(jobs, url), Jobs(jobs, "")
    n = pg.q("SELECT COUNT(*) FROM jobs")[0][0]
    if n != len(jobs): raise RuntimeError(f"Postgres holds {n} jobs, expected {len(jobs)}. Use an empty database.")
    checked = 0
    for test in TESTS:
        for t in dataset.load(test)[2]:
            if pg.similar(t["type"], t["size"]) != lite.similar(t["type"], t["size"]): raise RuntimeError(f"{t['id']} differs")
            checked += 1
    ids = [j["id"] for j in jobs]
    if pg.by_ids(ids) != lite.by_ids(ids): raise RuntimeError("job records differ")
    return dict(jobs=n, lookups=checked, server=pg.q("SELECT version()")[0][0])


def tidy(address, password="", user=""):
    """Turn the address a provider shows into one psycopg accepts. Placeholders like <password> are filled in or dropped."""
    from urllib.parse import parse_qsl, quote, unquote, urlsplit
    if "://" not in address: address = "postgresql://" + address
    u = urlsplit(address.strip().strip("'\""))
    held = lambda v: "" if not v or "<" in unquote(v) or "[" in unquote(v) else unquote(v)
    user, password = user or held(u.username), password or held(u.password)
    q = dict(parse_qsl(u.query)); cert = q.get("sslrootcert", "")
    local = u.hostname in ("localhost", "127.0.0.1")
    ssl = f"sslmode=verify-full&sslrootcert={quote(cert)}" if cert and os.path.isfile(cert) else "sslmode=prefer" if local else "sslmode=require"
    return f"postgresql://{quote(user, safe='')}:{quote(password, safe='')}@{u.hostname}:{u.port or 5433}/{u.path.lstrip('/') or 'yugabyte'}?{ssl}&connect_timeout=20"
