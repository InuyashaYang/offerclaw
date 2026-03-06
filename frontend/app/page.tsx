'use client'
import { useState, useEffect, useRef } from 'react'
import ReactMarkdown from 'react-markdown'

/* ── 类型 ─────────────────────────────────────────── */
interface Source {
  post_id: string; title: string; source_url: string
  timestamp: string; likes: number; platform: string
  relevant_questions: string[]
}
interface SearchResult {
  answer: string; sources: Source[]
  total_chunks: number
  data_quality: 'rich' | 'sparse' | 'empty'
  domain: string
}

/* ── 示例 ────────────────────────────────────────── */
const EXAMPLES = [
  { company: '字节跳动', job_title: '研发工程师', direction: '后端' },
  { company: '高盛',     job_title: '量化研究员', direction: '' },
  { company: '麦肯锡',   job_title: '咨询顾问',   direction: '战略' },
  { company: '宝洁',     job_title: '品牌运营',   direction: '校招' },
  { company: '腾讯',     job_title: '产品经理',   direction: 'AI' },
]

/* ── 来源 Badge ──────────────────────────────────── */
function PlatformBadge({ platform }: { platform: string }) {
  return platform === 'xiaohongshu'
    ? <span className="text-xs px-2 py-0.5 rounded-full bg-red-50 text-red-500 font-medium">小红书</span>
    : <span className="text-xs px-2 py-0.5 rounded-full bg-orange-50 text-orange-600 font-medium">牛客网</span>
}

/* ── 爬取进度条 ───────────────────────────────────── */
function CrawlProgress({
  company, domain, onDone, onFail
}: { company: string; domain: string; onDone: () => void; onFail: (msg: string) => void }) {
  const [status, setStatus] = useState('正在启动爬虫...')
  const [pct, setPct] = useState(8)
  const [taskId, setTaskId] = useState('')
  const timer = useRef<any>()
  const started = useRef(false)

  useEffect(() => {
    if (started.current) return
    started.current = true
    fetch('/api/crawl', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ company, job_title: domain, direction: '' }),
    })
      .then(r => r.json())
      .then(d => {
        if (!d.task_id) { onFail('爬取启动失败，请稍后重试'); return }
        setTaskId(d.task_id)
        setStatus(`正在搜索「${company} · ${domain}」面经...`)
        setPct(20)
      })
      .catch(() => onFail('无法连接服务器，请确认后端已启动'))
  }, [])

  useEffect(() => {
    if (!taskId) return
    timer.current = setInterval(async () => {
      try {
        const r = await fetch(`/api/crawl/${taskId}`)
        const d = await r.json()
        const n = d.posts_found ?? 0
        if (d.status === 'running') {
          setStatus(`已找到 ${n} 篇面经，正在提取题目...`)
          setPct(Math.min(85, 20 + n * 4))
        }
        if (d.status === 'done') {
          clearInterval(timer.current)
          if (n === 0) {
            onFail(`未找到「${company} · ${domain}」相关面经，可以换个关键词试试`)
          } else {
            setStatus(`✅ 找到 ${n} 篇面经，生成解析中...`)
            setPct(100)
            setTimeout(onDone, 800)
          }
        }
        if (d.status === 'failed') {
          clearInterval(timer.current)
          onFail(d.error || '爬取失败，请稍后重试')
        }
      } catch {
        clearInterval(timer.current)
        onFail('服务连接中断，请检查后端是否运行')
      }
    }, 2500)
    return () => clearInterval(timer.current)
  }, [taskId])

  return (
    <div className="mt-5 bg-blue-50 border border-blue-100 rounded-xl p-5">
      <div className="flex items-center gap-3 mb-3">
        <div className="w-4 h-4 border-2 border-primary border-t-transparent rounded-full animate-spin flex-shrink-0" />
        <p className="text-sm text-gray-700">{status}</p>
      </div>
      <div className="bg-blue-100 rounded-full h-1.5">
        <div className="bg-primary h-1.5 rounded-full transition-all duration-700"
          style={{ width: `${pct}%` }} />
      </div>
      <p className="text-xs text-gray-400 mt-2">首次搜索需要 1-3 分钟，后续查询秒级响应</p>
    </div>
  )
}

