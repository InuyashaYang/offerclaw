import type { Metadata } from 'next'
import Link from 'next/link'
import './globals.css'

export const metadata: Metadata = {
  title: '面经爪 🐾 · 大厂面试真题库',
  description: '面经爪汇聚大厂真实面试真题与高频追问，支持按公司与岗位检索，快速定位备考重点。',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh">
      <body>
        {/* 顶部导航 */}
        <nav className="fixed top-0 left-0 right-0 z-50 bg-white border-b border-gray-100 shadow-sm">
          <div className="max-w-5xl mx-auto px-4 h-14 flex items-center justify-between">
            <Link href="/" className="flex items-center gap-2 font-bold text-lg text-gray-900">
              <span>🐾</span>
              <span>面经爪</span>
              <span className="text-xs font-normal text-gray-400 hidden sm:inline">OfferClaw</span>
            </Link>
            <div className="flex items-center gap-6 text-sm">
              <Link href="/" className="text-gray-600 hover:text-primary transition-colors">
                AI 问答
              </Link>
              <Link href="/posts" className="text-gray-600 hover:text-primary transition-colors">
                面经广场
              </Link>
            </div>
          </div>
        </nav>
        {/* 内容区（顶部留出导航高度）*/}
        <main className="pt-14 min-h-screen">
          {children}
        </main>
      </body>
    </html>
  )
}
