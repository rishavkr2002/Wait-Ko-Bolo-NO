const STEPS = [
  {
    step: 'Step 01',
    title: 'Configure Service Queues',
    description:
      'Create a virtual queue with a custom token prefix and average service duration per counter.',
  },
  {
    step: 'Step 02',
    title: 'Scan QR & Receive Digital Ticket',
    description:
      'Customers scan a QR code or open your queue link, enter their name, and get a digital ticket immediately without creating an account.',
  },
  {
    step: 'Step 03',
    title: 'Track Live Progress Anywhere',
    description:
      'Visitors monitor how many people remain ahead of them and their approximate wait time with real-time platform updates.',
  },
  {
    step: 'Step 04',
    title: 'Call Next & Serve Faster',
    description:
      'Staff call, skip, recall, or complete tickets cleanly while customer tracking pages and lobby display boards update automatically.',
  },
]

export function HowItWorksSection() {
  return (
    <section id="how-it-works" className="section-block section-alt">
      <div className="container">
        <div className="section-header">
          <span className="section-eyebrow">Workflow</span>
          <h2 className="section-title">How Wait Ko Bolo NO Works</h2>
          <p className="section-subtitle">
            Four streamlined steps turn unpredictable physical lines into calm,
            transparent digital queues.
          </p>
        </div>

        <div className="steps-grid">
          {STEPS.map((item) => (
            <article key={item.step} className="step-card">
              <span className="step-pill">{item.step}</span>
              <h3 className="step-title">{item.title}</h3>
              <p className="step-description">{item.description}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}
