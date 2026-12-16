const STEPS = [
  {
    step: 'Step 01',
    title: 'Configure Service Queues',
    description:
      'Create a virtual queue with a custom token prefix and average service duration per counter.',
  },
  {
    step: 'Step 02',
    title: 'Join & Receive Instant Token',
    description:
      'Customers enter their name to join remotely and receive a unique digital token code immediately.',
  },
  {
    step: 'Step 03',
    title: 'Track Live Progress Anywhere',
    description:
      'Visitors monitor how many tokens remain ahead of them and their estimated wait time in real time.',
  },
  {
    step: 'Step 04',
    title: 'Call Next & Serve Faster',
    description:
      'Staff call the next waiting token cleanly, updating live queue boards across every connected client.',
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
