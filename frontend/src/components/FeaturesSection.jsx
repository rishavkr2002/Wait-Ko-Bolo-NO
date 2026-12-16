const FEATURES = [
  {
    code: '01',
    title: 'Atomic Token Generation',
    description:
      'Every join request is locked at the database transaction layer so token numbers stay strictly sequential with zero duplicates.',
  },
  {
    code: '02',
    title: 'Live Position & ETA Tracking',
    description:
      'Customers look up their token code anytime to see exact people ahead, currently serving token, and dynamic wait estimates.',
  },
  {
    code: '03',
    title: 'One-Click Counter Control',
    description:
      'Front-desk staff advance queues with a single Call Next action that completes the active token and promotes the next customer.',
  },
  {
    code: '04',
    title: 'Multi-Queue Architecture',
    description:
      'Create separate queues with custom prefixes and service-time benchmarks for consultations, billing, registration, or pickup.',
  },
  {
    code: '05',
    title: 'Zero Hardware Required',
    description:
      'Runs seamlessly in any modern desktop or mobile browser—no thermal ticket printers or proprietary lobby kiosks needed.',
  },
  {
    code: '06',
    title: 'Organization-Ready Foundation',
    description:
      'Built on clean Django REST models ready for multi-tenant business accounts, analytics, and automated customer alerts.',
  },
]

export function FeaturesSection() {
  return (
    <section id="features" className="section-block">
      <div className="container">
        <div className="section-header">
          <span className="section-eyebrow">Platform Capabilities</span>
          <h2 className="section-title">
            Everything Needed to Eliminate Lobby Bottlenecks
          </h2>
          <p className="section-subtitle">
            Engineered for speed, clarity, and reliability from the first
            customer check-in to final service completion.
          </p>
        </div>

        <div className="features-grid">
          {FEATURES.map((feature) => (
            <article key={feature.code} className="feature-card">
              <div className="feature-code">{feature.code}</div>
              <h3 className="feature-title">{feature.title}</h3>
              <p className="feature-description">{feature.description}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}
