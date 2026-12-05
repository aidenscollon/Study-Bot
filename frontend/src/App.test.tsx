import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import App from './App'

describe('App shell', () => {
  it('shows the backend as connected when it answers', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 200 }))
    render(<App />)
    expect(screen.getByRole('heading', { name: 'Study Bot' })).toBeInTheDocument()
    expect(await screen.findByText('Backend connected')).toBeInTheDocument()
    expect(vi.mocked(fetch).mock.calls[0][0]).toBe('/api/openapi.json')
  })

  it('explains how to start the backend when it is offline', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    render(<App />)
    expect(await screen.findByText('Backend offline')).toBeInTheDocument()
    expect(screen.getByText(/uvicorn main:api/)).toBeInTheDocument()
  })
})

describe('backend status', () => {
  it('keeps retrying while offline and switches to connected', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValue(new Response('{}', { status: 200 }))
    render(<App />)
    expect(await screen.findByText('Backend offline')).toBeInTheDocument()
    await vi.advanceTimersByTimeAsync(5000)
    expect(await screen.findByText('Backend connected')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(2)
    vi.useRealTimers()
  })
})
