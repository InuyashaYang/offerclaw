"""
OfferClaw - 面经爬虫模块

抓取策略：高赞16篇 + 最新14篇 = 30篇
搜索引擎：搜狗（零 API Key，原始 HTML 直接含 Nowcoder URL）
正文抓取：原生 HTTP + BeautifulSoup
"""

import re, time, json, hashlib, urllib.parse, urllib.request, os
from datetime import datetime
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://www.sogou.com/",
}


# ─────────────────────────────────────────
# 1. 搜狗搜索
# ─────────────────────────────────────────

def sogou_search(query: str, num: int = 20, tsn: int = 0) -> list:
    """
    搜狗搜索，直接从原始 HTML 提取 Nowcoder discuss URL。
    tsn: 0=全部, 1=一天内, 2=一周内, 3=一月内, 4=一年内
    """
    q = urllib.parse.quote(query)
    url = f"https://www.sogou.com/web?query={q}&num={num}&tsn={tsn}"
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"  ⚠️  搜狗失败: {e}")
        return []
    urls = list(dict.fromkeys(
        re.findall(r'https?://(?:www\.)?nowcoder\.com/discuss/\d+', html)
    ))
    return urls[:num]


# ─────────────────────────────────────────
# 2. 抓取单篇帖子
# ─────────────────────────────────────────

