"""爬虫统一入口 - 牛客网 + 小红书"""
from .nowcoder import crawl_30 as crawl_nowcoder
from .xiaohongshu import search_xhs as crawl_xiaohongshu, is_mcp_available


def crawl_all(company: str, domain: str) -> list[dict]:
    """同时抓取牛客+小红书，按来源合并去重"""
    posts = crawl_nowcoder(company, domain)
    print(f"📦 牛客: {len(posts)} 篇")
    if is_mcp_available():
        xhs = crawl_xiaohongshu(company, domain)
        seen = {p["source_url"] for p in posts}
        new_xhs = [p for p in xhs if p["source_url"] not in seen]
        posts += new_xhs
        print(f"📦 小红书: {len(new_xhs)} 篇（新增）")
    else:
        print("📦 小红书: 未启动，跳过")
    return posts
