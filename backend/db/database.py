"""SQLite 数据库层 - 存储帖子元数据和爬取任务状态"""
import aiosqlite
from datetime import datetime
from config import DB_PATH


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS posts (
                post_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT,
                source_url TEXT,
                source_platform TEXT DEFAULT 'nowcoder',
                company TEXT,
                domain TEXT,
                job_level TEXT,
                likes INTEGER DEFAULT 0,
                timestamp TEXT,
                crawled_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS crawl_tasks (
                task_id TEXT PRIMARY KEY,
                company TEXT,
                domain TEXT,
                status TEXT DEFAULT 'pending',
                posts_found INTEGER DEFAULT 0,
                created_at TEXT,
                finished_at TEXT,
                error TEXT
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_posts_company ON posts(company)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_posts_platform ON posts(source_platform)")
        await db.commit()


async def upsert_post(post: dict):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR REPLACE INTO posts
            (post_id, title, content, source_url, source_platform, company, domain,
             job_level, likes, timestamp, crawled_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            post.get("post_id"), post.get("title"), post.get("content"),
            post.get("source_url"), post.get("source_platform", "nowcoder"),
            post.get("company"), post.get("domain_l2") or post.get("domain"),
            post.get("job_level"), post.get("likes", 0),
            post.get("timestamp"), post.get("crawled_at"),
        ))
        await db.commit()


async def get_posts(company=None, domain=None, platform=None,
                    page=1, page_size=20) -> list:
    conditions, params = [], []
    if company:
        conditions.append("company = ?"); params.append(company)
    if domain:
        conditions.append("domain = ?"); params.append(domain)
    if platform:
        conditions.append("source_platform = ?"); params.append(platform)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    offset = (page - 1) * page_size
    params += [page_size, offset]

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            f"SELECT * FROM posts {where} ORDER BY likes DESC, timestamp DESC LIMIT ? OFFSET ?",
            params
        ) as cur:
            rows = await cur.fetchall()
    return [dict(r) for r in rows]


async def get_post_by_id(post_id: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM posts WHERE post_id = ?", (post_id,)) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def get_companies() -> list[str]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT DISTINCT company FROM posts WHERE company IS NOT NULL ORDER BY company"
        ) as cur:
            rows = await cur.fetchall()
    return [r[0] for r in rows]


async def save_task(task_id: str, company: str, domain: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO crawl_tasks (task_id, company, domain, status, created_at)
            VALUES (?, ?, ?, 'pending', ?)
        """, (task_id, company, domain, datetime.now().isoformat()))
        await db.commit()


async def update_task(task_id: str, status: str,
                      posts_found: int = 0, error: str = None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            UPDATE crawl_tasks
            SET status = ?, posts_found = ?,
                finished_at = ?, error = ?
            WHERE task_id = ?
        """, (status, posts_found,
              datetime.now().isoformat() if status in ("done", "failed") else None,
              error, task_id))
        await db.commit()


async def get_task(task_id: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM crawl_tasks WHERE task_id = ?", (task_id,)
        ) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None
