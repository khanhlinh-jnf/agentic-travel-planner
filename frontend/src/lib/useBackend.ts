import { useCallback, useEffect, useState } from 'react'
import { waitForBackend } from './api'
import type { Capabilities } from './types'

export function useBackend() {
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null)
  const [status, setStatus] = useState<'connecting' | 'ready' | 'offline'>('connecting')
  const [slow, setSlow] = useState(false)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    let disposed = false
    setStatus('connecting')
    setSlow(false)
    const timer = window.setTimeout(() => setSlow(true), 4000)
    void waitForBackend(controller.signal)
      .then((value) => {
        if (disposed) return
        setCapabilities(value)
        setStatus('ready')
      })
      .catch(() => {
        if (!disposed) setStatus('offline')
      })
      .finally(() => clearTimeout(timer))
    return () => {
      disposed = true
      controller.abort()
      clearTimeout(timer)
    }
  }, [attempt])
  const retry = useCallback(() => {
    setAttempt((current) => current + 1)
  }, [])
  return { capabilities, status, slow, retry }
}
