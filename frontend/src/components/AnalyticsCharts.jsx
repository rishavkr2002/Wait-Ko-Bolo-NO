export function VolumeTrendChart({ data = [], granularity = 'daily' }) {
  if (!data || data.length === 0) {
    return (
      <div className="dark-empty-state">
        No token volume recorded for the selected {granularity} period.
      </div>
    )
  }

  const maxTotal = Math.max(1, ...data.map((d) => d.total || 0))
  const chartHeight = 190
  const barWidth = Math.max(24, Math.min(48, Math.floor(540 / data.length) - 10))
  const svgWidth = Math.max(360, data.length * (barWidth + 14) + 32)

  return (
    <div className="chart-scroll-wrap">
      <div className="chart-legend">
        <span className="legend-item">
          <span className="legend-dot completed" /> Completed
        </span>
        <span className="legend-item">
          <span className="legend-dot skipped" /> Skipped
        </span>
        <span className="legend-item">
          <span className="legend-dot active" /> Waiting / Serving / Other
        </span>
      </div>

      <svg
        viewBox={`0 0 ${svgWidth} ${chartHeight + 40}`}
        className="analytics-svg-chart"
        role="img"
        aria-label={`${granularity} token volume bar chart`}
      >
        {data.map((item, idx) => {
          const x = 16 + idx * (barWidth + 14)
          const totalH = Math.round((item.total / maxTotal) * (chartHeight - 24))
          const completedH =
            item.total > 0
              ? Math.round((item.completed / item.total) * totalH)
              : 0
          const skippedH =
            item.total > 0
              ? Math.round((item.skipped / item.total) * totalH)
              : 0
          const otherH = Math.max(0, totalH - completedH - skippedH)

          const yCompleted = chartHeight - completedH
          const ySkipped = yCompleted - skippedH
          const yOther = ySkipped - otherH

          const shortLabel =
            granularity === 'monthly'
              ? item.period.slice(0, 7)
              : item.period.slice(5)

          return (
            <g key={item.period}>
              <title>
                {`${item.period}: Total ${item.total} | Completed ${item.completed} | Skipped ${item.skipped} | Waiting ${item.waiting}`}
              </title>
              {otherH > 0 && (
                <rect
                  x={x}
                  y={yOther}
                  width={barWidth}
                  height={otherH}
                  rx={4}
                  fill="#3b82f6"
                />
              )}
              {skippedH > 0 && (
                <rect
                  x={x}
                  y={ySkipped}
                  width={barWidth}
                  height={skippedH}
                  rx={4}
                  fill="#f59e0b"
                />
              )}
              {completedH > 0 && (
                <rect
                  x={x}
                  y={yCompleted}
                  width={barWidth}
                  height={completedH}
                  rx={4}
                  fill="#10b981"
                />
              )}
              <text
                x={x + barWidth / 2}
                y={Math.max(12, chartHeight - totalH - 6)}
                textAnchor="middle"
                fill="#cbd5e1"
                fontSize="11"
                fontWeight="700"
              >
                {item.total}
              </text>
              <text
                x={x + barWidth / 2}
                y={chartHeight + 18}
                textAnchor="middle"
                fill="#94a3b8"
                fontSize="10"
              >
                {shortLabel}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

export function StatusBreakdownCard({ periodSummary }) {
  const total = periodSummary?.total_tokens || 0
  if (total === 0) {
    return (
      <div className="dark-empty-state">
        No status distribution available for this period.
      </div>
    )
  }

  const rows = [
    {
      label: 'Completed',
      count: periodSummary.completed_tokens || 0,
      color: '#10b981',
    },
    {
      label: 'Serving',
      count: periodSummary.serving_tokens || 0,
      color: '#3b82f6',
    },
    {
      label: 'Waiting',
      count: periodSummary.waiting_tokens || 0,
      color: '#8b5cf6',
    },
    {
      label: 'Skipped',
      count: periodSummary.skipped_tokens || 0,
      color: '#f59e0b',
    },
    {
      label: 'Cancelled / No-Show',
      count: periodSummary.cancelled_tokens || 0,
      color: '#ef4444',
    },
  ]

  return (
    <div className="status-bars-stack">
      {rows.map((row) => {
        const pct = Math.round((row.count / total) * 100)
        return (
          <div key={row.label} className="status-bar-row">
            <div className="status-bar-meta">
              <span>{row.label}</span>
              <strong>
                {row.count} ({pct}%)
              </strong>
            </div>
            <div className="status-bar-track">
              <div
                className="status-bar-fill"
                style={{ width: `${pct}%`, background: row.color }}
              />
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function PeakHoursChart({ hourly = [], weekday = [], heatmap = [] }) {
  if (hourly.length === 0 && weekday.length === 0) {
    return (
      <div className="dark-empty-state">
        No arrival timestamps recorded in this date range to compute peak hours
        or busiest days.
      </div>
    )
  }

  const maxHourTotal = Math.max(1, ...hourly.map((h) => h.total))
  const maxDayTotal = Math.max(1, ...weekday.map((d) => d.total))
  const maxCellTotal = Math.max(1, ...heatmap.map((c) => c.total))

  return (
    <div className="peaks-grid">
      <div className="peak-subcard">
        <h4 className="peak-subtitle">Observed Hourly Arrivals</h4>
        <div className="status-bars-stack">
          {hourly.map((h) => {
            const pct = Math.round((h.total / maxHourTotal) * 100)
            return (
              <div key={h.hour} className="status-bar-row">
                <div className="status-bar-meta">
                  <span>{h.label}</span>
                  <strong>{h.total} token(s)</strong>
                </div>
                <div className="status-bar-track">
                  <div
                    className="status-bar-fill"
                    style={{
                      width: `${pct}%`,
                      background: 'linear-gradient(90deg, #3b82f6, #7c3aed)',
                    }}
                  />
                </div>
              </div>
            )
          })}
        </div>
      </div>

      <div className="peak-subcard">
        <h4 className="peak-subtitle">Observed Weekday Distribution</h4>
        <div className="status-bars-stack">
          {weekday.map((d) => {
            const pct = Math.round((d.total / maxDayTotal) * 100)
            return (
              <div key={d.weekday} className="status-bar-row">
                <div className="status-bar-meta">
                  <span>{d.label}</span>
                  <strong>{d.total} token(s)</strong>
                </div>
                <div className="status-bar-track">
                  <div
                    className="status-bar-fill"
                    style={{
                      width: `${pct}%`,
                      background: 'linear-gradient(90deg, #0ea5e9, #6366f1)',
                    }}
                  />
                </div>
              </div>
            )
          })}
        </div>

        {heatmap.length > 0 && (
          <div style={{ marginTop: 16 }}>
            <h4 className="peak-subtitle">Arrival Heatmap (Day &times; Hour)</h4>
            <div className="heatmap-chips">
              {heatmap.map((cell) => {
                const intensity = 0.2 + 0.75 * (cell.total / maxCellTotal)
                return (
                  <div
                    key={`${cell.weekday}-${cell.hour}`}
                    className="heatmap-chip"
                    style={{
                      background: `rgba(59, 130, 246, ${intensity.toFixed(2)})`,
                    }}
                    title={`${cell.weekday_label} ${cell.hour_label}: ${cell.total} arrival(s)`}
                  >
                    <span>
                      {cell.weekday_label} {cell.hour_label}
                    </span>
                    <strong>{cell.total}</strong>
                  </div>
                )
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
