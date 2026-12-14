import { useState } from 'react'
import { ImageOff } from 'lucide-react'
import { safeUrl } from '../lib/api'

/** Display only the provider's image, with a stable frame when a hotlink fails. */
export function ProviderPhoto({
  src,
  alt,
  className = '',
}: {
  src?: string | null
  alt: string
  className?: string
}) {
  const [failedUrl, setFailedUrl] = useState('')
  const [loadedUrl, setLoadedUrl] = useState('')
  const url = safeUrl(src)
  if (!url) return null
  const failed = failedUrl === url
  return (
    <div
      className={`provider-photo ${className}`}
      data-state={failed ? 'error' : loadedUrl === url ? 'loaded' : 'loading'}
    >
      {failed ? (
        <span className="photo-unavailable" role="img" aria-label={`Không tải được ảnh ${alt}`}>
          <ImageOff size={22} aria-hidden="true" />
          <span>Ảnh tạm thời không tải được</span>
        </span>
      ) : (
        <img
          src={url}
          alt={alt}
          loading="lazy"
          decoding="async"
          referrerPolicy="no-referrer"
          onLoad={() => setLoadedUrl(url)}
          onError={() => setFailedUrl(url)}
        />
      )}
    </div>
  )
}
