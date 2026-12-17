# WKBN Web Interface

This folder contains the browser interface for **Wait Ko Bolo NO (WKBN)**, including:

- **Public Product Landing Page:** Overview of queue capabilities, workflow, and live workspace preview.
- **Business & Staff Workspace:** Manage organizations, queues, service counters, staff permissions, analytics reports, and notification settings.
- **Customer Public Pages:** QR-ready queue join pages (`/q/<handle>`), live digital ticket tracking (`/track/<code>`), and lobby display boards (`/display/<business-handle>`).

## Local Commands

```bash
npm install
npm run dev -- --host 127.0.0.1
```

Verify code quality and build output:

```bash
npm run lint
npm run build
```