/* ── 主页面 ──────────────────────────────────────── */
export default function HomePage() {
  const [company,   setCompany]   = useState('')
  const [jobTitle,  setJobTitle]  = useState('')   // 职位，如"产品经理"
  const [direction, setDirection] = useState('')   // 方向，如"AI"
  const [question,  setQuestion]  = useState('')

  // phase: idle → searching → crawling → done | error
  const [phase,  setPhase]  = useState<'idle'|'searching'|'crawling'|'done'|'error'>('idle')
  const [result, setResult] = useState<SearchResult | null>(null)
  const [error,  setError]  = useState('')
  const [shareStatus, setShareStatus] = useState<'idle' | 'copied' | 'failed'>('idle')

  // 当前组合的岗位标签
  const combinedDomain = [direction.trim(), jobTitle.trim()].filter(Boolean).join('')

  async function doSearch() {
    if (!company.trim() || !jobTitle.trim()) return
    setPhase('searching'); setError(''); setResult(null)
    try {
      const res = await fetch('/api/search', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          company: company.trim(),
          job_title: jobTitle.trim(),
          direction: direction.trim(),
          question: question.trim(),
          top_k: 10,
        }),
      })
      const data: SearchResult = await res.json()

      if (!res.ok) {
        throw new Error((data as any).detail || '请求失败')
      }

      if (data.data_quality === 'empty') {
        // 完全没数据 → 直接进爬取
        setPhase('crawling')
        return
      }

      setResult(data)
      setPhase('done')

      // sparse：有少量数据，先展示，同时后台补充爬取
      if (data.data_quality === 'sparse') {
        fetch('/api/crawl', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ company: company.trim(), job_title: jobTitle.trim(), direction: direction.trim() }),
        }).catch(() => {})
      }
    } catch (e: any) {
      setError(e.message)
      setPhase('error')
    }
  }

  async function shareSummary() {
    if (!result?.answer) return
    try {
      await navigator.clipboard.writeText(result.answer)
      setShareStatus('copied')
      setTimeout(() => setShareStatus('idle'), 1500)
    } catch {
      setShareStatus('failed')
      setTimeout(() => setShareStatus('idle'), 1500)
    }
  }

  function fillExample(ex: typeof EXAMPLES[0]) {
    setCompany(ex.company); setJobTitle(ex.job_title); setDirection(ex.direction)
    setQuestion(''); setPhase('idle'); setResult(null); setError('')
  }

  const canSubmit = company.trim() && jobTitle.trim() && phase === 'idle'

  return (
    <div className="max-w-2xl mx-auto px-4 py-10">

      {/* Hero */}
      <div className="text-center mb-8">
        <h1 className="text-4xl font-bold text-gray-900 mb-2">面经爪 🐾</h1>
        <p className="text-gray-500">输入任意公司和岗位，AI 实时抓取真实面经 · 生成结构化真题解析</p>
        <p className="text-xs text-gray-400 mt-1">覆盖互联网 · 金融 · 咨询 · 快消 · 全行业全岗位</p>
      </div>

      {/* 搜索卡片 */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6 space-y-4">

        {/* 第一行：公司 */}
        <div>
          <label className="block text-xs font-medium text-gray-500 mb-1.5">
            目标公司 <span className="text-red-400">*</span>
          </label>
          <input type="text" value={company}
            onChange={e => { setCompany(e.target.value); setPhase('idle') }}
            placeholder="如：字节跳动、高盛、麦肯锡、宝洁..."
            className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
          />
        </div>

        {/* 第二行：职位 + 方向，合并显示 */}
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label className="text-xs font-medium text-gray-500">
              岗位 <span className="text-red-400">*</span>
            </label>
            {combinedDomain && (
              <span className="text-xs text-primary bg-blue-50 px-2 py-0.5 rounded-full">
                搜索：{combinedDomain}
              </span>
            )}
          </div>
          <div className="flex gap-2">
            <input type="text" value={jobTitle}
              onChange={e => { setJobTitle(e.target.value); setPhase('idle') }}
              placeholder="职位，如：产品经理"
              className="flex-1 border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
            />
            <input type="text" value={direction}
              onChange={e => { setDirection(e.target.value); setPhase('idle') }}
              placeholder="方向（选填），如：AI"
              className="flex-1 border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
            />
          </div>
          <p className="text-xs text-gray-400 mt-1">
            方向会拼在职位前面：AI + 产品经理 → <b>AI产品经理</b>
          </p>
        </div>

        {/* 第三行：追问（选填） */}
        <div>
          <label className="block text-xs font-medium text-gray-500 mb-1.5">
            想问什么 <span className="text-gray-300">（选填，默认列出最近真题）</span>
          </label>
          <input type="text" value={question}
            onChange={e => setQuestion(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && canSubmit && doSearch()}
            placeholder="如：系统设计怎么考？最近真题有哪些？"
            className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
          />
        </div>

        {/* 示例 */}
        <div className="flex flex-wrap gap-2 pt-1">
          <span className="text-xs text-gray-400 self-center">快速填入：</span>
          {EXAMPLES.map((ex, i) => (
            <button key={i} onClick={() => fillExample(ex)}
              className="text-xs px-2.5 py-1 rounded-full border border-gray-200 text-gray-500 hover:border-primary hover:text-primary transition-colors">
              {ex.company}·{[ex.direction, ex.job_title].filter(Boolean).join('')}
            </button>
          ))}
        </div>

        {/* 提交 */}
        <button onClick={doSearch} disabled={!canSubmit}
          className="w-full bg-primary text-white rounded-xl py-3 font-medium text-sm hover:bg-primary-hover transition-colors disabled:opacity-40 disabled:cursor-not-allowed mt-2">
          {phase === 'searching' ? '🔍 查询中...' : '🔍 查找真题 & 解析'}
        </button>
      </div>

      {/* 爬取进度（empty 时） */}
      {phase === 'crawling' && (
        <CrawlProgress company={company.trim()} domain={combinedDomain} onDone={doSearch} onFail={(msg) => { setError(msg); setPhase("error") }} />
      )}

      {/* 搜索中骨架屏 */}
      {phase === 'searching' && (
        <div className="mt-6 space-y-4">
          <div className="bg-white rounded-xl border-l-4 border-primary shadow-sm p-5">
            <div className="flex items-center justify-between mb-4">
              <div className="h-4 w-32 skeleton" />
              <div className="h-3 w-28 skeleton" />
            </div>
            <div className="space-y-2">
              <div className="h-3 w-full skeleton" />
              <div className="h-3 w-11/12 skeleton" />
              <div className="h-3 w-9/12 skeleton" />
              <div className="h-3 w-10/12 skeleton" />
            </div>
          </div>
          <div className="bg-white rounded-xl border border-gray-100 p-4">
            <div className="h-4 w-40 skeleton mb-3" />
            <div className="space-y-2">
              <div className="h-14 w-full skeleton" />
              <div className="h-14 w-full skeleton" />
            </div>
          </div>
        </div>
      )}

      {/* 错误 */}
      {phase === 'error' && (
        <div className="mt-5 bg-red-50 border border-red-100 rounded-xl p-4 text-sm text-red-600 flex items-center justify-between">
          <span>❌ {error}</span>
          <button onClick={() => setPhase('idle')} className="underline ml-3">重试</button>
        </div>
      )}

      {/* 结果 */}
      {phase === 'done' && result && (
        <div className="mt-6 space-y-5">

          {/* sparse 提示：正在后台补充 */}
          {result.data_quality === 'sparse' && (
            <div className="flex items-center gap-2 text-xs text-blue-600 bg-blue-50 rounded-lg px-3 py-2">
              <div className="w-3 h-3 border border-blue-400 border-t-transparent rounded-full animate-spin flex-shrink-0" />
              现有数据较少，已在后台爬取更多「{result.domain}」面经，下次查询将更完整
            </div>
          )}

          {/* AI 真题解析 */}
          <div className="bg-white rounded-xl border-l-4 border-primary shadow-sm p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="font-semibold text-gray-800">🤖 真题解析</h2>
              <div className="flex items-center gap-2">
                <span className="text-xs text-gray-400">来源于 {result.total_chunks} 条真实面经</span>
                <button
                  onClick={shareSummary}
                  className="text-xs px-2.5 py-1 rounded-full border border-gray-200 text-gray-500 hover:text-primary hover:border-primary transition-colors"
                >
                  分享
                </button>
              </div>
            </div>
            <div className="text-sm text-gray-700 leading-relaxed break-words space-y-2">
              <ReactMarkdown>{result.answer}</ReactMarkdown>
            </div>
            {shareStatus === 'copied' && <p className="text-xs text-green-600 mt-3">已复制摘要到剪贴板</p>}
            {shareStatus === 'failed' && <p className="text-xs text-red-500 mt-3">复制失败，请手动复制</p>}
          </div>

          {/* 引用来源 */}
          {result.sources.length > 0 && (
            <div>
              <h3 className="text-sm font-semibold text-gray-600 mb-2.5">
                📎 参考面经（{result.sources.length} 篇）
              </h3>
              <div className="space-y-2">
                {result.sources.map(src => (
                  <div
                    key={src.post_id}
                    className="relative bg-white rounded-xl border border-gray-100 p-4 hover:shadow-md transition-all"
                  >
                    <span className="absolute top-3 right-3 text-xs px-2 py-0.5 rounded-full bg-pink-50 text-pink-600">
                      ❤️ {src.likes}
                    </span>
                    <div className="flex items-start justify-between gap-2 pr-14">
                      <p className="text-sm font-medium text-gray-800 line-clamp-2 flex-1">{src.title}</p>
                      <PlatformBadge platform={src.platform} />
                    </div>
                    <div className="flex gap-3 mt-1.5 text-xs text-gray-400">
                      <span>{src.timestamp}</span>
                    </div>
                    {src.relevant_questions.slice(0, 2).map((q, i) => (
                      <p key={i} className="text-xs text-gray-500 mt-1 truncate">· {q}</p>
                    ))}
                    <a
                      href={src.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex mt-3 text-xs text-primary hover:text-primary-hover underline underline-offset-2"
                    >
                      查看原文
                    </a>
                  </div>
                ))}
              </div>
            </div>
          )}

          <button onClick={() => { setPhase('idle'); setResult(null) }}
            className="text-xs text-gray-400 hover:text-gray-600 underline">
            重新搜索
          </button>
        </div>
      )}
    </div>
  )
}
