import { screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { mockApi } from './test/mockApi'
import { renderApp } from './test/renderApp'

describe('backend status', () => {
  it('shows the backend as connected when it answers', async () => {
    mockApi({ 'GET /openapi.json': { status: 200, body: {} } })
    renderApp()
    expect(screen.getByRole('heading', { name: 'Study Bot' })).toBeInTheDocument()
    expect(await screen.findByText('Backend connected')).toBeInTheDocument()
  })

  it('explains how to start the backend when it is offline', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    renderApp()
    expect(await screen.findByText('Backend offline')).toBeInTheDocument()
    expect(screen.getByText(/uvicorn main:api/)).toBeInTheDocument()
  })

  it('keeps retrying while offline and switches to connected', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValue(new Response('{}', { status: 200 }))
    renderApp()
    expect(await screen.findByText('Backend offline')).toBeInTheDocument()
    await vi.advanceTimersByTimeAsync(5000)
    expect(await screen.findByText('Backend connected')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(2)
    vi.useRealTimers()
  })
})
