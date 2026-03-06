"""
OfferClaw Prototype - Step 1: Index
将面经数据按段落/轮次切块后索引进 ChromaDB（增量）
"""

import os
import json
import re
import sys
import time
import datetime
import chromadb
sys.path.insert(0, os.path.dirname(__file__))

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
CHROMA_PATH = os.path.join(os.path.dirname(__file__), "..", "chroma_db")
COLLECTION_NAME = "interview_chunks"
EMBED_MODEL = "openai/text-embedding-3-small"

# -------- 数据来源（仅 CLI 运行时使用）--------
CRAWL_RESULT_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "sample_data.json")
if os.path.exists(CRAWL_RESULT_PATH):
    with open(CRAWL_RESULT_PATH, encoding="utf-8") as f:
        POSTS = json.load(f)
    print(f"📂 数据来源: sample_data.json（{len(POSTS)} 篇）")
else:
    POSTS = []
    print("📂 没有找到示例数据，POSTS 为空")

# -------- OpenRouter embedding --------
def get_embeddings(texts: list) -> list:
    import urllib.request
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    body = json.dumps({"model": EMBED_MODEL, "input": texts}).encode()
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/embeddings",
        data=body, headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read())
        return [item["embedding"] for item in result["data"]]

# -------- 自定义 embedding function --------
class OpenRouterEF(chromadb.EmbeddingFunction):
    def __call__(self, input):
        return get_embeddings(input)

def parse_days_ago(timestamp_str: str) -> int:
    if not timestamp_str:
        return 365
    today = datetime.datetime.now().date()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            d = datetime.datetime.strptime(timestamp_str.strip(), fmt).date()
            return max(0, (today - d).days)
        except Exception:
            continue
    return 365


def calc_recency_score(timestamp_str: str) -> float:
    days_ago = parse_days_ago(timestamp_str)
    return 1.0 / (1.0 + (days_ago / 365.0))


def split_with_overlap(text: str, max_len: int = 500, overlap: int = 50) -> list:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []

    # 先按“轮次”或常见面试阶段切，再按段落切
    round_split = re.split(
        r"\n(?=(?:第?\d+轮|第?[一二三四五六七八九十]+轮|round\s*\d+|一面|二面|三面|四面|hr面|终面))",
        text,
        flags=re.IGNORECASE,
    )

    blocks = []
    for seg in round_split:
        seg = seg.strip()
        if not seg:
            continue
        paras = [p.strip() for p in re.split(r"\n\s*\n+", seg) if p.strip()]
        blocks.extend(paras if paras else [seg])

    chunks = []
    step = max(1, max_len - overlap)
    for block in blocks:
        normalized = re.sub(r"[ \t]+", " ", block).strip()
        if not normalized:
            continue
        if len(normalized) <= max_len:
            chunks.append(normalized)
            continue
        start = 0
        while start < len(normalized):
            end = min(start + max_len, len(normalized))
            piece = normalized[start:end].strip()
            if piece:
                chunks.append(piece)
            if end >= len(normalized):
                break
            start += step
    return chunks


def extract_chunks(post: dict) -> list:
    return split_with_overlap(post.get("content", ""), max_len=500, overlap=50)

