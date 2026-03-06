"""
OfferClaw Prototype - Step 2: Query
输入公司+岗位+问题，走 RAG 链路，生成结构化备考建议
"""

import os
import sys
import json
import math
import datetime
import urllib.request
import chromadb

sys.path.insert(0, os.path.dirname(__file__))

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
EMBED_MODEL = "openai/text-embedding-3-small"

class OpenRouterEF(chromadb.EmbeddingFunction):
    def __call__(self, input):
        headers = {
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
        }
        body = json.dumps({"model": EMBED_MODEL, "input": input}).encode()
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/embeddings",
            data=body, headers=headers, method="POST"
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
            return [item["embedding"] for item in result["data"]]

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
CHROMA_PATH = os.path.join(os.path.dirname(__file__), "..", "chroma_db")
COLLECTION_NAME = "interview_chunks"

def calc_recency_score_from_ts(timestamp_str: str) -> float:
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            ts = datetime.datetime.strptime((timestamp_str or "").strip(), fmt).date()
            days_ago = max(0, (datetime.datetime.now().date() - ts).days)
            return 1.0 / (1.0 + (days_ago / 365.0))
        except Exception:
            continue
    return 0.5


def cosine_similarity(vec_a: list, vec_b: list) -> float:
    if not vec_a or not vec_b:
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def rerank(results: dict) -> list:
    """综合分数 = relevance_score * recency_score"""
    docs = results["documents"][0]
    metas = results["metadatas"][0]
    distances = results["distances"][0]  # cosine distance, 越小越好
    embeddings = results["embeddings"][0]

    scored = []
    for doc, meta, dist, emb in zip(docs, metas, distances, embeddings):
        relevance_score = max(0.0, 1 - dist)
        recency_score = float(meta.get("recency_score") or 0.0)
        if recency_score <= 0:
            recency_score = calc_recency_score_from_ts(meta.get("timestamp", ""))
        final_score = relevance_score * recency_score

        scored.append({
            "chunk_text": doc,
            "source_url": meta.get("source_url", ""),
            "company": meta.get("company", ""),
            "domain_l2": meta.get("domain_l2", ""),
            "timestamp": meta.get("timestamp", ""),
            "likes": meta.get("likes", 0),
            "chunk_index": meta.get("chunk_index", 0),
            "relevance_score": round(relevance_score, 4),
            "recency_score": round(recency_score, 4),
            "final_score": round(final_score, 4),
            "_embedding": emb,
        })
    return sorted(scored, key=lambda x: x["final_score"], reverse=True)


def mmr_dedup(candidates: list, top_k: int = 5, lambda_mult: float = 0.8, sim_threshold: float = 0.95) -> list:
    if not candidates:
        return []

    selected = []
    remaining = candidates[:]

    # 首个先取综合分最高
    selected.append(remaining.pop(0))

    while remaining and len(selected) < top_k:
        best_idx = -1
        best_mmr = -1e9
        best_sim = 0.0
        for idx, cand in enumerate(remaining):
            max_sim = max(cosine_similarity(cand["_embedding"], s["_embedding"]) for s in selected)
            mmr_score = lambda_mult * cand["final_score"] - (1 - lambda_mult) * max_sim
            if mmr_score > best_mmr:
                best_mmr = mmr_score
                best_idx = idx
                best_sim = max_sim

        pick = remaining.pop(best_idx)
        # 相似度过高则视为重复，丢弃
        if best_sim > sim_threshold:
            continue
        selected.append(pick)

    for s in selected:
        s.pop("_embedding", None)
    return selected

# ----------- RAG 生成 -----------
SYSTEM_PROMPT = """你是{company}·{domain_l2}领域拥有10年招聘经验的资深面试官，深度参与过该公司的面试流程设计。

【近期真实面试题（来自候选人真实反馈，按时效性和相关度排序）】
{retrieved_context}

【回答要求】
1. 仅基于提供的检索内容总结，不得编造题目
2. 使用 Markdown 输出，且必须包含且仅包含以下三个二级标题：
## 高频真题
## 准备建议
## 注意事项
3. 在“高频真题”中列出题目要点，并标注来源时间和点赞（如：来源: 牛客 2025-10-01 · 23赞）
4. 如果检索内容较少，明确写出“该岗位数据有限，以下为参考”"""

