"""小红书爬虫 - 通过本地 xiaohongshu-mcp 服务抓取面经"""
import subprocess, json, hashlib, os
from datetime import datetime

XHS_CLIENT = os.path.expanduser(
    "~/.openclaw/workspace/skills/xiaohongshu-mcp/scripts/xhs_client.py"
)
INTERVIEW_KEYWORDS = ["面经", "面试", "OC", "一面", "二面", "秋招", "春招", "校招", "offer"]


def is_mcp_available() -> bool:
    try:
        r = subprocess.run(
            ["python3", XHS_CLIENT, "status"],
            capture_output=True, text=True, timeout=5
        )
        return r.returncode == 0
    except Exception:
        return False


def search_xhs(company: str, domain: str, num: int = 15) -> list[dict]:
    """搜索小红书面经，返回与 nowcoder.py 相同格式"""
    if not is_mcp_available():
        print("⚠️  小红书 MCP 不可用，跳过")
        return []

    keyword = f"{company} {domain} 面经"
    try:
        r = subprocess.run(
            ["python3", XHS_CLIENT, "search", "--keyword", keyword],
            capture_output=True, text=True, timeout=30
        )
        if r.returncode != 0:
            print(f"⚠️  小红书搜索失败: {r.stderr[:200]}")
            return []
        data = json.loads(r.stdout)
        # xhs_client 返回格式可能是 list 或 {"notes": list}
        items = data if isinstance(data, list) else data.get("notes", data.get("items", []))
    except Exception as e:
        print(f"⚠️  小红书解析失败: {e}")
        return []

    posts = []
    for item in items[:num]:
        title = item.get("title", item.get("name", ""))
        desc = item.get("desc", item.get("content", ""))
        content = f"{title}\n{desc}"
        if not any(kw in content for kw in INTERVIEW_KEYWORDS):
            continue
        note_id = str(item.get("id", item.get("note_id", "")))
        if not note_id:
            continue
        posts.append({
            "post_id":         hashlib.md5(note_id.encode()).hexdigest()[:16],
            "source_url":      f"https://www.xiaohongshu.com/explore/{note_id}",
            "source_platform": "xiaohongshu",
            "title":           title[:100],
            "content":         content,
            "likes":           int(item.get("liked_count", item.get("likes", 0))),
            "timestamp":       item.get("time", datetime.now().strftime("%Y-%m-%d")),
            "crawled_at":      datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "company":         company,
            "domain_l1":       "互联网",
            "domain_l2":       domain,
            "job_level":       "校招",
        })
    print(f"✅ 小红书抓到 {len(posts)} 篇面经")
    return posts
