import { apiUrl } from './lib/api'
import { useEffect, useMemo, useState } from 'react'
import {
  Activity, ArrowDownRight, ArrowUpRight, BarChart3, Bell,
  CheckCircle2, ChevronDown, Clock3, Code2,
  Database, Gauge, GitBranch, LayoutDashboard,
  Menu, Network, Search, Server, Settings2, ShieldCheck,
  Sparkles, Terminal, X, Zap,
} from 'lucide-react'
import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from 'recharts'
import './App.css'
import SQLiteAnalyzer from './SQLiteAnalyzer'

type Page = 'Overview' | 'Benchmarks' | 'Investigation' | 'SQLite Analyzer' | 'Architecture'

type BenchmarkSide = {
  median_execution_ms: number
  result_count: number
}

type BenchmarkReport = {
  without_index: BenchmarkSide
  with_index: BenchmarkSide
  median_time_reduction_percent: number
  candidate_index: { name: string; columns: string[] }
  warmup_runs: number
  measured_runs: number
  result_validation: string
  generated_at: string
  cutoff: string
}

type DemoResponse = {
  mode: string
  benchmark_status: string
  benchmark_is_current: boolean
  warning: string | null
  current_workload_cutoff: string
  report: BenchmarkReport
}

const navigation: { label: Page; icon: typeof LayoutDashboard; group: string }[] = [
  { label: 'Overview', icon: LayoutDashboard, group: 'WORKSPACE' },
  { label: 'Benchmarks', icon: BarChart3, group: 'WORKSPACE' },
  { label: 'Investigation', icon: Search, group: 'ANALYSIS' },
  { label: 'SQLite Analyzer', icon: Database, group: 'ANALYSIS' },
  { label: 'Architecture', icon: Network, group: 'SYSTEM' },
]

