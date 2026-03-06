"""OfferClaw FastAPI 主入口"""
import sys, uuid, asyncio
import time
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import aiosqlite

sys.path.insert(0, str(Path(__file__).parent))

from config import CORS_ORIGINS, DB_PATH, MAX_CRAWL_URLS
from db.database import (
    init_db, upsert_post, get_posts, get_post_by_id,
    get_companies, save_task, update_task, get_task,
)
from crawler import crawl_all


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(title="OfferClaw API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000
    print(
        f"[request] method={request.method} path={request.url.path} "
        f"status={response.status_code} duration_ms={duration_ms:.2f}"
    )
    return response


# ─── 模型 ─────────────────────────────────────────────────

class SearchRequest(BaseModel):
    company: str          # 目标公司，如"字节跳动"
    job_title: str        # 职位，如"产品经理"
    direction: str = ""   # 方向，如"AI"，拼上后变"AI产品经理"
    question: str = ""    # 追问，选填
    top_k: int = 10

class CrawlRequest(BaseModel):
    company: str
    job_title: str
    direction: str = ""

class CrawlUrlsRequest(BaseModel):
    """AI 找到 URL 后直接喂给后端，后端负责抓内容+建索引"""
    company: str
    domain: str        # 已合并的岗位标签，如 "AI产品经理"
    urls: list[str]    # 要抓取的 URL 列表（nowcoder / xiaohongshu 等）


def _combined_domain(job_title: str, direction: str) -> str:
    """把方向+职位拼成完整搜索词：AI + 产品经理 → AI产品经理"""
    d = direction.strip()
    j = job_title.strip()
    return f"{d}{j}" if d else j


# ─── 路由 ─────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}


@app.get("/stats")
async def stats():
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM posts") as cur:
            total_posts = (await cur.fetchone())[0]

        async with db.execute(
            "SELECT COUNT(DISTINCT company) FROM posts WHERE company IS NOT NULL AND company != ''"
        ) as cur:
            total_companies = (await cur.fetchone())[0]

        async with db.execute(
            "SELECT COUNT(DISTINCT domain) FROM posts WHERE domain IS NOT NULL AND domain != ''"
        ) as cur:
            total_domains = (await cur.fetchone())[0]

        async with db.execute(
            "SELECT MAX(finished_at) FROM crawl_tasks WHERE status = 'done'"
        ) as cur:
            last_crawl_time = (await cur.fetchone())[0]

    return {
        "total_posts": total_posts,
        "total_companies": total_companies,
        "total_domains": total_domains,
        "last_crawl_time": last_crawl_time,
    }


@app.get("/companies")
async def companies_list():
    items = await get_companies()
    if not items:
        items = ["字节跳动", "阿里巴巴", "腾讯", "美团", "华为", "百度", "京东"]
    return {"companies": items}


@app.post("/search")
async def search(req: SearchRequest):
    """
    RAG 搜索。返回：
      answer        LLM 生成的真题解析
      sources       引用来源列表
      total_chunks  命中题目数
      data_quality  "rich" | "sparse" | "empty"
                    - rich:   数据充足，直接用
                    - sparse: 数据偏少（< 5），建议补充爬取
                    - empty:  无数据，需要爬取
    """
    domain = _combined_domain(req.job_title, req.direction)
    question = req.question.strip() or f"{req.company} {domain} 最近面试真题有哪些？"

    try:
        from rag.query import query as rag_query
        answer, top_chunks = rag_query(
            company=req.company,
            domain_l2=domain,
            user_question=question,
        )
    except Exception as e:
        err = str(e)
        if "does not exist" in err or "Collection" in err or err.startswith("NO_DATA:"):
            return {
                "answer": "",
                "sources": [],
                "total_chunks": 0,
                "data_quality": "empty",
                "domain": domain,
            }
        raise HTTPException(status_code=500, detail=err)

    # 按 post_id 聚合来源
    seen: dict = {}
    for chunk in top_chunks:
        pid = chunk.get("post_id", "")
        if pid not in seen:
            seen[pid] = {
                "post_id":            pid,
                "title":              chunk.get("question", "")[:60],
                "source_url":         chunk.get("source_url", ""),
                "timestamp":          chunk.get("timestamp", ""),
                "likes":              chunk.get("likes", 0),
                "platform":           "xiaohongshu" if "xiaohongshu" in chunk.get("source_url", "") else "nowcoder",
                "relevant_questions": [],
            }
        if len(seen[pid]["relevant_questions"]) < 3:
            seen[pid]["relevant_questions"].append(chunk.get("question", ""))

    n = len(top_chunks)
    quality = "rich" if n >= 8 else ("sparse" if n >= 1 else "empty")

    return {
        "answer":       answer,
        "sources":      list(seen.values()),
        "total_chunks": n,
        "data_quality": quality,   # 前端据此决定是否补充爬取
        "domain":       domain,
    }


@app.get("/posts")
async def list_posts(
    company:   str | None = Query(None),
    domain:    str | None = Query(None),
    platform:  str | None = Query(None),
    page:      int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    posts = await get_posts(company=company, domain=domain,
                            platform=platform, page=page, page_size=page_size)
    return {"posts": posts, "page": page, "page_size": page_size, "count": len(posts)}


@app.get("/posts/{post_id}")
async def post_detail(post_id: str):
    post = await get_post_by_id(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="帖子不存在")
    return post


@app.post("/crawl")
async def start_crawl(req: CrawlRequest):
    """异步触发爬取，立即返回 task_id"""
    domain = _combined_domain(req.job_title, req.direction)
    task_id = str(uuid.uuid4())[:8]
    await save_task(task_id, req.company, domain)
    asyncio.create_task(_run_crawl(task_id, req.company, domain))
    return {"task_id": task_id, "status": "started",
            "message": f"开始爬取「{req.company} · {domain}」"}


@app.get("/crawl/{task_id}")
async def crawl_status(task_id: str):
    task = await get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


@app.post("/crawl-urls")
async def crawl_with_urls(req: CrawlUrlsRequest):
    """
    AI 已找到 URL 列表，直接抓取内容 + 建索引。
    同步执行，返回实际成功的帖子数。
    """
    from crawler.nowcoder import fetch_post
    import asyncio, hashlib

    loop = asyncio.get_event_loop()

    def _fetch_all():
        posts = []
        for url in req.urls[:MAX_CRAWL_URLS]:
            post = fetch_post(url)
            if post:
                post.update({
                    "company": req.company,
                    "domain_l1": "通用",
                    "domain_l2": req.domain,
                    "job_level": "校招",
                })
                posts.append(post)
        return posts

    posts = await loop.run_in_executor(None, _fetch_all)

    # 存 SQLite
    for p in posts:
        p["domain"] = req.domain
        await upsert_post(p)

    # 建索引
    if posts:
        from rag.indexer import index_posts
        await loop.run_in_executor(None, index_posts, posts)

    return {
        "indexed": len(posts),
        "total_urls": len(req.urls),
        "company": req.company,
        "domain": req.domain,
    }


# ─── 后台爬取 ──────────────────────────────────────────────

async def _run_crawl(task_id: str, company: str, domain: str):
    await update_task(task_id, "running")
    try:
        loop = asyncio.get_event_loop()
        posts = await loop.run_in_executor(None, crawl_all, company, domain)
        for post in posts:
            post["domain"] = domain
            await upsert_post(post)
        from rag.indexer import index_posts
        await loop.run_in_executor(None, index_posts, posts)
        await update_task(task_id, "done", posts_found=len(posts))
        print(f"✅ 任务 {task_id} 完成，{len(posts)} 篇")
    except Exception as e:
        await update_task(task_id, "failed", error=str(e))
        print(f"❌ 任务 {task_id} 失败: {e}")
