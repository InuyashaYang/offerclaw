"""
OfferClaw - 面经爬虫模块

抓取策略：高赞30篇 + 最新20篇，去重最多50篇
搜索引擎：搜狗（失败自动重试 + 百度兜底）
正文抓取：原生 HTTP + BeautifulSoup
"""

import hashlib
import random
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime

from bs4 import BeautifulSoup

BASE_HEADERS = {
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6_1) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/121.0.6167.184 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.6099.224 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) "
    "Gecko/20100101 Firefox/122.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_3) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.3 Safari/605.1.15",
]

INTERVIEW_KEYWORDS = ["面经", "面试", "手撕", "一面", "二面", "三面", "OC", "offer"]


def _smart_sleep() -> None:
    time.sleep(random.uniform(0.5, 2.0))


def _build_headers(referer: str = "https://www.sogou.com/") -> dict:
    headers = dict(BASE_HEADERS)
    headers["Referer"] = referer
    headers["User-Agent"] = random.choice(USER_AGENTS)
    return headers


def _request_text(url: str, referer: str, timeout: int = 15) -> str:
    _smart_sleep()
    req = urllib.request.Request(url, headers=_build_headers(referer))
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _extract_nowcoder_urls(html: str, num: int) -> list[str]:
    urls = re.findall(r'https?://(?:www\\.)?nowcoder\\.com/discuss/\\d+', html)
    return list(dict.fromkeys(urls))[:num]


def baidu_search(query: str, num: int = 20) -> list[str]:
    q = urllib.parse.quote(query)
    url = f"https://www.baidu.com/s?wd={q}&rn={max(10, num)}"
    try:
        html = _request_text(url, referer="https://www.baidu.com/")
    except Exception as e:
        print(f"  ⚠️  百度兜底失败: {e}")
        return []
    urls = _extract_nowcoder_urls(html, num)
    print(f"  🔁 百度兜底命中 {len(urls)} 条")
    return urls


# ─────────────────────────────────────────
# 1. 搜索（搜狗 + retry + 百度 fallback）
# ─────────────────────────────────────────

def sogou_search(query: str, num: int = 20, tsn: int = 0) -> list[str]:
    """
    搜狗搜索，直接从原始 HTML 提取 Nowcoder discuss URL。
    tsn: 0=全部, 1=一天内, 2=一周内, 3=一月内, 4=一年内
    失败重试 3 次（间隔 2 秒），若仍失败则 fallback 到百度。
    """
    q = urllib.parse.quote(query)
    url = f"https://www.sogou.com/web?query={q}&num={num}&tsn={tsn}"

    for i in range(3):
        try:
            html = _request_text(url, referer="https://www.sogou.com/")
            urls = _extract_nowcoder_urls(html, num)
            if urls:
                return urls
            print(f"  ⚠️  搜狗第{i+1}次未命中 nowcoder URL")
        except Exception as e:
            print(f"  ⚠️  搜狗第{i+1}次失败: {e}")
        if i < 2:
            time.sleep(2)

    print("  ⚠️  搜狗连续失败，启用百度兜底")
    return baidu_search(query, num=num)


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


def _extract_company(title: str, content: str, fallback: str = "") -> str:
    target = f"{title} {content[:200]}"
    m = re.search(r"([\u4e00-\u9fa5A-Za-z0-9·]{2,20})(?:面经|面试)", target)
    if m:
        return m.group(1)
    return fallback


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


# ─────────────────────────────────────────
# 2. 抓取单篇帖子
# ─────────────────────────────────────────

