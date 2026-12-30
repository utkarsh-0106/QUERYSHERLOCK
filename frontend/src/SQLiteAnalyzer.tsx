import { useEffect, useState } from 'react'
import {
  CheckCircle2, Database, RefreshCw, ShieldCheck, Table2,
  Trash2, AlertCircle, LoaderCircle, KeyRound,
} from 'lucide-react'
import {
  sqliteApi,
  type SQLiteConnection,
  type SQLiteMetadata,
  type SQLiteTable,
} from './lib/sqliteApi'
import './SQLiteAnalyzer.css'
import './SQLiteInvestigation.css'
import SQLiteInvestigation from './SQLiteInvestigation'

export default function SQLiteAnalyzer() {
  const [connections, setConnections] = useState<SQLiteConnection[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [databaseFile, setDatabaseFile] = useState<File | null>(null)
  const [uploadId, setUploadId] = useState('')
  const [metadata, setMetadata] = useState<SQLiteMetadata | null>(null)
  const [selectedTable, setSelectedTable] = useState('')
  const [testing, setTesting] = useState(false)
  const [connecting, setConnecting] = useState(false)
  const [loadingConnections, setLoadingConnections] = useState(true)
  const [loadingMetadata, setLoadingMetadata] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [testPassed, setTestPassed] = useState(false)

  const selectedConnection = connections.find(
    (connection) => connection.connection_id === selectedId,
  )

  const activeTable = metadata?.tables.find(
    (table) => table.name === selectedTable,
  )

  async function refreshConnections() {
    setLoadingConnections(true)
    try {
      const result = await sqliteApi.listConnections()
      setConnections(result.connections)
      if (selectedId && !result.connections.some(
        (item) => item.connection_id === selectedId,
      )) {
        setSelectedId('')
        setMetadata(null)
        setSelectedTable('')
        setLoadingMetadata(false)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load connections.')
    } finally {
      setLoadingConnections(false)
    }
  }

  useEffect(() => {
    let active = true

    sqliteApi.listConnections()
      .then((result) => {
        if (active) setConnections(result.connections)
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof Error ? err.message : 'Could not load connections.')
        }
      })
      .finally(() => {
        if (active) setLoadingConnections(false)
      })

    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!selectedId) return

    let active = true

    sqliteApi.inspect(selectedId)
      .then((result) => {
        if (!active) return
        setMetadata(result)
        setSelectedTable(result.tables[0]?.name ?? '')
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof Error ? err.message : 'Schema inspection failed.')
        }
      })
      .finally(() => {
        if (active) setLoadingMetadata(false)
      })

    return () => { active = false }
  }, [selectedId])

  async function testConnection() {
    if (!databaseFile) {
      setError('Select a SQLite database file first.')
      return
    }

    if (databaseFile.size > 50 * 1024 * 1024) {
      setError('The database file must be 50 MB or smaller.')
      return
    }

    setTesting(true)
    setError('')
    setMessage('')
    setTestPassed(false)
    setUploadId('')

    try {
      const result = await sqliteApi.testConnection(databaseFile)
      setUploadId(result.upload_id)
      setTestPassed(true)
      setMessage(
        `Database verified: ${result.database_name} · SQLite ${result.sqlite_version}`
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Database upload test failed.')
    } finally {
      setTesting(false)
    }
  }

  async function connectDatabase(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()

    if (!uploadId) {
      setError('Test the database upload before connecting.')
      return
    }

    setConnecting(true)
    setError('')
    setMessage('')

    try {
      const result = await sqliteApi.connect(uploadId)
      await refreshConnections()
      setMetadata(null)
      setSelectedTable('')
      setLoadingMetadata(true)
      setSelectedId(result.connection_id)
      setDatabaseFile(null)
      setUploadId('')
      setTestPassed(false)

      const fileInput = document.getElementById(
        'sqlite-database-file'
      ) as HTMLInputElement | null
      if (fileInput) fileInput.value = ''

      setMessage(`Connected to ${result.database_name}.`)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Could not connect to database. Try testing the upload again.'
      )
      setUploadId('')
      setTestPassed(false)
    } finally {
      setConnecting(false)
    }
  }

  async function disconnectDatabase(connectionId: string) {
    setError('')
    setMessage('')

    try {
      await sqliteApi.disconnect(connectionId)
      if (selectedId === connectionId) {
        setSelectedId('')
        setMetadata(null)
        setSelectedTable('')
        setLoadingMetadata(false)
      }
      await refreshConnections()
      setMessage('Database connection removed.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not disconnect database.')
    }
  }

  function renderTable(table: SQLiteTable) {
    return (
      <button
        key={table.name}
        className={`sqlite-table-item ${selectedTable === table.name ? 'selected' : ''}`}
        onClick={() => setSelectedTable(table.name)}
      >
        <Table2 size={15} />
        <span>{table.name}</span>
        <small>{table.columns.length}</small>
      </button>
    )
  }

  return (
    <div className="sqlite-workspace">
      <section className="sqlite-panel sqlite-connection-panel">
        <div className="sqlite-panel-heading">
          <div>
            <div className="sqlite-kicker">DATABASE CONNECTION</div>
            <h2>Connect a SQLite database</h2>
            <p>Register a database file accessible to the QUERYSHERLOCK backend.</p>
          </div>
          <div className="sqlite-heading-icon"><Database size={19} /></div>
        </div>

        <form className="sqlite-connect-form" onSubmit={connectDatabase}>
          <label htmlFor="sqlite-database-file">SQLite database file</label>
          <input
            id="sqlite-database-file"
            type="file"
            accept=".db,.sqlite,.sqlite3"
            onChange={(event) => {
              setDatabaseFile(event.target.files?.[0] ?? null)
              setUploadId('')
              setTestPassed(false)
              setMessage('')
              setError('')
            }}
          />

          {databaseFile && (
            <div className="sqlite-inline-note">
              Selected: {databaseFile.name} · {(databaseFile.size / (1024 * 1024)).toFixed(2)} MB
            </div>
          )}

          <div className="sqlite-form-actions">
            <button
              type="button"
              className="sqlite-button secondary"
              onClick={() => void testConnection()}
              disabled={testing || connecting || !databaseFile}
            >
              {testing ? <LoaderCircle className="sqlite-spin" size={15} /> : <ShieldCheck size={15} />}
              Test upload
            </button>

            <button
              type="submit"
              className="sqlite-button primary"
              disabled={connecting || testing || !uploadId}
            >
              {connecting ? <LoaderCircle className="sqlite-spin" size={15} /> : <Database size={15} />}
              Connect database
            </button>
          </div>
        </form>

        {message && (
          <div className="sqlite-feedback success">
            <CheckCircle2 size={15} />
            <span>{message}</span>
          </div>
        )}
        {error && (
          <div className="sqlite-feedback failure">
            <AlertCircle size={15} />
            <span>{error}</span>
          </div>
        )}
        {testPassed && (
          <div className="sqlite-inline-note">
            Upload verified. You can now connect this database.
          </div>
        )}
        <div className="sqlite-safety-note">
          <ShieldCheck size={15} />
          <span>Read-only inspection. The analyzer does not modify your original SQLite database.</span>
        </div>
        <p className="sqlite-local-warning">
          Database files are uploaded to the QUERYSHERLOCK backend (maximum 50 MB).
          Uploaded files use temporary storage and may be cleared when the server restarts
          or redeploys. This demo has no user authentication or per-user database isolation.
          Upload only non-sensitive sample databases.
        </p>
      </section>

      <section className="sqlite-panel">
        <div className="sqlite-panel-heading">
          <div>
            <div className="sqlite-kicker">REGISTERED DATABASES</div>
            <h2>Your connections</h2>
            <p>Select a database to explore its schema.</p>
          </div>
          <button
            className="sqlite-icon-button"
            onClick={() => void refreshConnections()}
            disabled={loadingConnections}
            aria-label="Refresh connections"
            title="Refresh connections"
          >
            <RefreshCw size={16} className={loadingConnections ? 'sqlite-spin' : ''} />
          </button>
        </div>

        {loadingConnections ? (
          <div className="sqlite-empty"><LoaderCircle className="sqlite-spin" size={18} /> Loading connections...</div>
        ) : connections.length === 0 ? (
          <div className="sqlite-empty">
            <Database size={22} />
            <strong>No databases connected</strong>
            <span>Upload a database file above to get started.</span>
          </div>
        ) : (
          <div className="sqlite-connection-list">
            {connections.map((connection) => (
              <div
                className={`sqlite-connection-row ${selectedId === connection.connection_id ? 'active' : ''}`}
                key={connection.connection_id}
              >
                <button
                  className="sqlite-connection-select"
                  onClick={() => {
                    setMetadata(null)
                    setSelectedTable('')
                    setLoadingMetadata(true)
                    setSelectedId(connection.connection_id)
                    setMessage('')
                    setError('')
                  }}
                >
                  <span className="sqlite-db-icon"><Database size={17} /></span>
                  <span className="sqlite-connection-copy">
                    <strong>{connection.database_name}</strong>
                    <small>SQLite {connection.sqlite_version}</small>
                  </span>
                  <span className="sqlite-connected-status"><i /> Connected</span>
                </button>
                <button
                  className="sqlite-disconnect"
                  onClick={() => void disconnectDatabase(connection.connection_id)}
                  title="Disconnect database"
                  aria-label={`Disconnect ${connection.database_name}`}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="sqlite-panel sqlite-schema-panel">
        <div className="sqlite-panel-heading">
          <div>
            <div className="sqlite-kicker">SCHEMA EXPLORER</div>
            <h2>Database structure</h2>
            <p>
              {selectedConnection
                ? `Exploring ${selectedConnection.database_name}`
                : 'Choose a connected database to inspect its schema.'}
            </p>
          </div>
          {metadata && (
            <span className="sqlite-schema-count">
              {metadata.tables.length} {metadata.tables.length === 1 ? 'table' : 'tables'}
            </span>
          )}
        </div>

        {!selectedId ? (
          <div className="sqlite-empty schema-empty">
            <Table2 size={23} />
            <strong>No database selected</strong>
            <span>Your database tables and indexes will appear here.</span>
          </div>
        ) : loadingMetadata ? (
          <div className="sqlite-empty"><LoaderCircle className="sqlite-spin" size={18} /> Inspecting schema...</div>
        ) : metadata ? (
          <div className="sqlite-schema-layout">
            <aside className="sqlite-table-sidebar">
              <div className="sqlite-subheading">TABLES</div>
              {metadata.tables.length ? (
                metadata.tables.map(renderTable)
              ) : (
                <span className="sqlite-muted">No tables found.</span>
              )}
            </aside>

            <div className="sqlite-table-details">
              {activeTable ? (
                <>
                  <div className="sqlite-table-title">
                    <div>
                      <h3><Table2 size={17} /> {activeTable.name}</h3>
                      <span>{activeTable.columns.length} columns · {activeTable.indexes.length} indexes · {activeTable.foreign_keys.length} foreign keys</span>
                    </div>
                  </div>

                  <div className="sqlite-subheading">COLUMNS</div>
                  <div className="sqlite-data-table-wrap">
                    <table className="sqlite-data-table">
                      <thead>
                        <tr>
                          <th>Column</th>
                          <th>Type</th>
                          <th>Nullable</th>
                          <th>Key</th>
                        </tr>
                      </thead>
                      <tbody>
                        {activeTable.columns.map((column) => (
                          <tr key={column.name}>
                            <td><code>{column.name}</code></td>
                            <td>{column.type || '—'}</td>
                            <td>{column.not_null ? 'No' : 'Yes'}</td>
                            <td>
                              {column.primary_key_position > 0 && (
                                <span className="sqlite-key-tag"><KeyRound size={11} /> PK</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="sqlite-subheading sqlite-section-gap">INDEXES</div>
                  {activeTable.indexes.length ? (
                    <div className="sqlite-index-list">
                      {activeTable.indexes.map((index) => (
                        <div className="sqlite-index-row" key={index.name}>
                          <Database size={14} />
                          <div>
                            <strong>{index.name}</strong>
                            <span>{index.columns.join(', ') || 'Column details unavailable'}</span>
                          </div>
                          <small>{index.unique ? 'UNIQUE' : 'INDEX'}</small>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="sqlite-muted">No indexes reported for this table.</p>
                  )}

                  {activeTable.foreign_keys.length > 0 && (
                    <>
                      <div className="sqlite-subheading sqlite-section-gap">FOREIGN KEYS</div>
                      <div className="sqlite-index-list">
                        {activeTable.foreign_keys.map((foreignKey, index) => (
                          <div className="sqlite-index-row" key={`${foreignKey.column}-${index}`}>
                            <KeyRound size={14} />
                            <div>
                              <strong>{foreignKey.column} → {foreignKey.referenced_table}.{foreignKey.referenced_column}</strong>
                              <span>ON DELETE {foreignKey.on_delete} · ON UPDATE {foreignKey.on_update}</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </>
                  )}
                </>
              ) : (
                <div className="sqlite-empty">Select a table to view its structure.</div>
              )}
            </div>
          </div>
        ) : (
          <div className="sqlite-empty">Schema information is not available.</div>
        )}
      </section>
      {selectedId && selectedConnection && (
        <SQLiteInvestigation
          key={`${selectedId}:${metadata?.tables[0]?.name ?? ''}`}
          connectionId={selectedId}
          databaseName={selectedConnection.database_name}
          firstTable={metadata?.tables[0]?.name}
        />
      )}
    </div>
  )
}