# -------- 主流程 --------
def main():
    print("=" * 60)
    print("OfferClaw Prototype · 建立索引")
    print("=" * 60)

    # 先测试 embedding API 是否通
    print("\n🔌 测试 embedding API...")
    try:
        test = get_embeddings(["测试"])
        print(f"  ✅ 连通，向量维度: {len(test[0])}")
    except Exception as e:
        print(f"  ❌ embedding API 失败: {e}")
        return

    # 初始化 ChromaDB
    print(f"\n📦 初始化 ChromaDB → {CHROMA_PATH}")
    client = chromadb.PersistentClient(path=CHROMA_PATH)
    ef = OpenRouterEF()
    try:
        collection = client.get_collection(name=COLLECTION_NAME, embedding_function=ef)
        print(f"  集合 '{COLLECTION_NAME}' 已存在，执行增量索引")
    except Exception:
        collection = client.create_collection(
            name=COLLECTION_NAME,
            embedding_function=ef,
            metadata={"hnsw:space": "cosine"}
        )
        print(f"  集合 '{COLLECTION_NAME}' 创建成功")

    total_chunks = 0
    for i, post in enumerate(POSTS):
        print(f"\n[{i+1}/{len(POSTS)}] 处理: {post['title']}")
        print(f"  公司: {post['company']} | 岗位: {post['domain_l2']} | 时间: {post['timestamp']}")
        test_id = f"{post.get('post_id', '')}_chunk_0"
        existing = collection.get(ids=[test_id], include=[])
        if existing.get("ids"):
            print("  ⏭️  已存在该 post_id，跳过")
            continue

        chunks = extract_chunks(post)
        print(f"  ✅ 切分得到 {len(chunks)} 个 chunk")
        if not chunks:
            continue

        docs, ids, metas = [], [], []
        recency_score = calc_recency_score(post.get("timestamp", ""))
        for j, chunk_text in enumerate(chunks):
            chunk_id = f"{post['post_id']}_chunk_{j}"
            docs.append(chunk_text)
            ids.append(chunk_id)
            metas.append({
                "post_id": post.get("post_id", ""),
                "company": post.get("company", ""),
                "domain_l2": post.get("domain_l2", post.get("domain", "")),
                "platform": post.get("platform", "牛客"),
                "source_url": post.get("source_url", ""),
                "timestamp": post.get("timestamp", ""),
                "likes": int(post.get("likes", 0) or 0),
                "chunk_index": j,
                "recency_score": float(recency_score),
            })

        collection.add(documents=docs, ids=ids, metadatas=metas)
        total_chunks += len(chunks)
        if i < len(POSTS) - 1:
            time.sleep(1)

    print(f"\n{'=' * 60}")
    print(f"✅ 索引完成！共处理 {len(POSTS)} 篇面经，{total_chunks} 个题目")
    print(f"🔢 ChromaDB 记录数: {collection.count()}")

if __name__ == "__main__":
    main()


def index_posts(posts: list):
    """供 main.py 调用的入口：对给定帖子列表建增量向量索引"""
    import chromadb, time, sys
    sys.path.insert(0, str(__file__).replace("/rag/indexer.py", ""))
    from config import CHROMA_PATH, OPENROUTER_API_KEY
    import os
    os.environ.setdefault("OPENROUTER_API_KEY", OPENROUTER_API_KEY)

    client = chromadb.PersistentClient(path=CHROMA_PATH)
    ef = OpenRouterEF()
    try:
        collection = client.get_collection("interview_chunks", embedding_function=ef)
    except Exception:
        collection = client.create_collection(
            "interview_chunks", embedding_function=ef,
            metadata={"hnsw:space": "cosine"}
        )

    total = 0
    for post in posts:
        # 跳过已索引的帖子（检查第一个 chunk 是否存在）
        test_id = f"{post['post_id']}_chunk_0"
        existing = collection.get(ids=[test_id])
        if existing["ids"]:
            continue

        chunks = extract_chunks(post)
        if not chunks:
            continue
        docs, ids, metas = [], [], []
        recency_score = calc_recency_score(post.get("timestamp", ""))
        for j, chunk_text in enumerate(chunks):
            ids.append(f"{post['post_id']}_chunk_{j}")
            docs.append(chunk_text)
            metas.append({
                "post_id": post.get("post_id", ""),
                "company": post.get("company", ""),
                "domain_l2": post.get("domain_l2", post.get("domain", "")),
                "platform": post.get("platform", "牛客"),
                "source_url": post.get("source_url", ""),
                "timestamp": post.get("timestamp", ""),
                "likes": int(post.get("likes", 0) or 0),
                "chunk_index": j,
                "recency_score": float(recency_score),
            })
        collection.add(documents=docs, ids=ids, metadatas=metas)
        total += len(chunks)
        time.sleep(0.5)

    print(f"✅ 增量索引完成，新增 {total} 个题目块")
    return total
