// Reads the weekly schedule out of a schedule reply, so it can be drawn as a calendar.
//
// The schedule system prompt (prompts/system_prompt.md) asks for a "## Weekly Schedule"
// section holding a table with the columns Day | Start | End | Minutes | Focus, then a
// "Total: X h Y min across N sessions." line. The model leaves the Focus column out when
// it doesn't know what any session is for, and writes "Open" for single sessions it
// doesn't know. This splits the reply into that schedule and the rest of the text
// (Assessment, Rationale, Risk to Watch). If no rows can be read, it returns null and
// the reply is shown as written.
import type { Day } from '../api/types'
import { DAYS } from '../profile/time'

export interface StudySession {
  day: Day
  start: string // "HH:MM"
  end: string
  minutes: number
  focus: string // e.g. "BIO 3224: metabolic pathway mapping"; "" when the table has no Focus column
}

export interface ScheduleReply {
  sessions: StudySession[]
  /** e.g. "18 h 0 min across 5 sessions", without "Total:" */
  total: string | null
  /** The reply without the Weekly Schedule section (Assessment, Rationale, Risk...). */
  text: string
}

const HEADING = /^#{1,3}\s*\**\s*Weekly Schedule\s*\**\s*$/im
const NEXT_HEADING = /^#{1,3}\s/m
// [ \t] rather than \s throughout: \s also matches newlines, and on a table without a
// Focus column it would carry the match into the next row and swallow it as the "focus".
const ROW =
  /^\|[ \t]*\**([A-Za-z]{3,9})\**[ \t]*\|[ \t]*\**(\d{1,2}:\d{2})\**[ \t]*\|[ \t]*\**(\d{1,2}:\d{2})\**[ \t]*\|[ \t]*\**(\d+)\**[ \t]*(?:\|[ \t]*(.*?)[ \t]*\|?[ \t]*)?$/gm
const TOTAL = /^\s*\**Total:?\**:?\s*(.+?)\.?\s*$/im

function toDay(word: string): Day | null {
  const d = (word.charAt(0).toUpperCase() + word.slice(1, 3).toLowerCase()) as Day
  return DAYS.includes(d) ? d : null
}

const pad = (t: string) => t.padStart(5, '0') // "7:30" -> "07:30"

export function parseScheduleReply(markdown: string): ScheduleReply | null {
  const heading = HEADING.exec(markdown)
  if (!heading) return null
  const sectionStart = heading.index
  const afterHeading = sectionStart + heading[0].length
  const rest = markdown.slice(afterHeading)
  const next = NEXT_HEADING.exec(rest)
  const section = next ? rest.slice(0, next.index) : rest
  const sectionEnd = afterHeading + section.length

  const sessions: StudySession[] = []
  for (const m of section.matchAll(ROW)) {
    const day = toDay(m[1])
    if (!day) continue // e.g. the header row ("Day | Start | ...")
    sessions.push({ day, start: pad(m[2]), end: pad(m[3]), minutes: Number(m[4]), focus: (m[5] ?? '').replace(/\*\*/g, '').trim() })
  }
  if (!sessions.length) return null

  const total = TOTAL.exec(section)?.[1]?.replace(/\*\*/g, '').trim() ?? null
  const text = (markdown.slice(0, sectionStart).trimEnd() + '\n\n' + markdown.slice(sectionEnd).trimStart()).trim()
  return { sessions, total, text }
}

/** "BIO 3224: metabolic pathway mapping" -> ["BIO 3224", "metabolic pathway mapping"] */
export function splitFocus(focus: string): [string, string] {
  const i = focus.indexOf(':')
  return i > 0 && i <= 24 ? [focus.slice(0, i).trim(), focus.slice(i + 1).trim()] : [focus, '']
}

/** True when the reply doesn't say what the session is for: no Focus column, or "Open". */
export function isOpenFocus(focus: string): boolean {
  return /^(open|-|—|–)?$/i.test(focus.trim())
}
