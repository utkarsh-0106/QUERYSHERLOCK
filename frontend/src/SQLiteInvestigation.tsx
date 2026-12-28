import { useState } from 'react'
import {
  Activity, AlertCircle, CheckCircle2, CircleAlert, Code2,
  Database, LoaderCircle, Play, Search, ShieldCheck,
} from 'lucide-react'
import {
  sqliteApi,
  type SQLiteInvestigation as InvestigationResult,
  type SQLiteAdvice,
  type SQLiteIndexCandidate,
  type SQLiteBenchmark,
} from './lib/sqliteApi'

type Props = {
  connectionId: string
  databaseName: string
  firstTable?: string
}

export default function SQLiteInvestigation({
  connectionId,
  databaseName,
  firstTable,
}: Props) {
  const [query, setQuery] = useState(() =>
    firstTable
      ? `SELECT * FROM "${firstTable.replace(/"/g, '""')}" LIMIT 20;`
      : '',
  )
  const [parameters, setParameters] = useState('[]')
  const [result, setResult] = useState<InvestigationResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [tableName, setTableName] = useState(firstTable ?? '')
  const [equalityColumns, setEqualityColumns] = useState('action')
  const [orderByColumns, setOrderByColumns] = useState('created_at')
  const [sortDirection, setSortDirection] = useState<'ASC' | 'DESC'>('DESC')
  const [advice, setAdvice] = useState<SQLiteAdvice | null>(null)
  const [adviceLoading, setAdviceLoading] = useState(false)
  const [adviceError, setAdviceError] = useState('')
  const [benchmarkLoadingId, setBenchmarkLoadingId] = useState('')
  const [benchmarkResult, setBenchmarkResult] = useState<SQLiteBenchmark | null>(null)
  const [benchmarkError, setBenchmarkError] = useState('')

  async function analyzeQuery() {
    setError('')
    setResult(null)

    let parsedParameters: unknown
    try {
      parsedParameters = JSON.parse(parameters)
      if (!Array.isArray(parsedParameters)) {
        throw new Error('Parameters must be a JSON array, such as ["LOGIN"].')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Invalid JSON parameters.')
      return
    }

    if (!query.trim()) {
      setError('Enter a SQL SELECT query to investigate.')
      return
    }

    setLoading(true)
    try {
      const response = await sqliteApi.investigate(
        connectionId,
        query.trim(),
        parsedParameters,
      )
      setResult(response)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Query investigation failed.')
    } finally {
      setLoading(false)
    }
  }

  async function generateAdvice() {
    setAdviceError('')
    setAdvice(null)

    if (!result) {
      setAdviceError('Investigate a query before requesting index advice.')
      return
    }

    const equality = equalityColumns.split(',').map(value => value.trim()).filter(Boolean)
    const ordering = orderByColumns.split(',').map(value => value.trim()).filter(Boolean)

    if (!tableName.trim()) {
      setAdviceError('Enter the table name.')
      return
    }

    let parsedParameters: unknown[]
    try {
      const parsed = JSON.parse(parameters)
      if (!Array.isArray(parsed)) throw new Error('Parameters must be a JSON array.')
      parsedParameters = parsed
    } catch (err) {
      setAdviceError(err instanceof Error ? err.message : 'Invalid JSON parameters.')
      return
    }

    setAdviceLoading(true)
    try {
      const response = await sqliteApi.advise(
        connectionId,
        query.trim(),
        {
          table: tableName.trim(),
          equality_columns: equality,
          order_by: ordering.map(column => ({
            column,
            direction: sortDirection,
          })),
        },
        parsedParameters,
      )
      setAdvice(response)
    } catch (err) {
      setAdviceError(err instanceof Error ? err.message : 'Index advice failed.')
    } finally {
      setAdviceLoading(false)
    }
  }

  async function benchmarkCandidate(candidate: SQLiteIndexCandidate) {
    setBenchmarkError('')
    setBenchmarkResult(null)
    setBenchmarkLoadingId(candidate.id)

    let parsedParameters: unknown[]
    try {
      const parsed = JSON.parse(parameters)
      if (!Array.isArray(parsed)) throw new Error('Parameters must be a JSON array.')
      parsedParameters = parsed
    } catch (err) {
      setBenchmarkError(err instanceof Error ? err.message : 'Invalid JSON parameters.')
      setBenchmarkLoadingId('')
      return
    }

    try {
      const response = await sqliteApi.benchmark(connectionId, {
        query: query.trim(),
        parameters: parsedParameters,
        table_name: candidate.table,
        index_name: candidate.index_name,
        columns: candidate.index_columns,
        repetitions: 10,
        warmups: 3,
      })
      setBenchmarkResult(response)
    } catch (err) {
      setBenchmarkError(err instanceof Error ? err.message : 'Benchmark failed.')
    } finally {
      setBenchmarkLoadingId('')
    }
  }

  const operationLabel = (operation: string) => {
    if (operation === 'SEARCH') return 'Index / targeted search'
    if (operation === 'SCAN') return 'Table or index scan'
    if (operation === 'TEMP_SORT_OR_GROUP') return 'Temporary sort / grouping'
    return 'Other plan operation'
  }

  const severityClass = (severity: string) => {
    if (severity === 'critical') return 'critical'
    if (severity === 'warning') return 'warning'
    return 'info'
  }

  return (
    <section className="sqlite-panel sqlite-investigation-panel">
      <div className="sqlite-panel-heading">
        <div>
          <div className="sqlite-kicker">QUERY PERFORMANCE ANALYSIS</div>
          <h2>Investigate a SQL query</h2>
          <p>
            Analyze the execution plan and diagnostic evidence for {databaseName}.
          </p>
        </div>
        <div className="sqlite-heading-icon"><Activity size={19} /></div>
      </div>

      <div className="sqlite-query-editor">
        <div className="sqlite-editor-toolbar">
          <span><Code2 size={14} /> SQL EDITOR</span>
          <span>SQLite · SELECT / WITH only</span>
        </div>
        <textarea
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          spellCheck={false}
          aria-label="SQL query"
          placeholder={'SELECT * FROM your_table LIMIT 20;'}
          rows={7}
          disabled={loading}
        />
        <div className="sqlite-parameter-area">
          <label htmlFor="sqlite-query-parameters">Query parameters (JSON array)</label>
          <input
            id="sqlite-query-parameters"
            value={parameters}
            onChange={(event) => setParameters(event.target.value)}
            placeholder='["LOGIN"]'
            spellCheck={false}
            disabled={loading}
          />
          <span>Use positional placeholders (?) in your SQL and provide values in order.</span>
        </div>
        <div className="sqlite-editor-footer">
          <span><ShieldCheck size={13} /> Plan inspection only · No query results returned</span>
          <button
            className="sqlite-button primary"
            onClick={() => void analyzeQuery()}
            disabled={loading || !query.trim()}
          >
            {loading
              ? <LoaderCircle className="sqlite-spin" size={15} />
              : <Play size={14} />}
            {loading ? 'Analyzing...' : 'Analyze query'}
          </button>
        </div>
      </div>

      {error && (
        <div className="sqlite-feedback failure">
          <AlertCircle size={15} />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div className="sqlite-investigation-results">
          <div className="sqlite-results-heading">
            <div>
              <div className="sqlite-kicker">INVESTIGATION REPORT</div>
              <h3>Execution-plan analysis</h3>
              <p>{result.engine} · {result.status}</p>
            </div>
            <span className="sqlite-completed"><CheckCircle2 size={13} /> Completed</span>
          </div>

          <div className="sqlite-investigation-metrics">
            <div className="sqlite-investigation-metric">
              <span>Plan operations</span>
              <strong>{result.plan.length}</strong>
            </div>
            <div className="sqlite-investigation-metric">
              <span>Scans</span>
              <strong>{result.summary.scan_count}</strong>
            </div>
            <div className="sqlite-investigation-metric">
              <span>Searches</span>
              <strong>{result.summary.search_count}</strong>
            </div>
            <div className="sqlite-investigation-metric">
              <span>Temporary B-trees</span>
              <strong>{result.summary.temp_btree_count}</strong>
            </div>
            <div className="sqlite-investigation-metric">
              <span>Findings</span>
              <strong>{result.summary.finding_count}</strong>
            </div>
          </div>

          <div className="sqlite-result-section">
            <div className="sqlite-subheading">EXECUTION PLAN</div>
            {result.plan.length ? (
              <div className="sqlite-plan-list">
                {result.plan.map((node, index) => (
                  <div className="sqlite-plan-row" key={`${node.node_id}-${index}`}>
                    <span className="sqlite-plan-node">{node.node_id}</span>
                    <span className={`sqlite-operation ${node.operation.toLowerCase()}`}>
                      {node.operation}
                    </span>
                    <div className="sqlite-plan-copy">
                      <strong>{operationLabel(node.operation)}</strong>
                      <code>{node.detail}</code>
                      <small>Node {node.node_id} · Parent {node.parent_id}</small>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="sqlite-empty">No execution-plan operations were returned.</div>
            )}
          </div>

          <div className="sqlite-result-section">
            <div className="sqlite-subheading">DIAGNOSTIC FINDINGS</div>
            {result.findings.length ? (
              <div className="sqlite-findings-list">
                {result.findings.map((finding) => (
                  <article className="sqlite-finding" key={finding.id}>
                    <div className="sqlite-finding-heading">
                      <span className={`sqlite-severity ${severityClass(finding.severity)}`}>
                        <CircleAlert size={12} />
                        {finding.severity}
                      </span>
                      <span className="sqlite-finding-category">{finding.category}</span>
                      <span className="sqlite-confidence">
                        {finding.confidence} confidence
                      </span>
                    </div>
                    <p>{finding.explanation}</p>
                    <div className="sqlite-evidence">
                      <strong>Evidence</strong>
                      <code>{finding.evidence.detail || finding.evidence.operation}</code>
                    </div>
                    <div className="sqlite-recommendation">
                      <strong>Recommendation</strong>
                      <span>{finding.recommendation}</span>
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <div className="sqlite-empty">
                <CheckCircle2 size={20} />
                <strong>No diagnostic findings reported</strong>
                <span>The analyzer did not identify any findings for this query plan.</span>
              </div>
            )}
          </div>

          <div className="sqlite-result-section sqlite-advisor-section">
            <div className="sqlite-results-heading">
              <div>
                <div className="sqlite-kicker">OPTIMIZATION RECOMMENDATIONS</div>
                <h3>SQLite Index Advisor</h3>
                <p>Evaluate a query shape against execution-plan evidence and existing indexes.</p>
              </div>
            </div>

            <div className="sqlite-advisor-form">
              <label>
                Table
                <input value={tableName} onChange={event => setTableName(event.target.value)} placeholder="audit_logs" />
              </label>
              <label>
                Equality columns
                <input value={equalityColumns} onChange={event => setEqualityColumns(event.target.value)} placeholder="action, user_id" />
                <small>Comma-separated columns used in equality filters.</small>
              </label>
              <label>
                ORDER BY columns
                <input value={orderByColumns} onChange={event => setOrderByColumns(event.target.value)} placeholder="created_at" />
                <small>Comma-separated sort columns, in order.</small>
              </label>
              <label>
                Sort direction
                <select value={sortDirection} onChange={event => setSortDirection(event.target.value as 'ASC' | 'DESC')}>
                  <option value="DESC">DESC</option>
                  <option value="ASC">ASC</option>
                </select>
              </label>
              <button
                className="sqlite-button primary"
                onClick={() => void generateAdvice()}
                disabled={adviceLoading || !result}
              >
                {adviceLoading ? <LoaderCircle className="sqlite-spin" size={15} /> : <Search size={14} />}
                {adviceLoading ? 'Evaluating...' : 'Generate index advice'}
              </button>
            </div>

            {adviceError && (
              <div className="sqlite-feedback failure">
                <AlertCircle size={15} /> <span>{adviceError}</span>
              </div>
            )}

            {advice && (
              <div className="sqlite-advice-results">
                <div className="sqlite-advice-summary">
                  <strong>{advice.candidates.length} candidate index(es)</strong>
                  <span>{advice.engine}</span>
                </div>
                {advice.candidates.length ? advice.candidates.map(candidate => (
                  <article className="sqlite-advice-card" key={candidate.id}>
                    <div className="sqlite-finding-heading">
                      <span className="sqlite-severity info">
                        <Database size={12} /> INDEX CANDIDATE
                      </span>
                      <span className="sqlite-confidence">{candidate.confidence} confidence</span>
                    </div>
                    <h4>{candidate.index_name}</h4>
                    <code className="sqlite-advice-ddl">{candidate.suggested_ddl}</code>
                    <p>{candidate.reason}</p>
                    <div className="sqlite-advice-meta">
                      <span>Table: {candidate.table}</span>
                      <span>Columns: {candidate.columns.join(', ')}</span>
                      <span>Status: {candidate.status}</span>
                    </div>
                    {candidate.limitations.length > 0 && (
                      <div className="sqlite-advice-limitations">
                        <strong>Limitations</strong>
                        {candidate.limitations.map((item, index) => <span key={index}>{item}</span>)}
                      </div>
                    )}
                    <button
                      className="sqlite-button primary sqlite-benchmark-button"
                      onClick={() => void benchmarkCandidate(candidate)}
                      disabled={Boolean(benchmarkLoadingId)}
                    >
                      {benchmarkLoadingId === candidate.id
                        ? <LoaderCircle className="sqlite-spin" size={15} />
                        : <Activity size={14} />}
                      {benchmarkLoadingId === candidate.id ? 'Benchmarking...' : 'Benchmark candidate'}
                    </button>
                  </article>
                )) : (
                  <div className="sqlite-empty">
                    No index candidates were recommended for this query shape and plan evidence.
                  </div>
                )}
                {benchmarkError && (
                  <div className="sqlite-feedback failure">
                    <AlertCircle size={15} /> <span>{benchmarkError}</span>
                  </div>
                )}

                {benchmarkResult && (
                  <div className="sqlite-benchmark-report">
                    <div className="sqlite-results-heading">
                      <div>
                        <div className="sqlite-kicker">CONTROLLED EXPERIMENT</div>
                        <h3>Index benchmark report</h3>
                        <p>{benchmarkResult.candidate_index.name}</p>
                      </div>
                      <span className={`sqlite-benchmark-status ${benchmarkResult.status}`}>
                        {benchmarkResult.status.toUpperCase()}
                      </span>
                    </div>

                    <div className="sqlite-investigation-metrics">
                      <div className="sqlite-investigation-metric">
                        <span>Baseline median</span>
                        <strong>{benchmarkResult.timing.baseline_median_ms.toFixed(3)} ms</strong>
                      </div>
                      <div className="sqlite-investigation-metric">
                        <span>Candidate median</span>
                        <strong>{benchmarkResult.timing.candidate_median_ms.toFixed(3)} ms</strong>
                      </div>
                      <div className="sqlite-investigation-metric">
                        <span>Improvement</span>
                        <strong>{benchmarkResult.timing.improvement_percent.toFixed(2)}%</strong>
                      </div>
                      <div className="sqlite-investigation-metric">
                        <span>Repetitions</span>
                        <strong>{benchmarkResult.timing.repetitions}</strong>
                      </div>
                      <div className="sqlite-investigation-metric">
                        <span>Paired samples</span>
                        <strong>{benchmarkResult.timing.baseline_samples_ms.length}</strong>
                      </div>
                    </div>

                    <div className="sqlite-benchmark-comparison">
                      <div>
                        <strong>Result equivalence</strong>
                        <span>{benchmarkResult.results.equivalent ? 'Equivalent' : 'Not equivalent'}</span>
                      </div>
                      <div>
                        <strong>Fingerprints</strong>
                        <span>{benchmarkResult.results.fingerprints_match ? 'Match' : 'Do not match'}</span>
                      </div>
                      <div>
                        <strong>Temporary sort</strong>
                        <span>{benchmarkResult.plan_comparison.temporary_sort_removed ? 'Removed' : 'Still present'}</span>
                      </div>
                      <div>
                        <strong>Rows compared</strong>
                        <span>{benchmarkResult.results.baseline_row_count ?? '—'} / {benchmarkResult.results.candidate_row_count ?? '—'}</span>
                      </div>
                    </div>

                    <div className="sqlite-benchmark-plans">
                      <div>
                        <strong>Baseline plan</strong>
                        <pre>{benchmarkResult.plan_comparison.baseline.join('\\n') || 'No plan available'}</pre>
                      </div>
                      <div>
                        <strong>Candidate plan</strong>
                        <pre>{benchmarkResult.plan_comparison.candidate.join('\\n') || 'No plan available'}</pre>
                      </div>
                    </div>

                    {benchmarkResult.limitations.length > 0 && (
                      <div className="sqlite-advice-limitations">
                        <strong>Benchmark limitations</strong>
                        {benchmarkResult.limitations.map((item, index) => (
                          <span key={index}>{item}</span>
                        ))}
                      </div>
                    )}

                    <div className="sqlite-result-safety">
                      <ShieldCheck size={17} />
                      <div>
                        <strong>Isolated benchmark safety</strong>
                        <span>
                          Original modified: {benchmarkResult.safety.original_database_modified ? 'Yes' : 'No'} ·
                          Temporary candidate copy: {benchmarkResult.safety.candidate_index_created_on_temporary_copy ? 'Yes' : 'No'} ·
                          Query results exposed: {benchmarkResult.safety.query_results_exposed ? 'Yes' : 'No'}
                        </span>
                      </div>
                      {!benchmarkResult.safety.original_database_modified &&
                        benchmarkResult.safety.candidate_index_created_on_temporary_copy &&
                        !benchmarkResult.safety.query_results_exposed
                        ? <CheckCircle2 size={16} className="sqlite-safety-pass" />
                        : <AlertCircle size={16} className="sqlite-safety-fail" />}
                    </div>
                  </div>
                )}

                <div className="sqlite-result-safety">
                  <ShieldCheck size={17} />
                  <div>
                    <strong>Advisor safety</strong>
                    <span>
                      Read-only: {advice.safety.read_only ? 'Yes' : 'No'} ·
                      DDL executed: {advice.safety.ddl_executed ? 'Yes' : 'No'} ·
                      Original database modified: {advice.safety.original_database_modified ? 'Yes' : 'No'}
                    </span>
                  </div>
                  {advice.safety.read_only && !advice.safety.ddl_executed && !advice.safety.original_database_modified
                    ? <CheckCircle2 size={16} className="sqlite-safety-pass" />
                    : <AlertCircle size={16} className="sqlite-safety-fail" />}
                </div>
              </div>
            )}
          </div>

          <div className="sqlite-result-safety">
            <ShieldCheck size={17} />
            <div>
              <strong>Investigation safety</strong>
              <span>
                Read-only: {result.safety.read_only ? 'Yes' : 'No'} ·
                Query executed: {result.safety.query_executed ? 'Yes' : 'No'} ·
                Application records returned: {result.safety.application_records_returned ? 'Yes' : 'No'}
              </span>
            </div>
            {result.safety.read_only &&
              !result.safety.query_executed &&
              !result.safety.application_records_returned
              ? <CheckCircle2 size={16} className="sqlite-safety-pass" />
              : <AlertCircle size={16} className="sqlite-safety-fail" />}
          </div>

          <div className="sqlite-investigated-query">
            <div className="sqlite-subheading">INVESTIGATED QUERY</div>
            <pre>{result.query}</pre>
            <span>{result.parameter_count} bound parameter(s)</span>
          </div>
        </div>
      )}
    </section>
  )
}
