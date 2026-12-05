// Profile and class-meeting calls (backend/main.py). All need a logged-in student.
import { request } from './client'
import type { CourseMeeting, CourseMeetingCreate, CourseMeetingUpdate, Profile, ProfileUpdate } from './types'

/** Send only the fields that changed. */
export function updateProfile(profileId: number, changes: ProfileUpdate): Promise<Profile> {
  return request<Profile>(`/profiles/${profileId}`, { method: 'PATCH', json: changes })
}

export function listMeetings(profileId: number): Promise<CourseMeeting[]> {
  return request<CourseMeeting[]>(`/profiles/${profileId}/meetings`)
}

/** Several meetings in one request: all are saved, or none (e.g. on an overlap, 409). */
export function createMeetings(profileId: number, meetings: CourseMeetingCreate[]): Promise<CourseMeeting[]> {
  return request<CourseMeeting[]>(`/profiles/${profileId}/meetings`, { json: meetings })
}

export function updateMeeting(meetingId: number, changes: CourseMeetingUpdate): Promise<CourseMeeting> {
  return request<CourseMeeting>(`/meetings/${meetingId}`, { method: 'PATCH', json: changes })
}

export function deleteMeeting(meetingId: number): Promise<void> {
  return request<void>(`/meetings/${meetingId}`, { method: 'DELETE' })
}
