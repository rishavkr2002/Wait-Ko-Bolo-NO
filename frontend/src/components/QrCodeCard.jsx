import QRCode from 'qrcode'
import { useEffect, useState } from 'react'
import { buildPublicUrl, navigateToPath } from '../utils/publicUrl'

export function QrCodeCard({ queue }) {
  const publicPath = queue.public_join_path || `/q/${queue.public_slug}`
  const publicUrl = buildPublicUrl(publicPath)

  const [qrDataUrl, setQrDataUrl] = useState('')
  const [qrError, setQrError] = useState('')
  const [copied, setCopied] = useState(false)
  const [shareNote, setShareNote] = useState('')

  useEffect(() => {
    let active = true
    QRCode.toDataURL(publicUrl, {
      width: 240,
      margin: 2,
      color: {
        dark: '#0f172a',
        light: '#ffffff',
      },
    })
      .then((dataUrl) => {
        if (active) {
          setQrDataUrl(dataUrl)
          setQrError('')
        }
      })
      .catch(() => {
        if (active) {
          setQrError('Unable to generate QR code.')
        }
      })

    return () => {
      active = false
    }
  }, [publicUrl])

  async function handleCopyLink() {
    setShareNote('')
    try {
      await navigator.clipboard.writeText(publicUrl)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      setShareNote('Copy the link shown above manually.')
    }
  }

  async function handleShare() {
    setShareNote('')
    if (navigator.share) {
      try {
        await navigator.share({
          title: `Join ${queue.name} — WKBN`,
          text: `Join the virtual queue for ${queue.name} on Wait Ko Bolo NO.`,
          url: publicUrl,
        })
        return
      } catch {
        // Fall back to copy if user dismissed or share unavailable
      }
    }
    await handleCopyLink()
    setShareNote('Public queue link copied to clipboard.')
  }

  return (
    <div className="qr-panel">
      <div className="qr-visual-wrap">
        {qrError ? (
          <div className="dark-empty-state">{qrError}</div>
        ) : qrDataUrl ? (
          <img
            src={qrDataUrl}
            alt={`QR code for ${queue.name}`}
            className="qr-code-img"
            width={160}
            height={160}
          />
        ) : (
          <div className="qr-loading-box">Generating QR...</div>
        )}
      </div>

      <div className="qr-meta-col">
        <div className="qr-title">Public Customer Join QR &amp; Link</div>
        <p className="dark-queue-meta">
          Customers can scan this QR code or open the link below to join{' '}
          <strong>{queue.name}</strong> without signing in.
        </p>

        <div className="qr-url-box">
          <code>{publicUrl}</code>
        </div>

        <div className="dark-queue-actions">
          <button
            type="button"
            className="btn btn-gradient btn-sm"
            onClick={() => navigateToPath(publicPath)}
          >
            Open Join Page
          </button>
          <button
            type="button"
            className="btn btn-outline-dark btn-sm"
            onClick={handleCopyLink}
          >
            {copied ? 'Copied!' : 'Copy Link'}
          </button>
          <button
            type="button"
            className="btn btn-outline-dark btn-sm"
            onClick={handleShare}
          >
            Share
          </button>
          {qrDataUrl && (
            <a
              href={qrDataUrl}
              download={`wkbn-${queue.public_slug}-qr.png`}
              className="btn btn-outline-dark btn-sm"
            >
              Download QR Code (PNG)
            </a>
          )}
        </div>

        {shareNote && <p className="approx-note">{shareNote}</p>}
      </div>
    </div>
  )
}
