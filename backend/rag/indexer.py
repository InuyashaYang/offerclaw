"""
OfferClaw Prototype - Step 1: Index
将面经数据处理成 Q&A chunks，索引进 ChromaDB
数据来源优先级：crawl_result.json > seed_data.py
"""

import os, json, re, sys, time, chromadb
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

# -------- OpenRouter LLM 调用 --------
def call_llm(prompt: str, model="qwen/qwen-turbo") -> str:
    import urllib.request
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://offerclaw.ai",
    }
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": 2000
    }).encode()
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=body, headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read())
        return result["choices"][0]["message"]["content"]

# -------- Q&A 切块 --------
QA_PROMPT_TMPL = '''你是一个面试数据处理专家。请从以下面经内容中提取所有面试问题，输出JSON数组。

每个元素格式：
[{{"question":"面试问题原文","context":"补充信息","topic_tags":["标签"],"difficulty":3}}]

规则：
- 每个明确的面试问题都要提取（手撕算法题也要提取）
- 忽略自我介绍、反问环节
- topic_tags从以下选择: [Java基础,JVM,并发/多线程,MySQL,Redis,消息队列,系统设计,算法/数据结构,网络协议,Spring框架,分布式,操作系统,产品设计,数据分析,SQL,机器学习]
- difficulty: 1=基础 2=中等 3=进阶 4=难 5=系统设计
- 直接输出JSON数组，不要解释

面经内容:
{content}'''

def extract_qa_chunks(post: dict) -> list:
    prompt = QA_PROMPT_TMPL.replace("{content}", post["content"].strip())
    try:
        raw = call_llm(prompt)
        match = re.search(r'\[.*\]', raw, re.DOTALL)
        if match:
            return json.loads(match.group())
    except Exception as e:
        print(f"  ⚠️  LLM 提取失败: {e}，使用规则 fallback")
    # Fallback：按问号行切块
    chunks = []
    for line in post["content"].split("\n"):
        line = line.strip().lstrip("- ")
        if "？" in line and len(line) > 10:
            chunks.append({"question": line, "context": "",
                           "topic_tags": ["其他"], "difficulty": 3})
    return chunks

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
    try:
        client.delete_collection(COLLECTION_NAME)
        print("  旧集合已清除")
    except:
        pass

    ef = OpenRouterEF()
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
        print("  🤖 LLM 提取 Q&A 对...")
        chunks = extract_qa_chunks(post)
        print(f"  ✅ 提取到 {len(chunks)} 个题目")
        if not chunks:
            continue

        docs, ids, metas = [], [], []
        for j, chunk in enumerate(chunks):
            chunk_id = f"{post['post_id']}_chunk_{j}"
            vec_text = f"{chunk['question']}\n{chunk.get('context', '')}"
            docs.append(vec_text)
            ids.append(chunk_id)
            metas.append({
                "post_id": post["post_id"],
                "source_url": post["source_url"],
                "company": post["company"],
                "domain_l1": post["domain_l1"],
                "domain_l2": post["domain_l2"],
                "job_level": post["job_level"],
                "timestamp": post["timestamp"],
                "likes": post["likes"],
                "question": chunk["question"],
                "context": chunk.get("context", ""),
                "topic_tags": ",".join(chunk.get("topic_tags", [])),
                "difficulty": chunk.get("difficulty", 3)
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
    """供 main.py 调用的入口：对给定帖子列表建（增量）向量索引"""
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

        chunks = extract_qa_chunks(post)
        if not chunks:
            continue
        docs, ids, metas = [], [], []
        for j, chunk in enumerate(chunks):
            ids.append(f"{post['post_id']}_chunk_{j}")
            docs.append(f"{chunk['question']}\n{chunk.get('context','')}")
            metas.append({
                "post_id": post["post_id"],
                "source_url": post.get("source_url", ""),
                "company": post.get("company", ""),
                "domain_l1": post.get("domain_l1", "互联网"),
                "domain_l2": post.get("domain_l2", post.get("domain", "")),
                "job_level": post.get("job_level", "校招"),
                "timestamp": post.get("timestamp", ""),
                "likes": post.get("likes", 0),
                "question": chunk["question"],
                "context": chunk.get("context", ""),
                "topic_tags": ",".join(chunk.get("topic_tags", [])),
                "difficulty": chunk.get("difficulty", 3),
            })
        collection.add(documents=docs, ids=ids, metadatas=metas)
        total += len(chunks)
        time.sleep(0.5)

    print(f"✅ 增量索引完成，新增 {total} 个题目块")
    return total
