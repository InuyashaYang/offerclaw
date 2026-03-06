'use client'

import Link from 'next/link'
import { useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'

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

function PlatformBadge({ platform }: { platform: string }) {
  return platform === 'xiaohongshu'
    ? <span className="text-xs px-2 py-0.5 rounded-full bg-red-50 text-red-500 font-medium">小红书</span>
    : <span className="text-xs px-2 py-0.5 rounded-full bg-orange-50 text-orange-600 font-medium">牛客网</span>
}

export default function PostDetailPage({ params }: { params: { id: string } }) {
  const [post, setPost] = useState<Post | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let mounted = true

    async function loadPost() {
      try {
        const res = await fetch(`/api/posts/${params.id}`)
        if (!mounted) return
        if (!res.ok) {
          setPost(null)
          return
        }
        const data: Post = await res.json()
        setPost(data)
      } catch {
        if (mounted) setPost(null)
      } finally {
        if (mounted) setLoading(false)
      }
    }

    loadPost()
    return () => { mounted = false }
  }, [params.id])

  if (loading) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-8">
        <div className="h-5 w-24 skeleton mb-6" />
        <div className="h-8 w-10/12 skeleton mb-4" />
        <div className="h-4 w-8/12 skeleton mb-8" />
        <div className="space-y-2">
          <div className="h-3 w-full skeleton" />
          <div className="h-3 w-11/12 skeleton" />
          <div className="h-3 w-10/12 skeleton" />
          <div className="h-3 w-9/12 skeleton" />
        </div>
      </div>
    )
  }

  if (!post) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-16 text-center">
        <p className="text-gray-500">帖子不存在或加载失败</p>
        <Link href="/posts" className="mt-4 inline-block text-primary hover:underline text-sm">
          ← 返回
        </Link>
      </div>
    )
  }

  return (
    <div className="max-w-3xl mx-auto px-4 py-8">
      <Link href="/posts" className="inline-flex mb-5 text-sm text-gray-500 hover:text-primary transition-colors">
        ← 返回
      </Link>

      <h1 className="text-2xl font-bold text-gray-900 leading-snug mb-4">
        {post.title}
      </h1>

      <div className="flex flex-wrap items-center gap-2 mb-6 pb-6 border-b border-gray-100">
        <PlatformBadge platform={post.source_platform} />
        <span className="text-xs text-gray-400">{post.timestamp}</span>
        <span className="text-xs text-gray-400">❤️ {post.likes}</span>
        <span className="text-xs px-2.5 py-1 rounded-full bg-blue-50 text-primary font-medium">
          {post.company}
        </span>
        <span className="text-xs px-2.5 py-1 rounded-full bg-gray-100 text-gray-600">
          {post.domain}
        </span>
      </div>

      <div className="text-sm text-gray-700 leading-8 break-words space-y-2">
        <ReactMarkdown>{post.content}</ReactMarkdown>
      </div>

      <div className="mt-10 pt-6 border-t border-gray-100">
        <a
          href={post.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-sm bg-primary text-white px-4 py-2 rounded-lg hover:bg-primary-hover transition-colors"
        >
          查看原文 →
        </a>
      </div>
    </div>
  )
}
