import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { setToken } from '../../api/client'
import type { CourseDocument } from '../../api/types'
import { mockApi, PROFILE } from '../../test/mockApi'
import { renderApp } from '../../test/renderApp'

const DOC: CourseDocument = { document_id: 3, profile_id: 1, filename: 'lora_notes.md', course_code: 'CIS 4626',
  pages: 1, chunks: 3, characters: 2400, created_at: '2026-12-04T10:00:00Z' }

const base = {
  'GET /openapi.json': { status: 200, body: {} },
  'GET /auth/me': { status: 200, body: PROFILE },
  'GET /profiles/1/meetings': { status: 200, body: [] },
  'GET /profiles/1/exams': { status: 200, body: [] },
}

const section = () => within(screen.getByRole('region', { name: 'Course materials' }))

beforeEach(() => {
  setToken('token-123')
  window.location.hash = '#/profile'
})

describe('course materials', () => {
  it('lists uploaded files', async () => {
    mockApi({ ...base, 'GET /profiles/1/documents': { status: 200, body: [DOC] } })
    renderApp()
    expect(await screen.findByRole('cell', { name: 'lora_notes.md' })).toBeInTheDocument()
    expect(section().getByRole('cell', { name: 'CIS 4626' })).toBeInTheDocument()
  })

  it('uploads a file with its course and adds it to the list', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({
      ...base,
      'GET /profiles/1/documents': { status: 200, body: [] },
      'POST /profiles/1/documents': { status: 201, body: { ...DOC, document_id: 4, filename: 'week3.pdf', pages: 12, chunks: 27 } },
    })
    renderApp()
    await screen.findByText(/No materials yet/)
    await user.upload(section().getByLabelText('File'), new File(['%PDF-1.4'], 'week3.pdf', { type: 'application/pdf' }))
    await user.type(section().getByLabelText('Course (optional)'), 'CIS 4626')
    await user.click(section().getByRole('button', { name: 'Upload' }))

    expect(await screen.findByText('week3.pdf added: 12 pages, 27 chunks.')).toBeInTheDocument()
    expect(section().getByRole('cell', { name: 'week3.pdf' })).toBeInTheDocument()
    const form = calls.find((c) => c.key === 'POST /profiles/1/documents')!.init.body as FormData
    expect((form.get('file') as File).name).toBe('week3.pdf')
    expect(form.get('course_code')).toBe('CIS 4626')
  })

  it('rejects the wrong file type or a file over 10 MB before uploading', async () => {
    const user = userEvent.setup({ applyAccept: false })
    const { calls } = mockApi({ ...base, 'GET /profiles/1/documents': { status: 200, body: [] } })
    renderApp()
    await screen.findByText(/No materials yet/)
    await user.upload(section().getByLabelText('File'), new File(['x'], 'slides.pptx'))
    expect(screen.getByText(/export to PDF first/)).toBeInTheDocument()

    const big = new File(['x'], 'huge.pdf')
    Object.defineProperty(big, 'size', { value: 11 * 1024 * 1024 })
    await user.upload(section().getByLabelText('File'), big)
    expect(screen.getByText('That file is larger than 10 MB.')).toBeInTheDocument()
    expect(calls.some((c) => c.key.startsWith('POST'))).toBe(false)
  })

  it('shows the server’s reason when a file can’t be read', async () => {
    const user = userEvent.setup()
    mockApi({
      ...base,
      'GET /profiles/1/documents': { status: 200, body: [] },
      'POST /profiles/1/documents': { status: 422, body: { detail: 'No text could be extracted. If this is a scanned PDF, it needs OCR first.' } },
    })
    renderApp()
    await screen.findByText(/No materials yet/)
    await user.upload(section().getByLabelText('File'), new File(['%PDF'], 'scan.pdf'))
    await user.click(section().getByRole('button', { name: 'Upload' }))
    expect(await screen.findByText(/needs OCR first/)).toBeInTheDocument()
  })

  it('asks before deleting a file', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({
      ...base,
      'GET /profiles/1/documents': { status: 200, body: [DOC] },
      'DELETE /documents/3': { status: 204 },
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Delete lora_notes.md' }))
    await user.click(section().getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(section().queryByRole('cell', { name: 'lora_notes.md' })).not.toBeInTheDocument())
    expect(calls.some((c) => c.key === 'DELETE /documents/3')).toBe(true)
  })
})

describe('course materials: load errors', () => {
  it('offers to try again when the list cannot be loaded', async () => {
    const user = userEvent.setup()
    let fail = true
    mockApi({
      ...base,
      'GET /profiles/1/documents': () =>
        fail ? { status: 503, body: { detail: 'Try again shortly.' } } : { status: 200, body: [DOC] },
    })
    renderApp()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Could not load your materials. Try again shortly.')
    fail = false
    await user.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('cell', { name: 'lora_notes.md' })).toBeInTheDocument()
  })
})