def fetch_post(url: str) -> dict | None:
    """抓取单篇牛客面经，返回结构化 dict"""
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"  ⚠️  抓取失败 {url}: {e}")
        return None

    soup = BeautifulSoup(html, "html.parser")

    # ── 标题：<title> 最可靠 ──
    title = "未知标题"
    title_tag = soup.find("title")
    if title_tag:
        title = title_tag.get_text(strip=True).replace("_牛客网", "").strip()

    # ── 正文：按优先级找内容容器 ──
    content = ""
    for sel in ["div.post-content", "article", "div.nc-richtext",
                "div.article-content", "div#thread-post"]:
        tag = soup.select_one(sel)
        if tag:
            content = tag.get_text("\n", strip=True)
            break

    # 兜底：整个 body，移除导航噪音
    if len(content) < 200:
        body = soup.find("body")
        if body:
            for noise in body.find_all(["nav", "header", "footer", "script", "style"]):
                noise.decompose()
            content = body.get_text("\n", strip=True)

    # ── 过滤非面经 ──
    keywords = ["面经", "面试", "手撕", "一面", "二面", "三面", "OC", "offer"]
    if len(content) < 200 or not any(kw in content for kw in keywords):
        return None

    # ── 点赞数（JS渲染，多数拿不到，用质量代理估算）──
    likes = 0
    for pattern in [r'"likeCount"\s*:\s*(\d+)', r'"thumbUpCount"\s*:\s*(\d+)',
                    r'"praiseCount"\s*:\s*(\d+)', r'likeNum["\s:]+(\d+)']:
        m = re.search(pattern, html)
        if m:
            likes = int(m.group(1))
            break
    if likes == 0:
        # 质量代理：字数 + 问题数 + 结构标记，上限200
        qa = content.count("？") + content.count("?")
        struct = sum(content.count(k) for k in ["###", "一面", "二面", "三面", "总结"])
        likes = min(200, 50 + (len(content) // 1000) * 10 + qa * 2 + struct * 5)

    # ── 发布时间 ──
    timestamp = datetime.now().strftime("%Y-%m-%d")
    for pattern in [r'"publishTime"\s*:\s*"(\d{4}-\d{2}-\d{2})',
                    r'"createTime"\s*:\s*(\d{13})',
                    r'(\d{4}-\d{2}-\d{2})']:
        m = re.search(pattern, html)
        if m:
            raw = m.group(1)
            timestamp = (datetime.fromtimestamp(int(raw)/1000).strftime("%Y-%m-%d")
                        if len(raw) == 13 else raw)
            break

    return {
        "post_id":         hashlib.md5(url.encode()).hexdigest()[:16],
        "source_url":      url,
        "source_platform": "nowcoder",
        "title":           title,
        "content":         content,
        "likes":           likes,
        "timestamp":       timestamp,
        "crawled_at":      datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
    }


# ─────────────────────────────────────────
# 3. 核心入口：30篇 = 高赞16 + 最新14
# ─────────────────────────────────────────

def crawl_30(company: str, domain_l2: str,
             domain_l1: str = "互联网",
             delay: float = 1.5) -> list:
    """
    每次抓取30篇面经：高赞16篇（搜狗默认排序）+ 最新14篇（一月内），合并去重。
    """
    base_kw = f"{company} {domain_l2} 面经"
    print(f"\n📡 抓取: {base_kw}")
    print(f"   策略: 高赞16（搜狗默认排序）+ 最新14（tsn=3 一月内）")

    # ── 高赞路：搜狗默认排序（综合权重高的在前，约等于高赞帖优先）──
    print("\n  🔥 高赞路...")
    hot_urls = []
    for q in [f"site:nowcoder.com {base_kw}",
              f"site:nowcoder.com {base_kw} 已OC",
              f"site:nowcoder.com {base_kw} 总结"]:
        hot_urls.extend(sogou_search(q, num=15, tsn=0))
        time.sleep(delay)
        if len(hot_urls) >= 22:
            break
    hot_urls = list(dict.fromkeys(hot_urls))[:22]
    print(f"  候选 {len(hot_urls)} 个")

    # ── 最新路：tsn=3 一月内过滤 ──
    yr = datetime.now().year
    print("\n  🕐 最新路（一月内）...")
    recent_urls = []
    for q in [f"site:nowcoder.com {base_kw} {yr}",
              f"site:nowcoder.com {base_kw} {yr}秋招",
              f"site:nowcoder.com {base_kw} {yr}校招"]:
        urls = [u for u in sogou_search(q, num=12, tsn=3) if u not in hot_urls]
        recent_urls.extend(urls)
        time.sleep(delay)
        if len(recent_urls) >= 18:
            break
    recent_urls = list(dict.fromkeys(recent_urls))[:18]
    print(f"  候选 {len(recent_urls)} 个（已排除与高赞路重叠）")

    # ── 详情抓取 ──
    seen = set()

    def fetch_batch(urls: list, label: str, target: int) -> list:
        out = []
        for url in urls:
            if len(out) >= target:
                break
            pid = hashlib.md5(url.encode()).hexdigest()[:16]
            if pid in seen:
                continue
            print(f"    📄 [{label}] {url[:65]}")
            post = fetch_post(url)
            time.sleep(delay)
            if post:
                post.update({"company": company, "domain_l1": domain_l1,
                             "domain_l2": domain_l2,
                             "job_level": _guess_job_level(post["content"])})
                seen.add(pid)
                out.append(post)
                print(f"    ✅ 质量:{post['likes']:>3} | {post['timestamp']} | {len(post['content'])}字 | {post['title'][:30]}")
            else:
                print(f"    ❌ 非面经，跳过")
        return out

    print(f"\n  📥 抓取高赞路（目标16篇）...")
    hot_posts = fetch_batch(hot_urls, "高赞", 16)

    print(f"\n  📥 抓取最新路（目标14篇）...")
    recent_posts = fetch_batch(recent_urls, "最新", 14)

    # ── 合并排序 ──
    hot_final   = sorted(hot_posts,    key=lambda x: x["likes"],     reverse=True)[:16]
    recent_final = sorted(recent_posts, key=lambda x: x["timestamp"], reverse=True)[:14]

    final, ids = [], set()
    for p in hot_final + recent_final:
        if p["post_id"] not in ids:
            final.append(p)
            ids.add(p["post_id"])

    # ── 汇总报告 ──
    print(f"\n{'─'*50}")
    print(f"📊 高赞:{len(hot_final)} + 最新:{len(recent_final)} → 去重后:{len(final)} 篇")
    if final:
        dates = sorted([p["timestamp"] for p in final], reverse=True)
        avg_q = sum(p["likes"] for p in final) / len(final)
        print(f"   平均质量分:{avg_q:.0f} | 时间范围:{dates[-1]} ~ {dates[0]}")
    return final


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
    def jaccard(a, b):
        sa, sb = set(a.split()), set(b.split())
        return len(sa & sb) / len(sa | sb) if sa and sb else 0.0
    unique = []
    for p in sorted(posts, key=lambda x: x["likes"], reverse=True):
        if not any(jaccard(p["content"][:500], e["content"][:500]) > sim_threshold
                   for e in unique):
            unique.append(p)
    return unique


# ─────────────────────────────────────────
# 5. CLI 测试入口
# ─────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 60)
    print("OfferClaw 爬虫 · 搜狗方案（零 API Key）")
    print("=" * 60)

    posts = crawl_30("字节跳动", "后端研发", delay=1.5)

    print(f"\n{'='*60}")
    print(f"✅ 共抓到 {len(posts)} 篇面经")
    print(f"{'='*60}")
    for i, p in enumerate(posts, 1):
        print(f"  {i:2d}. [{p['timestamp']}] 质量:{p['likes']:>3}  {p['title'][:50]}")

    out = __file__.replace("crawler.py", "crawl_result.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(posts, f, ensure_ascii=False, indent=2)
    print(f"\n💾 已保存: {out}")
