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
CHROMA_PATH = os.path.join(os.path.dirname(__file__), "chroma_db")
COLLECTION_NAME = "interview_chunks"

# ----------- 时间衰减重排 -----------
def freshness_score(timestamp_str: str, decay_rate: float = 0.003) -> float:
    """
    时间衰减系数 = e^(-decay_rate * days_old)
    今天: 1.0 | 30天前: ~0.91 | 365天前: ~0.33 | 2年前: ~0.11
    """
    try:
        ts = datetime.datetime.strptime(timestamp_str, "%Y-%m-%d")
        days = (datetime.datetime.now() - ts).days
        return math.exp(-decay_rate * days)
    except:
        return 0.5

def rerank(results: dict, top_k: int = 5) -> list:
    """语义分数 * 时间衰减 * 质量(likes)加权 → 重排"""
    docs = results["documents"][0]
    metas = results["metadatas"][0]
    distances = results["distances"][0]  # cosine distance, 越小越好

    scored = []
    for doc, meta, dist in zip(docs, metas, distances):
        semantic_score = 1 - dist  # 转为相似度
        time_weight = freshness_score(meta.get("timestamp", "2023-01-01"))
        likes_weight = min(1.0, meta.get("likes", 0) / 500)  # likes 归一化
        
        final_score = semantic_score * 0.6 + time_weight * 0.3 + likes_weight * 0.1
        
        scored.append({
            "question": meta["question"],
            "context": meta.get("context", ""),
            "source_url": meta["source_url"],
            "company": meta["company"],
            "domain_l2": meta["domain_l2"],
            "timestamp": meta["timestamp"],
            "likes": meta.get("likes", 0),
            "topic_tags": meta.get("topic_tags", ""),
            "difficulty": meta.get("difficulty", 3),
            "semantic_score": round(semantic_score, 3),
            "time_weight": round(time_weight, 3),
            "final_score": round(final_score, 3)
        })
    
    scored.sort(key=lambda x: x["final_score"], reverse=True)
    return scored[:top_k]

# ----------- RAG 生成 -----------
SYSTEM_PROMPT = """你是{company}·{domain_l2}领域拥有10年招聘经验的资深面试官，深度参与过该公司的面试流程设计。

【近期真实面试题（来自候选人真实反馈，按时效性和相关度排序）】
{retrieved_context}

【回答要求】
1. 针对用户问题，给出结构化的备考建议
2. 优先引用上述真实题目，并标注"来源:牛客 {timestamp} · {likes}赞"
3. 指出该公司在该岗位的特殊考察偏好和出题规律
4. 输出格式：
   - 高频考点 Top3（带出现频率判断）
   - 近期真题（含来源和时间）
   - 核心备考建议（3条具体可操作的建议）
5. 如果检索到的题目较少，明确说明"该岗位数据有限，以下为参考"
6. 禁止编造未在上述资料中出现的题目"""

def format_retrieved(chunks: list) -> str:
    lines = []
    for i, c in enumerate(chunks, 1):
        difficulty_map = {1:"基础", 2:"中等", 3:"进阶", 4:"难", 5:"系统设计"}
        diff = difficulty_map.get(c["difficulty"], "中等")
        lines.append(
            f"[题目{i}] 难度:{diff} | 来源:牛客 {c['timestamp']} · {c['likes']}赞\n"
            f"Q: {c['question']}\n"
            f"{'补充: ' + c['context'] if c['context'] else ''}\n"
            f"标签: {c['topic_tags']}\n"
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

    # 阶段一：语义检索（带公司/岗位过滤）
    print(f"\n⚡ 阶段1: 向量检索...")
    query_text = f"{company} {domain_l2} {user_question}"
    
    # 先尝试带公司过滤
    where_filter = {"company": company} if company else None
    
    results = collection.query(
        query_texts=[query_text],
        n_results=min(15, total),
        where=where_filter,
        include=["documents", "metadatas", "distances"]
    )
    
    n_found = len(results["documents"][0])
    print(f"   公司精确匹配: {n_found} 条")
    
    # 如果结果太少，放宽到全库搜索
    if n_found < 3:
        print(f"   ⚠️  结果不足，扩展到全库搜索...")
        results = collection.query(
            query_texts=[query_text],
            n_results=min(15, total),
            include=["documents", "metadatas", "distances"]
        )
        n_found = len(results["documents"][0])
        print(f"   全库匹配: {n_found} 条")

    # 阶段二：时间衰减重排
    print(f"\n⚡ 阶段2: 时间衰减重排...")
    top_chunks = rerank(results, top_k=5)
    
    print(f"   Top {len(top_chunks)} 题目（重排后）:")
    for i, c in enumerate(top_chunks, 1):
        print(f"   {i}. [{c['timestamp']}] {c['question'][:60]}...")
        print(f"      语义:{c['semantic_score']} · 时效:{c['time_weight']} · 综合:{c['final_score']}")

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
