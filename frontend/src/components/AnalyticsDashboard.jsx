import { useCallback, useEffect, useState } from 'react'
import { apiClient } from '../api/client'
import {
  PeakHoursChart,
  StatusBreakdownCard,
  VolumeTrendChart,
} from './AnalyticsCharts'

const DATE_PRESETS = [
  { value: 'today', label: 'Today' },
  { value: 'yesterday', label: 'Yesterday' },
  { value: 'last_7_days', label: 'Last 7 Days' },
  { value: 'last_30_days', label: 'Last 30 Days' },
  { value: 'this_month', label: 'This Month' },
  { value: 'custom', label: 'Custom Range' },
]

const EXPORT_REPORTS = [
  { value: 'token_history', label: 'Token History Report' },
  { value: 'queue_performance', label: 'Queue Performance Report' },
  { value: 'counter_performance', label: 'Counter Performance Report' },
  { value: 'staff_performance', label: 'Staff Performance Report' },
  { value: 'period_summary', label: 'Daily & Monthly Summary' },
]

function formatMinutes(value) {
  if (value === null || value === undefined) return 'N/A'
  return `${value}m`
}

export function AnalyticsDashboard({ organization, onUnauthorized }) {
  const [preset, setPreset] = useState('last_7_days')
  const [customStart, setCustomStart] = useState('')
  const [customEnd, setCustomEnd] = useState('')
  const [appliedFilter, setAppliedFilter] = useState({ preset: 'last_7_days' })

  const [granularity, setGranularity] = useState('daily')
  const [reportType, setReportType] = useState('token_history')
  const [exportingFormat, setExportingFormat] = useState('')

  const [overview, setOverview] = useState(null)
  const [trends, setTrends] = useState(null)
  const [performance, setPerformance] = useState(null)

  const [loading, setLoading] = useState(true)
  const [errorMessage, setErrorMessage] = useState('')
  const [noticeMessage, setNoticeMessage] = useState('')

  const loadAnalytics = useCallback(
    async (filterToLoad) => {
      setLoading(true)
      setErrorMessage('')
      try {
        const [ov, tr, pf] = await Promise.all([
          apiClient.getAnalyticsOverview(organization.id, filterToLoad),
          apiClient.getAnalyticsTrends(organization.id, filterToLoad),
          apiClient.getAnalyticsPerformance(organization.id, filterToLoad),
        ])
        setOverview(ov)
        setTrends(tr)
        setPerformance(pf)
      } catch (err) {
        if (err.status === 401) {
          onUnauthorized()
          return
        }
        setErrorMessage(err.message || 'Unable to load organization analytics.')
      } finally {
        setLoading(false)
      }
    },
    [organization.id, onUnauthorized]
  )

  useEffect(() => {
    let active = true
    Promise.all([
      apiClient.getAnalyticsOverview(organization.id, appliedFilter),
      apiClient.getAnalyticsTrends(organization.id, appliedFilter),
      apiClient.getAnalyticsPerformance(organization.id, appliedFilter),
    ])
      .then(([ov, tr, pf]) => {
        if (!active) return
        setOverview(ov)
        setTrends(tr)
        setPerformance(pf)
        setErrorMessage('')
      })
      .catch((err) => {
        if (!active) return
        if (err.status === 401) {
          onUnauthorized()
          return
        }
        setErrorMessage(err.message || 'Unable to load organization analytics.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [organization.id, appliedFilter, onUnauthorized])

  function handlePresetChange(nextPreset) {
    setPreset(nextPreset)
    setErrorMessage('')
    setNoticeMessage('')
    if (nextPreset !== 'custom') {
      setAppliedFilter({ preset: nextPreset })
    }
  }

  function handleApplyCustomRange(event) {
    event.preventDefault()
    setErrorMessage('')
    setNoticeMessage('')
    if (!customStart || !customEnd) {
      setErrorMessage('Please select both a start date and an end date.')
      return
    }
    if (customStart > customEnd) {
      setErrorMessage('Start date cannot be after end date.')
      return
    }
    setAppliedFilter({
      preset: 'custom',
      startDate: customStart,
      endDate: customEnd,
    })
  }

  async function handleExport(exportFormat) {
    setExportingFormat(exportFormat)
    setErrorMessage('')
    setNoticeMessage('')
    try {
      const filename = await apiClient.downloadAnalyticsReport(
        organization.id,
        reportType,
        exportFormat,
        appliedFilter
      )
      setNoticeMessage(`Downloaded ${filename}.`)
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized()
        return
      }
      setErrorMessage(err.message || `Unable to export ${exportFormat.toUpperCase()} report.`)
    } finally {
      setExportingFormat('')
    }
  }

  const live = overview?.live_snapshot
  const period = overview?.period_summary
  const trendSeries = trends?.[granularity] || []

  return (
    <div className="org-dashboard-stack">
      <section className="dark-card">
        <div className="analytics-toolbar-top">
          <div>
            <h2 className="dark-card-title">
              Analytics &amp; Business Intelligence &mdash; {organization.name}
            </h2>
            <p className="dark-card-subtitle">
              {overview?.date_range
                ? `Reporting Period: ${overview.date_range.start_date} to ${overview.date_range.end_date} (${overview.date_range.timezone})`
                : 'Business performance summary across queues, counters, and staff.'}
            </p>
          </div>
          <button
            type="button"
            className="btn btn-outline-dark btn-sm"
            onClick={() => loadAnalytics(appliedFilter)}
            disabled={loading}
          >
            {loading ? 'Refreshing...' : 'Refresh Analytics'}
          </button>
        </div>

        <div className="preset-pill-bar" role="group" aria-label="Date range presets">
          {DATE_PRESETS.map((item) => (
            <button
              key={item.value}
              type="button"
              className={`preset-pill ${preset === item.value ? 'active' : ''}`}
              onClick={() => handlePresetChange(item.value)}
            >
              {item.label}
            </button>
          ))}
        </div>

        {preset === 'custom' && (
          <form
            className="custom-range-form"
            onSubmit={handleApplyCustomRange}
          >
            <div className="dark-field">
              <label htmlFor="an-start-date">Start Date</label>
              <input
                id="an-start-date"
                type="date"
                value={customStart}
                onChange={(e) => setCustomStart(e.target.value)}
                required
              />
            </div>
            <div className="dark-field">
              <label htmlFor="an-end-date">End Date</label>
              <input
                id="an-end-date"
                type="date"
                value={customEnd}
                onChange={(e) => setCustomEnd(e.target.value)}
                required
              />
            </div>
            <button type="submit" className="btn btn-gradient">
              Apply Date Range
            </button>
          </form>
        )}

        <div className="export-bar">
          <div className="dark-field export-select-wrap">
            <label htmlFor="an-export-report">Export Report</label>
            <select
              id="an-export-report"
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
            >
              {EXPORT_REPORTS.map((rep) => (
                <option key={rep.value} value={rep.value}>
                  {rep.label}
                </option>
              ))}
            </select>
          </div>
          <div className="export-buttons">
            <button
              type="button"
              className="btn btn-outline-dark btn-sm"
              onClick={() => handleExport('csv')}
              disabled={Boolean(exportingFormat)}
            >
              {exportingFormat === 'csv' ? 'Exporting CSV...' : 'Export CSV'}
            </button>
            <button
              type="button"
              className="btn btn-gradient btn-sm"
              onClick={() => handleExport('pdf')}
              disabled={Boolean(exportingFormat)}
            >
              {exportingFormat === 'pdf' ? 'Exporting PDF...' : 'Export PDF'}
            </button>
          </div>
        </div>
      </section>

      {errorMessage && (
        <div className="dark-alert error" role="alert">
          <span>{errorMessage}</span>
          <button
            type="button"
            className="btn btn-ghost-dark btn-sm"
            onClick={() => setErrorMessage('')}
          >
            Dismiss
          </button>
        </div>
      )}

      {noticeMessage && (
        <div className="dark-alert success" role="status">
          <span>{noticeMessage}</span>
          <button
            type="button"
            className="btn btn-ghost-dark btn-sm"
            onClick={() => setNoticeMessage('')}
          >
            Dismiss
          </button>
        </div>
      )}

      {loading && !overview ? (
        <section className="dark-card">
          <div className="dark-empty-state">
            Loading organization analytics...
          </div>
        </section>
      ) : (
        <>
          <section className="dark-card">
            <div className="dark-card-header">
              <h3 className="dark-card-title">Live Queue Snapshot (Current)</h3>
              <p className="dark-card-subtitle">
                Real-time active counts across {organization.name}, independent
                of the date filter.
              </p>
            </div>
            <div className="workspace-kpis workspace-kpis-4">
              <div className="dark-kpi-card">
                <span className="kpi-label">Waiting Now</span>
                <strong className="kpi-value">{live?.waiting_now ?? 0}</strong>
              </div>
              <div className="dark-kpi-card">
                <span className="kpi-label">Serving Now</span>
                <strong className="kpi-value">{live?.serving_now ?? 0}</strong>
              </div>
              <div className="dark-kpi-card">
                <span className="kpi-label">Active Queues</span>
                <strong className="kpi-value">
                  {live?.active_queues ?? 0} / {live?.total_queues ?? 0}
                </strong>
              </div>
              <div className="dark-kpi-card">
                <span className="kpi-label">Active Counters</span>
                <strong className="kpi-value">
                  {live?.active_counters ?? 0} / {live?.total_counters ?? 0}
                </strong>
              </div>
            </div>
          </section>

          <section className="dark-card">
            <div className="dark-card-header">
              <h3 className="dark-card-title">
                Selected Period Metrics ({overview?.date_range?.start_date} &rarr;{' '}
                {overview?.date_range?.end_date})
              </h3>
              <p className="dark-card-subtitle">
                Calculated from recorded customer check-in and service timestamps.
              </p>
            </div>

            <div className="analytics-kpi-grid">
              <div className="dark-kpi-card">
                <span className="kpi-label">Total Tokens</span>
                <strong className="kpi-value">
                  {period?.total_tokens ?? 0}
                </strong>
              </div>
              <div className="dark-kpi-card">
                <span className="kpi-label">Completed Tokens</span>
                <strong className="kpi-value">
                  {period?.completed_tokens ?? 0}
                </strong>
              </div>
              <div className="dark-kpi-card">
                <span className="kpi-label">Skipped Tokens</span>
                <strong className="kpi-value">
                  {period?.skipped_tokens ?? 0}
                </strong>
              </div>
              <div className="dark-kpi-card">
                <span className="kpi-label">Cancelled / No-Show</span>
                <strong className="kpi-value">
                  {period?.cancelled_tokens ?? 0}
                </strong>
              </div>
              <div className="dark-kpi-card">
                <span className="kpi-label">Completion Rate</span>
                <strong className="kpi-value">
                  {period?.completion_rate_percent ?? 0}%
                </strong>
              </div>
              <div className="dark-kpi-card">
                <span className="kpi-label">Avg. Waiting Time</span>
                <strong className="kpi-value">
                  {formatMinutes(period?.average_waiting_minutes)}
                </strong>
              </div>
              <div className="dark-kpi-card">
                <span className="kpi-label">Avg. Service Duration</span>
                <strong className="kpi-value">
                  {formatMinutes(period?.average_service_minutes)}
                </strong>
              </div>
              <div className="dark-kpi-card">
                <span className="kpi-label">Max Waiting Time</span>
                <strong className="kpi-value">
                  {formatMinutes(period?.max_waiting_minutes)}
                </strong>
              </div>
            </div>
          </section>

          <div className="analytics-two-col">
            <section className="dark-card">
              <div className="dark-card-header org-section-head">
                <div>
                  <h3 className="dark-card-title">Token Volume Trends</h3>
                  <p className="dark-card-subtitle">
                    Completed vs skipped vs active traffic.
                  </p>
                </div>
                <div className="granularity-tabs">
                  {['daily', 'weekly', 'monthly'].map((gran) => (
                    <button
                      key={gran}
                      type="button"
                      className={`preset-pill sm ${granularity === gran ? 'active' : ''}`}
                      onClick={() => setGranularity(gran)}
                    >
                      {gran[0].toUpperCase() + gran.slice(1)}
                    </button>
                  ))}
                </div>
              </div>
              <VolumeTrendChart data={trendSeries} granularity={granularity} />
            </section>

            <section className="dark-card">
              <div className="dark-card-header">
                <h3 className="dark-card-title">Token Status Breakdown</h3>
                <p className="dark-card-subtitle">
                  Period status distribution across all organization queues.
                </p>
              </div>
              <StatusBreakdownCard periodSummary={period} />
            </section>
          </div>

          <section className="dark-card">
            <div className="dark-card-header">
              <h3 className="dark-card-title">
                Peak-Hour &amp; Busiest-Day Analysis
              </h3>
              <p className="dark-card-subtitle">
                Based on recorded customer check-in times.
              </p>
            </div>

            {trends && (trends.busiest_hours?.length > 0 || trends.busiest_days?.length > 0) && (
              <div className="workspace-kpis" style={{ marginBottom: 16 }}>
                <div className="dark-kpi-card">
                  <span className="kpi-label">Busiest Hour(s)</span>
                  <strong className="kpi-value kpi-text">
                    {trends.busiest_hours.map((h) => `${h.label} (${h.total})`).join(', ')}
                  </strong>
                </div>
                <div className="dark-kpi-card">
                  <span className="kpi-label">Quiet Hour(s)</span>
                  <strong className="kpi-value kpi-text">
                    {trends.quiet_hours.map((h) => `${h.label} (${h.total})`).join(', ')}
                  </strong>
                </div>
                <div className="dark-kpi-card">
                  <span className="kpi-label">Busiest Day(s)</span>
                  <strong className="kpi-value kpi-text">
                    {trends.busiest_days.map((d) => `${d.label} (${d.total})`).join(', ')}
                  </strong>
                </div>
              </div>
            )}

            <PeakHoursChart
              hourly={trends?.hourly_distribution || []}
              weekday={trends?.weekday_distribution || []}
              heatmap={trends?.arrival_heatmap || []}
            />
          </section>

          <section className="dark-card">
            <div className="dark-card-header">
              <h3 className="dark-card-title">Counter Performance</h3>
              <p className="dark-card-subtitle">
                Tokens handled, completion/skip counts, and current live
                workload per counter.
              </p>
            </div>

            {!performance?.counters?.length ? (
              <div className="dark-empty-state">
                No counters configured for {organization.name}.
              </div>
            ) : (
              <div className="analytics-table-wrap">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>Counter</th>
                      <th>Status</th>
                      <th>Handled</th>
                      <th>Completed</th>
                      <th>Skipped</th>
                      <th>Avg Wait</th>
                      <th>Avg Service</th>
                      <th>Live Workload</th>
                    </tr>
                  </thead>
                  <tbody>
                    {performance.counters.map((c) => (
                      <tr key={c.counter_id}>
                        <td>
                          <strong>{c.name}</strong>
                        </td>
                        <td>
                          <span
                            className={`status-chip ${c.is_active ? 'open' : 'closed'}`}
                          >
                            {c.is_active ? 'Active' : 'Inactive'}
                          </span>
                        </td>
                        <td>{c.tokens_handled}</td>
                        <td>{c.completed_tokens}</td>
                        <td>{c.skipped_tokens}</td>
                        <td>{formatMinutes(c.average_waiting_minutes)}</td>
                        <td>{formatMinutes(c.average_service_minutes)}</td>
                        <td>{c.current_workload}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="dark-card">
            <div className="dark-card-header">
              <h3 className="dark-card-title">Staff Performance &amp; Attribution</h3>
              <p className="dark-card-subtitle">
                {performance?.staff_attribution?.note}
              </p>
            </div>

            {performance?.staff_attribution && (
              <div className="auth-info-banner" style={{ marginBottom: 14 }}>
                Owner-operated tokens in period:{' '}
                <strong>
                  {performance.staff_attribution.owner_handled_tokens}
                </strong>{' '}
                &middot; Legacy/unattributed tokens:{' '}
                <strong>
                  {performance.staff_attribution.unattributed_tokens_count}
                </strong>
              </div>
            )}

            {!performance?.staff?.length ? (
              <div className="dark-empty-state">
                No staff members added to {organization.name} yet.
              </div>
            ) : (
              <div className="analytics-table-wrap">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>Staff Member</th>
                      <th>Role</th>
                      <th>Handled</th>
                      <th>Completed</th>
                      <th>Skipped</th>
                      <th>Avg Service</th>
                    </tr>
                  </thead>
                  <tbody>
                    {performance.staff.map((s) => (
                      <tr key={s.staff_id}>
                        <td>
                          <strong>{s.full_name}</strong>
                        </td>
                        <td>{s.role}</td>
                        <td>{s.tokens_handled}</td>
                        <td>{s.completed_tokens}</td>
                        <td>{s.skipped_tokens}</td>
                        <td>{formatMinutes(s.average_service_minutes)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="dark-card">
            <div className="dark-card-header">
              <h3 className="dark-card-title">Queue Performance Reports</h3>
              <p className="dark-card-subtitle">
                Per-queue throughput, wait bounds, and capacity utilization.
              </p>
            </div>

            {!performance?.queues?.length ? (
              <div className="dark-empty-state">
                No queues created for {organization.name} yet.
              </div>
            ) : (
              <div className="analytics-table-wrap">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>Queue</th>
                      <th>Counter</th>
                      <th>Joined</th>
                      <th>Completed</th>
                      <th>Skipped</th>
                      <th>Avg Wait</th>
                      <th>Max Wait</th>
                      <th>Avg Service</th>
                      <th>Utilization</th>
                    </tr>
                  </thead>
                  <tbody>
                    {performance.queues.map((q) => (
                      <tr key={q.queue_id}>
                        <td>
                          <strong>{q.name}</strong>{' '}
                          <code>{q.code_prefix}</code>
                        </td>
                        <td>{q.counter_name}</td>
                        <td>{q.total_joined}</td>
                        <td>{q.completed}</td>
                        <td>{q.skipped}</td>
                        <td>{formatMinutes(q.average_waiting_minutes)}</td>
                        <td>{formatMinutes(q.max_waiting_minutes)}</td>
                        <td>{formatMinutes(q.average_service_minutes)}</td>
                        <td>
                          {q.capacity_utilization_percent !== null
                            ? `${q.capacity_utilization_percent}% (${q.live_waiting}/${q.max_capacity})`
                            : 'Unlimited'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  )
}
