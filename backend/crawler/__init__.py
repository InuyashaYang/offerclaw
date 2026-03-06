"""爬虫统一入口 - 牛客网 + 小红书"""
from .nowcoder import crawl_all as crawl_nowcoder
from .xiaohongshu import is_mcp_available, search_xhs as crawl_xiaohongshu


def crawl_all(company: str, domain: str) -> list[dict]:
    """同时抓取牛客 + 小红书，按 source_url 去重后返回。"""
    nowcoder_posts = crawl_nowcoder(company, domain)
    print(f"📦 牛客: {len(nowcoder_posts)} 篇")

    xhs_posts = []
    if is_mcp_available():
        xhs_posts = crawl_xiaohongshu(company, domain)
        print(f"📦 小红书: {len(xhs_posts)} 篇")
    else:
        print("📦 小红书: 未启动，跳过")

    merged = []
    seen_urls = set()
    for post in nowcoder_posts + xhs_posts:
        url = post.get("source_url")
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        merged.append(post)

    print(
        f"📊 合并后: {len(merged)} 篇 "
        f"(牛客{len(nowcoder_posts)} + 小红书{len(xhs_posts)}，按 source_url 去重)"
    )
    return merged