def format_retrieved(chunks: list) -> str:
    lines = []
    for i, c in enumerate(chunks, 1):
        lines.append(
            f"[片段{i}] 来源:牛客 {c['timestamp']} · {c['likes']}赞 | 综合分:{c['final_score']}\n"
            f"内容: {c['chunk_text']}\n"
            f"原链接: {c['source_url']}\n"
        )
    return "\n".join(lines)

def call_llm_stream(system: str, user_query: str) -> str:
    """调用 OpenRouter 生成最终答案"""
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://offerclaw.ai",
    }
    body = json.dumps({
        "model": "qwen/qwen-turbo",
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user_query}
        ],
        "temperature": 0.3,
        "max_tokens": 1500
    }).encode()

    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=body,
        headers=headers,
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        result = json.loads(resp.read())
        return result["choices"][0]["message"]["content"]

# ----------- 主查询流程 -----------
def query(company: str, domain_l2: str, user_question: str):
    print(f"\n{'=' * 60}")
    print(f"🔍 OfferClaw Query")
    print(f"   公司: {company} | 岗位: {domain_l2}")
    print(f"   问题: {user_question}")
    print(f"{'=' * 60}")

    # 连接 ChromaDB
    client = chromadb.PersistentClient(path=CHROMA_PATH)
    ef = OpenRouterEF()
    collection = client.get_collection(name=COLLECTION_NAME, embedding_function=ef)
    
    total = collection.count()
    print(f"\n📊 数据库: {total} 条题目")

    # 阶段一：语义检索（公司 + 岗位双过滤）
    print(f"\n⚡ 阶段1: 向量检索...")
    query_text = f"{company} {domain_l2} {user_question}"

    where_clauses = []
    if company:
        where_clauses.append({"company": company})
    if domain_l2:
        where_clauses.append({"domain_l2": domain_l2})
    where_filter = {"$and": where_clauses} if len(where_clauses) == 2 else (where_clauses[0] if where_clauses else None)

    results = collection.query(
        query_texts=[query_text],
        n_results=min(30, total),
        where=where_filter,
        include=["documents", "metadatas", "distances", "embeddings"]
    )

    n_found = len(results["documents"][0])
    print(f"   公司+岗位精确匹配: {n_found} 条")

    if n_found == 0:
        raise ValueError(f"NO_DATA: {company}/{domain_l2}")

    # 阶段二：综合重排 + MMR 去重
    print(f"\n⚡ 阶段2: 综合重排 + MMR 去重...")
    ranked = rerank(results)
    top_chunks = mmr_dedup(ranked, top_k=5, lambda_mult=0.8, sim_threshold=0.95)
    if not top_chunks:
        raise ValueError(f"NO_DATA: {company}/{domain_l2}")
    
    print(f"   Top {len(top_chunks)} 片段（去重后）:")
    for i, c in enumerate(top_chunks, 1):
        preview = c["chunk_text"][:60].replace("\n", " ")
        print(f"   {i}. [{c['timestamp']}] {preview}...")
        print(f"      相关:{c['relevance_score']} · 时效:{c['recency_score']} · 综合:{c['final_score']}")

    # 阶段三：LLM 生成
    print(f"\n⚡ 阶段3: LLM 生成分析...")
    retrieved_context = format_retrieved(top_chunks)
    system = SYSTEM_PROMPT.format(
        company=company,
        domain_l2=domain_l2,
        retrieved_context=retrieved_context,
        timestamp=top_chunks[0]["timestamp"] if top_chunks else "N/A",
        likes=top_chunks[0]["likes"] if top_chunks else 0
    )
    
    answer = call_llm_stream(system, user_question)
    
    print(f"\n{'=' * 60}")
    print("📋 OfferClaw 面试备考建议")
    print(f"{'=' * 60}")
    print(answer)
    print(f"\n{'=' * 60}")
    print(f"📎 引用来源 ({len(top_chunks)} 条):")
    for c in top_chunks:
        print(f"  · {c['source_url']} [{c['timestamp']}]")
    
    return answer, top_chunks

# ----------- CLI 入口 -----------
if __name__ == "__main__":
    # 测试用例
    query(
        company="ByteDance",
        domain_l2="后端研发",
        user_question="字节后端面试会考哪些算法题？Redis相关的问题有哪些？"
    )