function formatDate(value?: string) {
  if (!value) return 'Not available'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

function App() {
  const [page, setPage] = useState<Page>('Overview')
  const [demo, setDemo] = useState<DemoResponse | null>(null)
  const [apiStatus, setApiStatus] = useState<'checking' | 'online' | 'offline'>('checking')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [mobileMenu, setMobileMenu] = useState(false)

  useEffect(() => {
    let active = true

    async function loadData() {
      setLoading(true)
      setError('')
      try {
        const [healthResponse, demoResponse] = await Promise.all([
          fetch(apiUrl('/health')),
          fetch(apiUrl('/api/demo')),
        ])

        if (!healthResponse.ok) throw new Error('Backend health check failed.')
        if (!demoResponse.ok) throw new Error('Could not load benchmark report.')

        const data = await demoResponse.json() as DemoResponse
        if (!active) return

        setApiStatus('online')
        setDemo(data)
      } catch (err) {
        if (!active) return
        setApiStatus('offline')
        setError(err instanceof Error ? err.message : 'Unable to connect to the API.')
      } finally {
        if (active) setLoading(false)
      }
    }

    void loadData()
    return () => { active = false }
  }, [])

  const chartData = useMemo(() => {
    if (!demo) return []
    return [
      { configuration: 'Without index', time: demo.report.without_index.median_execution_ms },
      { configuration: 'With index', time: demo.report.with_index.median_execution_ms },
    ]
  }, [demo])

  const reduction = demo?.report.median_time_reduction_percent ?? 0
  const report = demo?.report

  function navigate(nextPage: Page) {
    setPage(nextPage)
    setMobileMenu(false)
  }

  return (
    <div className="app-shell">
      {mobileMenu && <button className="mobile-scrim" onClick={() => setMobileMenu(false)} aria-label="Close menu" />}

      <aside className={`sidebar ${mobileMenu ? 'sidebar-open' : ''}`}>
        <div className="brand">
          <div className="brand-mark"><Search size={21} strokeWidth={2.4} /></div>
          <div>
            <div className="brand-name">QUERY<span>SHERLOCK</span></div>
            <div className="brand-caption">DATABASE INTELLIGENCE</div>
          </div>
          <button className="icon-button sidebar-close" onClick={() => setMobileMenu(false)} aria-label="Close navigation"><X size={18} /></button>
        </div>

        <div className="workspace-switcher">
          <div className="workspace-icon"><Database size={17} /></div>
          <div className="workspace-copy">
            <span>Workspace</span>
            <strong>Default environment</strong>
          </div>
          <ChevronDown size={15} className="muted-icon" />
        </div>

        {['WORKSPACE', 'ANALYSIS', 'SYSTEM'].map((group) => (
          <div className="nav-group" key={group}>
            <div className="nav-label">{group}</div>
            {navigation.filter((item) => item.group === group).map((item) => {
              const Icon = item.icon
              return (
                <button
                  key={item.label}
                  className={`nav-link ${page === item.label ? 'active' : ''}`}
                  onClick={() => navigate(item.label)}
                >
                  <Icon size={17} />
                  <span>{item.label}</span>
                  {item.label === 'Overview' && <span className="nav-indicator" />}
                </button>
              )
            })}
          </div>
        ))}

        <div className="sidebar-bottom">
          <div className="safety-card">
            <div className="safety-icon"><ShieldCheck size={17} /></div>
            <div>
              <strong>Safety first</strong>
              <p>Read-only diagnostics. No automatic production changes.</p>
            </div>
          </div>
          <a className="github-link" href="https://github.com/utkarsh-0106/QUERYSHERLOCK" target="_blank" rel="noreferrer">
            <GitBranch size={16} /> GitHub repository <ArrowUpRight size={14} />
          </a>
          <div className="user-row">
            <div className="avatar">QS</div>
            <div className="user-copy"><strong>QUERYSHERLOCK</strong><span>Performance engine</span></div>
            <Settings2 size={17} className="muted-icon" />
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button className="icon-button mobile-menu-button" onClick={() => setMobileMenu(true)} aria-label="Open navigation"><Menu size={20} /></button>
            <div className="breadcrumb">Workspace <span>/</span> <strong>{page}</strong></div>
          </div>
          <div className="topbar-right">
            <div className={`connection-pill ${apiStatus}`}>
              <span className="status-dot" />
              {apiStatus === 'checking' ? 'Connecting' : apiStatus === 'online' ? 'API connected' : 'API offline'}
            </div>
            <a className="top-link" href="/docs" target="_blank" rel="noreferrer"><Code2 size={16} /> API Docs</a>
            <button className="icon-button notification-button" aria-label="Notifications"><Bell size={18} /><i /></button>
            <div className="top-avatar">U</div>
          </div>
        </header>

        <div className="page-content">
          <div className="page-heading">
            <div>
              <div className="eyebrow"><span className="eyebrow-line" /> DATABASE PERFORMANCE INTELLIGENCE</div>
              <h1>{page === 'Overview' ? 'Performance overview' : page}</h1>
              <p className="page-subtitle">
                {page === 'Overview' && 'A clear picture of query performance, benchmark evidence and database health.'}
                {page === 'Benchmarks' && 'Compare controlled execution measurements and inspect optimization evidence.'}
                {page === 'Investigation' && 'Diagnose query behavior using workload statistics and execution-plan evidence.'}
                {page === 'SQLite Analyzer' && 'Explore the SQLite investigation and isolated index benchmarking engine.'}
                {page === 'Architecture' && 'Understand how QUERYSHERLOCK collects, analyzes and validates database evidence.'}
              </p>
            </div>
            {page !== 'SQLite Analyzer' && <div className="heading-actions">
              <span className="historical-tag"><Clock3 size={13} /> Historical demo</span>
              <button className="refresh-button" onClick={() => window.location.reload()}><Activity size={15} /> Refresh data</button>
            </div>}
          </div>

          {error && (
            <div className="error-banner">
              <Server size={18} />
              <div><strong>Backend connection unavailable</strong><span>{error} Start FastAPI on port 8000 and check the Vite proxy configuration.</span></div>
            </div>
          )}

          {page === 'Overview' && (
            <>
              {demo?.warning && <div className="warning-banner"><div className="warning-symbol">!</div><div><strong>Historical benchmark — not a live investigation</strong><span>{demo.warning}</span></div></div>}

              <section className="metric-grid">
                <MetricCard icon={Gauge} label="Baseline execution" value={report ? `${report.without_index.median_execution_ms.toFixed(3)} ms` : '—'} detail="Median · without candidate index" tone="blue" />
                <MetricCard icon={Zap} label="Optimized execution" value={report ? `${report.with_index.median_execution_ms.toFixed(3)} ms` : '—'} detail="Median · with candidate index" tone="green" />
                <MetricCard icon={ArrowDownRight} label="Time reduction" value={report ? `${reduction.toFixed(2)}%` : '—'} detail="Controlled benchmark comparison" tone="green" />
                <MetricCard icon={CheckCircle2} label="Result validation" value={report?.result_validation === 'passed' ? 'Passed' : report ? report.result_validation : '—'} detail="Result equivalence checked" tone="purple" />
              </section>

              <section className="content-grid">
                <div className="panel performance-panel">
                  <div className="panel-heading">
                    <div><div className="panel-kicker">PERFORMANCE</div><h2>Execution time comparison</h2><p>Median execution time across benchmark configurations</p></div>
                    <span className="chart-unit">MILLISECONDS</span>
                  </div>
                  {loading ? <LoadingState /> : report ? (
                    <>
                      <div className="chart-summary">
                        <div><span className="summary-number">{reduction.toFixed(2)}%</span><span className="summary-caption">faster in this benchmark</span></div>
                        <span className="summary-validation"><CheckCircle2 size={14} /> Results equivalent</span>
                      </div>
                      <div className="chart-wrap">
                        <ResponsiveContainer width="100%" height="100%">
                          <AreaChart data={chartData} margin={{ top: 12, right: 12, left: -18, bottom: 4 }}>
                            <defs>
                              <linearGradient id="timeFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#4c91ff" stopOpacity={0.25} /><stop offset="100%" stopColor="#4c91ff" stopOpacity={0.015} /></linearGradient>
                            </defs>
                            <CartesianGrid stroke="#202b3c" strokeDasharray="4 5" vertical={false} />
                            <XAxis dataKey="configuration" tick={{ fill: '#91a0b5', fontSize: 11 }} axisLine={false} tickLine={false} dy={12} />
                            <YAxis tick={{ fill: '#718198', fontSize: 11 }} axisLine={false} tickLine={false} />
                            <Tooltip contentStyle={{ background: '#111b2a', border: '1px solid #2a3a50', borderRadius: 10, color: '#e7edf7', fontSize: 12 }} formatter={(value) => [`${Number(value).toFixed(3)} ms`, 'Median time']} />
                            <Area type="monotone" dataKey="time" stroke="#62a5ff" strokeWidth={2.5} fill="url(#timeFill)" activeDot={{ r: 5, fill: '#62a5ff', stroke: '#111b2a', strokeWidth: 2 }} />
                          </AreaChart>
                        </ResponsiveContainer>
                      </div>
                      <div className="chart-legend"><span><i className="legend-dot baseline-dot" /> Without index <strong>{report.without_index.median_execution_ms.toFixed(3)} ms</strong></span><span><i className="legend-dot optimized-dot" /> With index <strong>{report.with_index.median_execution_ms.toFixed(3)} ms</strong></span></div>
                    </>
                  ) : <EmptyState message="Benchmark data is unavailable." />}
                </div>

                <div className="panel index-panel">
                  <div className="panel-heading"><div><div className="panel-kicker">OPTIMIZATION</div><h2>Candidate index</h2><p>Index evaluated in this experiment</p></div><div className="panel-icon"><Database size={18} /></div></div>
                  <div className="index-code"><span className="code-label">B-TREE INDEX</span><code>{report?.candidate_index.name ?? 'Loading...'}</code></div>
                  <div className="index-fields">
                    <span>INDEX COLUMNS</span>
                    <div>{report?.candidate_index.columns.map((column) => <span className="field-chip" key={column}>{column}</span>) ?? '—'}</div>
                  </div>
                  <div className="index-divider" />
                  <div className="index-stat"><span>Benchmark runs</span><strong>{report ? `${report.measured_runs} measured · ${report.warmup_runs} warmup` : '—'}</strong></div>
                  <div className="index-stat"><span>Result count</span><strong>{report ? `${report.without_index.result_count} rows` : '—'}</strong></div>
                  <div className="index-stat"><span>Validation</span><strong className="success-text"><CheckCircle2 size={14} /> {report?.result_validation ?? '—'}</strong></div>
                  <div className="index-note"><ShieldCheck size={15} /><span>Candidate index evaluated in an isolated benchmark environment. No production index was created.</span></div>
                </div>
              </section>

              <section className="panel evidence-panel">
                <div className="panel-heading"><div><div className="panel-kicker">EXPERIMENT DETAILS</div><h2>Benchmark evidence</h2><p>Metadata reported by the benchmark runner</p></div><span className="evidence-badge"><CheckCircle2 size={13} /> Validation passed</span></div>
                <div className="evidence-grid">
                  <EvidenceItem label="Benchmark generated" value={formatDate(report?.generated_at)} />
                  <EvidenceItem label="Workload cutoff" value={formatDate(report?.cutoff)} />
                  <EvidenceItem label="Current configured cutoff" value={formatDate(demo?.current_workload_cutoff)} />
                  <EvidenceItem label="Benchmark mode" value="Historical controlled experiment" />
                </div>
              </section>
            </>
          )}

          {page === 'Benchmarks' && <BenchmarkPage demo={demo} loading={loading} />}
          {page === 'Investigation' && <CapabilityPage icon={Search} title="PostgreSQL investigation" status="Backend integration pending" description="The investigation engine already contains workload collection, metadata inspection, execution-plan diagnostics, findings generation and index advice. The current public API does not yet expose an interactive investigation endpoint." items={['Collect workload statistics from pg_stat_statements', 'Inspect database metadata and existing indexes', 'Analyze query execution plans', 'Generate evidence-backed findings', 'Evaluate index recommendations through isolated benchmarks']} />}
          {page === 'SQLite Analyzer' && <SQLiteAnalyzer />}
          {page === 'Architecture' && <ArchitecturePage />}
        </div>

        <footer className="footer">
          <div><span className="footer-mark"><Search size={13} /></span> QUERYSHERLOCK <span className="footer-muted">· Evidence over assumptions.</span></div>
          <div><span className="footer-status-dot" /> {apiStatus === 'online' ? 'API reachable' : apiStatus === 'checking' ? 'Checking API' : 'API unavailable'} <span className="footer-divider">|</span> <a href="/docs">API documentation <ArrowUpRight size={12} /></a></div>
        </footer>
      </main>
    </div>
  )
}

function MetricCard({ icon: Icon, label, value, detail, tone }: { icon: typeof Gauge; label: string; value: string; detail: string; tone: string }) {
  return <div className="metric-card"><div className="metric-top"><span>{label}</span><div className={`metric-icon ${tone}`}><Icon size={17} /></div></div><div className="metric-value">{value}</div><div className="metric-detail">{detail}</div></div>
}

function EvidenceItem({ label, value }: { label: string; value: string }) {
  return <div className="evidence-item"><span>{label}</span><strong>{value}</strong></div>
}

function LoadingState() {
  return <div className="loading-state"><span className="loader" /> Loading benchmark evidence...</div>
}

function EmptyState({ message }: { message: string }) {
  return <div className="empty-state">{message}</div>
}

function BenchmarkPage({ demo, loading }: { demo: DemoResponse | null; loading: boolean }) {
  const report = demo?.report
  return (
    <div className="secondary-page">
      <div className="panel">
        <div className="panel-heading"><div><div className="panel-kicker">CONTROLLED EXPERIMENT</div><h2>Benchmark report</h2><p>Historical PostgreSQL index comparison from the saved report.</p></div><span className="historical-tag"><Clock3 size={13} /> Historical</span></div>
        {loading ? <LoadingState /> : report ? (
          <>
            <div className="benchmark-results">
              <div className="benchmark-result"><span>WITHOUT CANDIDATE INDEX</span><strong>{report.without_index.median_execution_ms.toFixed(3)} <small>ms</small></strong><div>{report.without_index.result_count} rows returned</div></div>
              <div className="benchmark-arrow"><ArrowDownRight size={20} /></div>
              <div className="benchmark-result optimized"><span>WITH CANDIDATE INDEX</span><strong>{report.with_index.median_execution_ms.toFixed(3)} <small>ms</small></strong><div>{report.with_index.result_count} rows returned</div></div>
            </div>
            <div className="benchmark-callout"><Sparkles size={18} /><div><strong>{report.median_time_reduction_percent.toFixed(2)}% median execution-time reduction</strong><span>Observed in this controlled experiment. Not a production performance guarantee.</span></div></div>
            <div className="table-wrap"><table><tbody>
              <tr><th>Candidate index</th><td><code>{report.candidate_index.name}</code></td></tr>
              <tr><th>Columns</th><td>{report.candidate_index.columns.join(', ')}</td></tr>
              <tr><th>Warmup runs</th><td>{report.warmup_runs}</td></tr>
              <tr><th>Measured runs</th><td>{report.measured_runs}</td></tr>
              <tr><th>Result validation</th><td><span className="success-text"><CheckCircle2 size={14} /> {report.result_validation}</span></td></tr>
              <tr><th>Results equivalent</th><td>{report.without_index.result_count === report.with_index.result_count ? 'Yes — matching row counts' : 'Row counts differ'}</td></tr>
            </tbody></table></div>
          </>
        ) : <EmptyState message="Benchmark report could not be loaded." />}
      </div>
    </div>
  )
}

function CapabilityPage({ icon: Icon, title, status, description, items }: { icon: typeof Search; title: string; status: string; description: string; items: string[] }) {
  return (
    <div className="secondary-page">
      <div className="panel capability-panel">
        <div className="capability-icon"><Icon size={23} /></div>
        <span className="pending-badge">{status}</span>
        <h2>{title}</h2>
        <p className="capability-description">{description}</p>
        <div className="capability-list-title">ENGINE CAPABILITIES</div>
        <div className="capability-list">{items.map((item) => <div key={item}><CheckCircle2 size={16} /><span>{item}</span></div>)}</div>
        <div className="integration-note"><Terminal size={17} /><div><strong>Next integration milestone</strong><span>Expose safe, validated FastAPI endpoints and connect this workspace to the existing engine.</span></div></div>
      </div>
    </div>
  )
}

function ArchitecturePage() {
  const layers = [
    { icon: Database, title: 'Database layer', detail: 'PostgreSQL · SQLite', description: 'Source databases and isolated benchmark copies.' },
    { icon: Activity, title: 'Evidence collection', detail: 'Workload · Metadata · Plans', description: 'Collects query statistics, schema metadata and execution plans.' },
    { icon: Search, title: 'Investigation engine', detail: 'Diagnostics · Findings · Index advice', description: 'Analyzes bottlenecks and derives evidence-backed recommendations.' },
    { icon: Gauge, title: 'Benchmark engine', detail: 'Controlled comparison · Validation', description: 'Measures candidate indexes in isolated benchmark environments.' },
    { icon: Sparkles, title: 'AI agent', detail: 'Ollama · Bounded tool calling', description: 'Explains collected evidence through a restricted diagnostic tool registry.' },
    { icon: Code2, title: 'API and dashboard', detail: 'FastAPI · React · TypeScript', description: 'Serves health, historical demo evidence and the web interface.' },
  ]
  return <div className="secondary-page"><div className="panel architecture-panel"><div className="panel-heading"><div><div className="panel-kicker">SYSTEM DESIGN</div><h2>Investigation pipeline</h2><p>High-level view of the QUERYSHERLOCK components.</p></div><span className="architecture-tag"><Network size={14} /> System map</span></div><div className="architecture-flow">{layers.map((layer, index) => { const Icon = layer.icon; return <div className="architecture-step" key={layer.title}><div className="architecture-node"><div className="architecture-icon"><Icon size={19} /></div><div className="architecture-copy"><strong>{layer.title}</strong><span>{layer.detail}</span><p>{layer.description}</p></div><span className="architecture-number">{String(index + 1).padStart(2, '0')}</span></div>{index < layers.length - 1 && <div className="flow-connector"><span /></div>}</div> })}</div><div className="architecture-footnote"><ShieldCheck size={16} /> Diagnostic operations are designed to be read-only. Candidate index evaluation uses isolated benchmark environments.</div></div></div>
}

export default App
