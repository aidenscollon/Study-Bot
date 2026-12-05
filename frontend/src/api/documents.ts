// Course-material calls (backend/documents.py): the files RAG searches.
import { request } from './client'
import type { CourseDocument } from './types'

/** Limits enforced by backend/knowledge_base.py, checked here before uploading. */
export const UPLOAD_TYPES = ['.pdf', '.txt', '.md']
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024

export function listDocuments(profileId: number): Promise<CourseDocument[]> {
  return request<CourseDocument[]>(`/profiles/${profileId}/documents`)
}

/**
 * Upload one file. The backend extracts the text, splits it into chunks and embeds
 * them, so this takes a few seconds for a long PDF.
 */
export function uploadDocument(profileId: number, file: File, courseCode: string | null): Promise<CourseDocument> {
  const form = new FormData()
  form.append('file', file)
  if (courseCode) form.append('course_code', courseCode)
  return request<CourseDocument>(`/profiles/${profileId}/documents`, { formData: form })
}

export function deleteDocument(documentId: number): Promise<void> {
  return request<void>(`/documents/${documentId}`, { method: 'DELETE' })
}

/** Why a file can't be uploaded, or null if it can. */
export function uploadProblem(file: File): string | null {
  const ext = file.name.includes('.') ? file.name.slice(file.name.lastIndexOf('.')).toLowerCase() : ''
  if (!UPLOAD_TYPES.includes(ext)) return 'Upload a PDF, .txt or .md file. For slides or Word documents, export to PDF first.'
  if (file.size > MAX_UPLOAD_BYTES) return 'That file is larger than 10 MB.'
  if (file.size === 0) return 'That file is empty.'
  return null
}