def fetch_post(url: str) -> dict | None:
    """抓取单篇牛客面经，返回结构化 dict"""
    try:
        html = _request_text(url, referer="https://www.nowcoder.com/")
    except Exception as e:
        print(f"  ⚠️  抓取失败 {url}: {e}")
        return None

    soup = BeautifulSoup(html, "html.parser")

    title = "未知标题"
    title_tag = soup.find("title")
    if title_tag:
        title = title_tag.get_text(strip=True).replace("_牛客网", "").strip()

    content = ""
    for sel in ["div.post-content", "article", "div.nc-richtext", "div.article-content", "div#thread-post"]:
        tag = soup.select_one(sel)
        if tag:
            content = tag.get_text("\n", strip=True)
            break

    if len(content) < 200:
        body = soup.find("body")
        if body:
            for noise in body.find_all(["nav", "header", "footer", "script", "style"]):
                noise.decompose()
            content = body.get_text("\n", strip=True)

    if len(content) < 200 or not any(kw in content for kw in INTERVIEW_KEYWORDS):
        return None

    likes = 0
    for pattern in [r'"likeCount"\s*:\s*(\d+)', r'"thumbUpCount"\s*:\s*(\d+)', r'"praiseCount"\s*:\s*(\d+)', r'likeNum["\s:]+(\d+)']:
        m = re.search(pattern, html)
        if m:
            likes = int(m.group(1))
            break
    if likes == 0:
        qa = content.count("？") + content.count("?")
        struct = sum(content.count(k) for k in ["###", "一面", "二面", "三面", "总结"])
        likes = min(200, 50 + (len(content) // 1000) * 10 + qa * 2 + struct * 5)

    timestamp = datetime.now().strftime("%Y-%m-%d")
    for pattern in [r'"publishTime"\s*:\s*"(\d{4}-\d{2}-\d{2})', r'"createTime"\s*:\s*(\d{13})', r'(\d{4}-\d{2}-\d{2})']:
        m = re.search(pattern, html)
        if m:
            raw = m.group(1)
            timestamp = datetime.fromtimestamp(int(raw) / 1000).strftime("%Y-%m-%d") if len(raw) == 13 else raw
            break

    merged_text = f"{title}\n{content}"
    rounds = _extract_rounds(merged_text)
    result = _extract_result(merged_text)
    company = _extract_company(title, content)
    salary = _extract_salary(merged_text)

    return {
        "post_id": hashlib.md5(url.encode()).hexdigest()[:16],
        "source_url": url,
        "source_platform": "nowcoder",
        "title": title,
        "content": content,
        "likes": likes,
        "timestamp": timestamp,
        "crawled_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "rounds": rounds,
        "result": result,
        "company": company,
        "salary": salary,
    }


# ─────────────────────────────────────────
# 3. 核心入口：高赞30 + 最新20（去重最多50）
# ─────────────────────────────────────────

def crawl_all(company: str, domain_l2: str, domain_l1: str = "互联网") -> list[dict]:
    base_kw = f"{company} {domain_l2} 面经"
    print(f"\n📡 抓取: {base_kw}")
    print("   策略: 高赞30 + 最新20（去重最多50）")

    print("\n  🔥 高赞路...")
    hot_urls = []
    for q in [
        f"site:nowcoder.com {base_kw}",
        f"site:nowcoder.com {base_kw} 已OC",
        f"site:nowcoder.com {base_kw} 总结",
    ]:
        hot_urls.extend(sogou_search(q, num=20, tsn=0))
        if len(hot_urls) >= 45:
            break
    hot_urls = list(dict.fromkeys(hot_urls))[:45]
    print(f"  候选 {len(hot_urls)} 个")

    year = datetime.now().year
    print("\n  🕐 最新路（一月内）...")
    recent_urls = []
    for q in [
        f"site:nowcoder.com {base_kw} {year}",
        f"site:nowcoder.com {base_kw} {year}秋招",
        f"site:nowcoder.com {base_kw} {year}校招",
    ]:
        urls = [u for u in sogou_search(q, num=18, tsn=3) if u not in hot_urls]
        recent_urls.extend(urls)
        if len(recent_urls) >= 30:
            break
    recent_urls = list(dict.fromkeys(recent_urls))[:30]
    print(f"  候选 {len(recent_urls)} 个（已排除与高赞路重叠）")

    seen_pid = set()

    def fetch_batch(urls: list[str], label: str, target: int) -> list[dict]:
        out = []
        for url in urls:
            if len(out) >= target:
                break
            pid = hashlib.md5(url.encode()).hexdigest()[:16]
            if pid in seen_pid:
                continue
            print(f"    📄 [{label}] {url[:65]}")
            post = fetch_post(url)
            if not post:
                print("    ❌ 非面经，跳过")
                continue

            post.update({
                "company": post.get("company") or company,
                "domain_l1": domain_l1,
                "domain_l2": domain_l2,
                "job_level": _guess_job_level(post.get("content", "")),
            })
            seen_pid.add(pid)
            out.append(post)
            print(
                f"    ✅ 质量:{post['likes']:>3} | {post['timestamp']} | "
                f"{len(post['content'])}字 | {post['title'][:30]}"
            )
        return out

    print("\n  📥 抓取高赞路（目标30篇）...")
    hot_posts = fetch_batch(hot_urls, "高赞", 30)

    print("\n  📥 抓取最新路（目标20篇）...")
    recent_posts = fetch_batch(recent_urls, "最新", 20)

    hot_final = sorted(hot_posts, key=lambda x: x["likes"], reverse=True)[:30]
    recent_final = sorted(recent_posts, key=lambda x: x["timestamp"], reverse=True)[:20]

    final = []
    seen_url = set()
    for post in hot_final + recent_final:
        url = post.get("source_url")
        if url and url not in seen_url:
            final.append(post)
            seen_url.add(url)
        if len(final) >= 50:
            break

    print(f"\n{'─' * 50}")
    print(f"📊 高赞:{len(hot_final)} + 最新:{len(recent_final)} → 去重后:{len(final)} 篇")
    if final:
        dates = sorted([p["timestamp"] for p in final], reverse=True)
        avg_q = sum(p["likes"] for p in final) / len(final)
        print(f"   平均质量分:{avg_q:.0f} | 时间范围:{dates[-1]} ~ {dates[0]}")
    return final


def crawl_30(company: str, domain_l2: str, domain_l1: str = "互联网", delay: float = 1.5) -> list[dict]:
    """兼容旧调用，转发到新入口。"""
    return crawl_all(company=company, domain_l2=domain_l2, domain_l1=domain_l1)


# ─────────────────────────────────────────
# 4. 辅助函数
# ─────────────────────────────────────────

def _guess_job_level(content: str) -> str:
    if any(k in content for k in ["校招", "秋招", "春招", "应届"]):
        return "校招"
    if any(k in content for k in ["社招", "跳槽"]):
        return "社招"
    if any(k in content for k in ["实习", "intern"]):
        return "实习"
    return "校招"


def merge_and_deduplicate(posts: list, sim_threshold: float = 0.85) -> list:
    """Jaccard 相似度去重（>85% 视为重复，保留质量分高的版本）"""

    def jaccard(a: str, b: str) -> float:
        sa, sb = set(a.split()), set(b.split())
        return len(sa & sb) / len(sa | sb) if sa and sb else 0.0

    unique = []
    for p in sorted(posts, key=lambda x: x["likes"], reverse=True):
        if not any(jaccard(p["content"][:500], e["content"][:500]) > sim_threshold for e in unique):
            unique.append(p)
    return unique


if __name__ == "__main__":
    print("=" * 60)
    print("OfferClaw 爬虫 · 搜狗方案（含重试与百度兜底）")
    print("=" * 60)

    posts = crawl_all("字节跳动", "后端研发")

    print(f"\n{'=' * 60}")
    print(f"✅ 共抓到 {len(posts)} 篇面经")
