import Link from 'next/link'

interface Post {
  post_id: string
  title: string
  content: string
  company: string
  domain: string
  source_platform: string
  source_url: string
  likes: number
  timestamp: string
  job_level: string
}

async function getPost(id: string): Promise<Post | null> {
  try {
    const res = await fetch(`http://localhost:8000/posts/${id}`, { cache: 'no-store' })
    if (!res.ok) return null
    return res.json()
  } catch {
    return null
  }
}

export default async function PostDetailPage({ params }: { params: { id: string } }) {
  const post = await getPost(params.id)

  if (!post) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-16 text-center">
        <p className="text-4xl mb-3">🐾</p>
        <p className="text-gray-500">帖子不存在或加载失败</p>
        <Link href="/posts" className="mt-4 inline-block text-primary hover:underline text-sm">
          ← 返回面经广场
        </Link>
      </div>
    )
  }

  const isXhs = post.source_platform === 'xiaohongshu'

  return (
    <div className="max-w-3xl mx-auto px-4 py-8">
      {/* 面包屑 */}
      <nav className="text-xs text-gray-400 mb-4 flex items-center gap-1">
        <Link href="/" className="hover:text-primary">首页</Link>
        <span>/</span>
        <Link href="/posts" className="hover:text-primary">面经广场</Link>
        <span>/</span>
        <span className="text-gray-600 truncate max-w-xs">{post.title}</span>
      </nav>

      {/* 标题 */}
      <h1 className="text-2xl font-bold text-gray-900 leading-snug mb-4">
        {post.title}
      </h1>

      {/* 元信息 */}
      <div className="flex flex-wrap items-center gap-2 mb-6 pb-6 border-b border-gray-100">
        <span className="text-xs px-2.5 py-1 rounded-full bg-blue-50 text-primary font-medium">
          {post.company}
        </span>
        <span className="text-xs px-2.5 py-1 rounded-full bg-gray-100 text-gray-600">
          {post.domain}
        </span>
        <span className="text-xs px-2.5 py-1 rounded-full bg-gray-100 text-gray-600">
          {post.job_level}
        </span>
        {isXhs ? (
          <span className="text-xs px-2.5 py-1 rounded-full bg-red-50 text-red-500">小红书</span>
        ) : (
          <span className="text-xs px-2.5 py-1 rounded-full bg-orange-50 text-orange-600">牛客网</span>
        )}
        <span className="text-xs text-gray-400">{post.timestamp}</span>
        <span className="text-xs text-gray-400">❤️ {post.likes}</span>
      </div>

      {/* 正文 */}
      <div className="text-sm text-gray-700 leading-8 whitespace-pre-wrap break-words">
        {post.content}
      </div>

      {/* 底部操作 */}
      <div className="mt-10 pt-6 border-t border-gray-100 flex items-center justify-between">
        <Link
          href="/posts"
          className="text-sm text-gray-500 hover:text-primary transition-colors"
        >
          ← 返回面经广场
        </Link>
        <a
          href={post.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-sm bg-primary text-white px-4 py-2 rounded-lg hover:bg-primary-hover transition-colors"
        >
          查看原帖 →
        </a>
      </div>
    </div>
  )
}
