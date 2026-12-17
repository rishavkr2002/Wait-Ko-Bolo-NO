const FEATURES = [
  {
    code: '01',
    title: 'QR Check-In & Digital Tickets',
    description:
      'Let customers join queues by scanning a QR code without creating an account, receiving an instant digital ticket in fair sequential order.',
  },
  {
    code: '02',
    title: 'Live Waiting Status & Estimates',
    description:
      'Customers check their private tracking link anytime to see people ahead, the ticket currently being served, and approximate wait times.',
  },
  {
    code: '03',
    title: 'Multi-Counter Queue Control',
    description:
      'Manage multiple service counters from one place—call the next customer, or skip, recall, and complete tickets with a single click.',
  },
  {
    code: '04',
    title: 'Organized Service Queues',
    description:
      'Create separate queues with custom ticket prefixes, capacity limits, pause/resume controls, and service-time benchmarks for every desk.',
  },
  {
    code: '05',
    title: 'Live Reception Display Boards',
    description:
      'Show real-time now-serving updates on any lobby screen or browser without exposing customer phone numbers or private details.',
  },
  {
    code: '06',
    title: 'Staff Roles, Analytics & Alerts',
    description:
      'Manage staff permissions, view business performance insights with CSV and PDF reports, and control customer notification preferences.',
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
            Built for speed, clarity, and a calmer waiting experience from the
            first customer check-in to final service completion.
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
