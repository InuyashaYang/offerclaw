'use client'
import { useState, useEffect } from 'react'
import Link from 'next/link'

const COMPANIES = ['全部', '字节跳动', '阿里巴巴', '腾讯', '美团', '华为', '百度', '京东']
const DOMAINS   = ['全部', '后端研发', '前端研发', '算法工程师', '数据分析', '产品经理']

interface Post {
  post_id: string
  title: string
  company: string
  domain: string
  source_platform: string
  likes: number
  timestamp: string
  source_url: string
}

function PlatformBadge({ platform }: { platform: string }) {
  if (platform === 'xiaohongshu')
    return <span className="text-xs px-2 py-0.5 rounded-full bg-red-50 text-red-500">小红书</span>
  return <span className="text-xs px-2 py-0.5 rounded-full bg-orange-50 text-orange-600">牛客</span>
}

export default function PostsPage() {
  const [company, setCompany] = useState('全部')
  const [domain,  setDomain]  = useState('全部')
  const [posts,   setPosts]   = useState<Post[]>([])
  const [page,    setPage]    = useState(1)
  const [loading, setLoading] = useState(false)

  async function fetchPosts(c: string, d: string, p: number) {
    setLoading(true)
    try {
      const params = new URLSearchParams({ page: String(p), page_size: '18' })
      if (c !== '全部') params.set('company', c)
      if (d !== '全部') params.set('domain', d)
      const res  = await fetch(`/api/posts?${params}`)
      const data = await res.json()
      setPosts(data.posts ?? [])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { fetchPosts(company, domain, page) }, [company, domain, page])

  function changeFilter(newCompany: string, newDomain: string) {
    setCompany(newCompany); setDomain(newDomain); setPage(1)
  }

  return (
    <div className="max-w-5xl mx-auto px-4 py-8">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">面经广场</h1>

      {/* 公司筛选 */}
      <div className="flex gap-2 overflow-x-auto pb-2 mb-3 scrollbar-hide">
        {COMPANIES.map(c => (
          <button
            key={c}
            onClick={() => changeFilter(c, domain)}
            className={`whitespace-nowrap px-4 py-1.5 rounded-full text-sm transition-colors ${
              company === c
                ? 'bg-primary text-white'
                : 'bg-white text-gray-600 border border-gray-200 hover:border-primary hover:text-primary'
            }`}
          >
            {c}
          </button>
        ))}
      </div>

      {/* 岗位筛选 */}
      <div className="flex gap-2 overflow-x-auto pb-3 mb-6 scrollbar-hide">
        {DOMAINS.map(d => (
          <button
            key={d}
            onClick={() => changeFilter(company, d)}
            className={`whitespace-nowrap px-4 py-1.5 rounded-full text-sm transition-colors ${
              domain === d
                ? 'bg-gray-800 text-white'
                : 'bg-white text-gray-600 border border-gray-200 hover:border-gray-400'
            }`}
          >
            {d}
          </button>
        ))}
      </div>

      {/* 列表 */}
      {loading ? (
        <div className="text-center py-20 text-gray-400">加载中...</div>
      ) : posts.length === 0 ? (
        <div className="text-center py-20 text-gray-400">
          <p className="text-4xl mb-3">🐾</p>
          <p>暂无面经数据</p>
          <p className="text-sm mt-1">可在首页触发爬取</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {posts.map(post => (
            <Link
              key={post.post_id}
              href={`/posts/${post.post_id}`}
              className="bg-white rounded-xl border border-gray-100 p-4 hover:shadow-md transition-shadow block"
            >
              <h3 className="font-medium text-gray-800 text-sm line-clamp-2 mb-3 leading-snug">
                {post.title}
              </h3>
              <div className="flex flex-wrap gap-1.5 mb-3">
                <span className="text-xs px-2 py-0.5 rounded-full bg-blue-50 text-primary">
                  {post.company}
                </span>
                <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 text-gray-500">
                  {post.domain}
                </span>
              </div>
              <div className="flex items-center justify-between text-xs text-gray-400">
                <div className="flex items-center gap-2">
                  <span>{post.timestamp}</span>
                  <span>❤️ {post.likes}</span>
                </div>
                <PlatformBadge platform={post.source_platform} />
              </div>
            </Link>
          ))}
        </div>
      )}

      {/* 分页 */}
      {!loading && posts.length > 0 && (
        <div className="flex justify-center gap-3 mt-8">
          <button
            onClick={() => setPage(p => Math.max(1, p - 1))}
            disabled={page === 1}
            className="px-4 py-2 rounded-lg border border-gray-200 text-sm text-gray-600 hover:border-primary hover:text-primary disabled:opacity-40 transition-colors"
          >
            ← 上一页
          </button>
          <span className="px-4 py-2 text-sm text-gray-500">第 {page} 页</span>
          <button
            onClick={() => setPage(p => p + 1)}
            disabled={posts.length < 18}
            className="px-4 py-2 rounded-lg border border-gray-200 text-sm text-gray-600 hover:border-primary hover:text-primary disabled:opacity-40 transition-colors"
          >
            下一页 →
          </button>
        </div>
      )}
    </div>
  )
}
