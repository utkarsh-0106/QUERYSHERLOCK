import { apiUrl } from './api'

export type SQLiteConnection = {
  connection_id: string
  database_type: 'sqlite'
  database_name: string
  sqlite_version: string
  status: 'connected'
}

export type SQLiteConnectionTest = {
  database_type: 'sqlite'
  database_name: string
  sqlite_version: string
  status: 'connected'
}

export type SQLiteUploadTest = SQLiteConnectionTest & {
  upload_id: string
  expires_in_seconds: number
}

export type SQLiteConnectionsResponse = {
  connections: SQLiteConnection[]
}

export type SQLiteColumn = {
  name: string
  type: string
  not_null: boolean
  default: string | null
  primary_key_position: number
}

export type SQLiteIndex = {
  name: string
  columns: string[]
  unique: boolean
  origin: string
  partial: boolean
}

export type SQLiteForeignKey = {
  column: string
  referenced_table: string
  referenced_column: string
  on_update: string
  on_delete: string
}

export type SQLiteTable = {
  name: string
  columns: SQLiteColumn[]
  indexes: SQLiteIndex[]
  foreign_keys: SQLiteForeignKey[]
}

export type SQLiteMetadata = {
  database_type: 'sqlite'
  sqlite_version: string
  tables: SQLiteTable[]
}

export type SQLitePlanNode = {
  node_id: number
  parent_id: number
  operation: 'SCAN' | 'SEARCH' | 'TEMP_SORT_OR_GROUP' | 'OTHER'
  detail: string
}

export type SQLiteFinding = {
  id: string
  severity: 'critical' | 'warning' | 'info'
  category: string
  confidence: string
  evidence: {
    node_id: number | null
    parent_id: number | null
    operation: string
    detail: string
  }
  explanation: string
  recommendation: string
}

export type SQLiteInvestigation = {
  engine: string
  query: string
  parameter_count: number
  status: string
  plan: SQLitePlanNode[]
  summary: {
    scan_count: number
    search_count: number
    temp_btree_count: number
    finding_count: number
    warning_count: number
    info_count: number
  }
  findings: SQLiteFinding[]
  safety: {
    read_only: boolean
    query_executed: boolean
    application_records_returned: boolean
  }
}

export type SQLiteQueryShape = {
  table: string
  equality_columns: string[]
  order_by: {
    column: string
    direction: 'ASC' | 'DESC'
  }[]
}

export type SQLiteIndexCandidate = {
  id: string
  table: string
  columns: string[]
  index_columns: {
    column: string
    direction: 'ASC' | 'DESC'
  }[]
  index_name: string
  suggested_ddl: string
  status: string
  confidence: string
  reason: string
  evidence: {
    temporary_btree_detected: boolean
    table_plan_nodes: SQLitePlanNode[]
    existing_indexes_checked: number
  }
  limitations: string[]
}

export type SQLiteAdvice = {
  engine: string
  candidates: SQLiteIndexCandidate[]
  safety: {
    read_only: boolean
    ddl_executed: boolean
    original_database_modified: boolean
  }
}

export type SQLiteBenchmarkRequest = {
  query: string
  parameters?: unknown[]
  table_name: string
  index_name: string
  columns: (string | {
    column: string
    direction: 'ASC' | 'DESC'
  })[]
  repetitions?: number
  warmups?: number
}

export type SQLiteBenchmark = {
  engine: string
  status: 'validated' | 'promising' | 'inconclusive' | string
  candidate_index: {
    name: string
    table: string
    columns: string[]
  }
  results: {
    equivalent: boolean
    baseline_row_count: number | null
    candidate_row_count: number | null
    fingerprints_match: boolean
  }
  timing: {
    unit: 'milliseconds'
    repetitions: number
    warmups: number
    baseline_samples_ms: number[]
    candidate_samples_ms: number[]
    baseline_median_ms: number
    candidate_median_ms: number
    improvement_percent: number
  }
  plan_comparison: {
    baseline: string[]
    candidate: string[]
    temporary_sort_removed: boolean
  }
  safety: {
    original_database_modified: boolean
    candidate_index_created_on_temporary_copy: boolean
    query_results_exposed: boolean
  }
  limitations: string[]
}

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  let response: Response

  try {
    response = await fetch(apiUrl(`/api/sqlite${path}`), {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...options.headers,
      },
    })
  } catch {
    throw new Error('Cannot reach the QUERYSHERLOCK API. Check that FastAPI is running.')
  }

  if (!response.ok) {
    let message = `Request failed (${response.status}).`

    try {
      const body = await response.json() as { detail?: string }
      if (body.detail) message = body.detail
    } catch {
      // Keep the HTTP status message when the response is not JSON.
    }

    throw new Error(message)
  }

  return response.json() as Promise<T>
}

function post<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export const sqliteApi = {
  async testConnection(file: File): Promise<SQLiteUploadTest> {
    const formData = new FormData()
    formData.append('file', file)

    let response: Response
    try {
      response = await fetch(apiUrl('/api/sqlite/uploads/test'), {
        method: 'POST',
        body: formData,
      })
    } catch {
      throw new Error('Cannot reach the QUERYSHERLOCK API. Check that FastAPI is running.')
    }

    if (!response.ok) {
      let message = `Upload failed (${response.status}).`
      try {
        const body = await response.json() as { detail?: string }
        if (body.detail) message = body.detail
      } catch {
        // Keep the HTTP status message.
      }
      throw new Error(message)
    }

    return response.json() as Promise<SQLiteUploadTest>
  },

  connect(uploadId: string) {
    return post<SQLiteConnection>('/connections/upload', {
      upload_id: uploadId,
    })
  },

  listConnections() {
    return request<SQLiteConnectionsResponse>('/connections')
  },

  disconnect(connectionId: string) {
    return request<{ status: string; connection_id: string }>(
      `/connections/${encodeURIComponent(connectionId)}`,
      { method: 'DELETE' },
    )
  },

  inspect(connectionId: string) {
    return request<SQLiteMetadata>(
      `/connections/${encodeURIComponent(connectionId)}/metadata`,
    )
  },

  investigate(
    connectionId: string,
    query: string,
    parameters: unknown[] = [],
  ) {
    return post<SQLiteInvestigation>(
      `/connections/${encodeURIComponent(connectionId)}/investigate`,
      { query, parameters },
    )
  },

  advise(
    connectionId: string,
    query: string,
    query_shape: SQLiteQueryShape,
    parameters: unknown[] = [],
  ) {
    return post<SQLiteAdvice>(
      `/connections/${encodeURIComponent(connectionId)}/advise`,
      { query, query_shape, parameters },
    )
  },

  benchmark(connectionId: string, payload: SQLiteBenchmarkRequest) {
    return post<SQLiteBenchmark>(
      `/connections/${encodeURIComponent(connectionId)}/benchmark`,
      payload,
    )
  },
}
