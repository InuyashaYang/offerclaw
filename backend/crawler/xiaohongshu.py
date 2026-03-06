"""小红书爬虫 - 通过本地 xiaohongshu-mcp 服务抓取面经"""
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime

XHS_CLIENT = os.path.expanduser(
    "~/.openclaw/workspace/skills/xiaohongshu-mcp/scripts/xhs_client.py"
)

INTERVIEW_KEYWORDS = ["面经", "面试", "OC", "一面", "二面", "三面", "秋招", "春招", "校招", "offer"]
SALES_KEYWORDS = ["课程", "报名", "私信", "限时", "名额"]


def is_mcp_available() -> bool:
    try:
        r = subprocess.run(
            ["python3", XHS_CLIENT, "status"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return r.returncode == 0
    except Exception:
        return False


def _run_client(args: list[str], timeout: int = 30):
    return subprocess.run(
        ["python3", XHS_CLIENT, *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _parse_json_payload(text: str):
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        return None


def _extract_rounds(text: str) -> str:
    tags = ["一面", "二面", "三面", "四面", "HR面", "hr面", "主管面", "终面", "群面", "电话面", "视频面"]
    found = []
    for t in tags:
        if t in text and t not in found:
            found.append(t)
    return "/".join(found)


def _extract_result(text: str) -> str:
    low = text.lower()
    if any(k in low for k in ["已oc", "oc了", "拿到oc", "口头offer", "收到offer", "拿到offer"]):
        return "OC"
    if any(k in text for k in ["通过", "上岸", "拿到", "发offer"]):
        return "通过"
    if any(k in text for k in ["挂了", "凉了", "未通过", "拒了", "被拒", "fail"]):
        return "未通过"
    return "未知"


def _extract_salary(text: str) -> str:
    patterns = [
        r"(\d{1,2}\s*[kK]\s*[xX×*]\s*\d{1,2})",
        r"(\d{1,3}\s*[wW万])",
        r"(\d{1,2}\s*[kK])",
    ]
    for p in patterns:
        m = re.search(p, text)
        if m:
            return re.sub(r"\s+", "", m.group(1))
    return ""


def _extract_company(title: str, content: str, fallback: str = "") -> str:
    target = f"{title} {content[:200]}"
    m = re.search(r"([\u4e00-\u9fa5A-Za-z0-9·]{2,20})(?:面经|面试)", target)
    if m:
        return m.group(1)
    return fallback


def _normalize_detail_payload(data):
    if isinstance(data, dict):
        for key in ["note", "item", "data"]:
            if isinstance(data.get(key), dict):
                return data[key]
    return data if isinstance(data, dict) else {}


def get_note_detail(note_id: str) -> dict:
    """尝试多种命令形式获取详情，避免 MCP 版本差异导致不可用。"""
    cmd_variants = [
        ["get_note_detail", "--note-id", note_id],
        ["note_detail", "--note-id", note_id],
        ["detail", "--note-id", note_id],
        ["get_note_detail", note_id],
        ["detail", note_id],
    ]
    for args in cmd_variants:
        try:
            r = _run_client(args, timeout=25)
        except Exception:
            continue
        if r.returncode != 0:
            continue
        parsed = _parse_json_payload(r.stdout)
        if parsed:
            return _normalize_detail_payload(parsed)
    return {}


def search_xhs(company: str, domain: str, num: int = 20) -> list[dict]:
    """搜索小红书面经，返回与 nowcoder.py 对齐的数据结构。"""
    if not is_mcp_available():
        print("⚠️  小红书 MCP 不可用，跳过")
        return []

    keyword = f"{company} {domain} 面经"
    try:
        r = _run_client(["search", "--keyword", keyword], timeout=35)
        if r.returncode != 0:
            print(f"⚠️  小红书搜索失败: {r.stderr[:200]}")
            return []
        data = _parse_json_payload(r.stdout)
        if data is None:
            print("⚠️  小红书搜索返回非 JSON")
            return []
        items = data if isinstance(data, list) else data.get("notes", data.get("items", []))
    except Exception as e:
        print(f"⚠️  小红书解析失败: {e}")
        return []

    posts = []
    for item in items[: max(num * 2, 30)]:
        note_id = str(item.get("id", item.get("note_id", ""))).strip()
        if not note_id:
            continue

        detail = get_note_detail(note_id)

        title = (
            detail.get("title")
            or item.get("title")
            or item.get("name")
            or ""
        )
        desc = (
            detail.get("desc")
            or detail.get("content")
            or item.get("desc")
            or item.get("content")
            or ""
        )
        content = f"{title}\n{desc}".strip()

        if not content or not any(kw in content for kw in INTERVIEW_KEYWORDS):
            continue
        if any(kw in content for kw in SALES_KEYWORDS):
            continue

        merged = f"{title}\n{desc}"
        extracted_company = _extract_company(title, merged, fallback=company)

        raw_time = (
            detail.get("time")
            or detail.get("publish_time")
            or item.get("time")
            or datetime.now().strftime("%Y-%m-%d")
        )

        posts.append({
            "post_id": hashlib.md5(note_id.encode()).hexdigest()[:16],
            "source_url": f"https://www.xiaohongshu.com/explore/{note_id}",
            "source_platform": "xiaohongshu",
            "title": title[:100] if title else "小红书面经",
            "content": content,
            "likes": int(
                detail.get("liked_count")
                or detail.get("like_count")
                or item.get("liked_count")
                or item.get("likes")
                or 0
            ),
            "timestamp": str(raw_time)[:10],
            "crawled_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "company": extracted_company or company,
            "domain_l1": "互联网",
            "domain_l2": domain,
            "job_level": "校招" if any(k in merged for k in ["校招", "秋招", "春招"]) else "未知",
            "rounds": _extract_rounds(merged),
            "result": _extract_result(merged),
            "salary": _extract_salary(merged),
        })

        if len(posts) >= num:
            break

    print(f"✅ 小红书抓到 {len(posts)} 篇面经")
    return posts
