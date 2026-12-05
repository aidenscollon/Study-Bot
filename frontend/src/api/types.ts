// TypeScript mirrors of the backend's Pydantic schemas (backend/schemas.py).
// Keep the two in sync: if a field is added or renamed there, change it here too.
// Timestamps arrive as ISO-8601 strings in UTC (ending in "Z").

// ---- profiles --------------------------------------------------------------

/** 1 = Freshman ... 4 = Senior, 5 = Graduate (schemas.Year) */
export type Year = 1 | 2 | 3 | 4 | 5;

/** 1 = Morning, 2 = Afternoon, 3 = Evening, 4 = Night (schemas.PreferredTimeOfDay) */
export type PreferredTime = 1 | 2 | 3 | 4;

/** The usual length of most sessions (schemas.SessionLength); ranges in profile/options.ts */
export type SessionLength = 'short' | 'medium' | 'long';

export interface ProfileFields {
  username: string;
  major: string;
  year: Year;
  study_hours_week: number;
  max_session_minutes: number; // no session is ever longer than this
  session_length: SessionLength;
  preferred_time: PreferredTime;
}

export interface Profile extends ProfileFields {
  profile_id: number;
}

/** POST /profiles (sign-up) */
export interface ProfileCreate extends ProfileFields {
  password: string;
}

/** PATCH /profiles/{id}: send only the fields that change */
export type ProfileUpdate = Partial<ProfileFields>;

// ---- class meetings --------------------------------------------------------

export type Day = 'Mon' | 'Tue' | 'Wed' | 'Thu' | 'Fri' | 'Sat' | 'Sun';

export interface CourseMeetingCreate {
  course_code: string;
  course_name?: string | null;
  meeting_day: Day;
  start_time: string; // "HH:MM", 24-hour
  end_time: string;
}

export interface CourseMeeting extends CourseMeetingCreate {
  meeting_id: number;
  profile_id: number;
  course_name: string | null;
}

export type CourseMeetingUpdate = Partial<CourseMeetingCreate>;

// ---- exams -------------------------------------------------------------------

export interface ExamCreate {
  course_code: string;
  title?: string | null; // e.g. "Midterm 2"
  exam_date: string; // "YYYY-MM-DD"
}

export interface Exam extends ExamCreate {
  exam_id: number;
  profile_id: number;
  title: string | null;
}

// ---- auth ------------------------------------------------------------------

export interface Token {
  access_token: string;
  token_type: 'bearer';
  profile_id: number;
  expires_at: string;
}

// ---- conversations ---------------------------------------------------------

export type Route = 'schedule' | 'course_question' | 'study_advice';
export type RouterName = 'langchain' | 'keyword' | 'fallback';

export interface Conversation {
  conversation_id: number;
  profile_id: number;
  title: string | null;
  created_at: string;
  updated_at: string;
}

/** A course-material excerpt the reply could cite as [Source n]. */
export interface Source {
  n: number;
  document_id: number;
  filename: string;
  page: number | null;
  course_code: string | null;
  snippet: string;
  relevance: number | null; // cosine similarity to the search query, 1.0 = same meaning
}

export type GroundingStatus = 'grounded' | 'weak_retrieval' | 'uncited' | 'invalid_citations';

/** Live signals on course-question replies (backend/grounding.py). */
export interface Grounding {
  status: GroundingStatus;
  note: string; // a sentence meant to be shown to the student
  cited: number[];
  invalid_citations: number[];
  top_relevance: number | null;
  threshold: number;
}

export interface Message {
  message_id: number;
  conversation_id: number;
  role: 'user' | 'assistant';
  content: string; // the student's text, or the reply in Markdown
  created_at: string;
  // user turns
  route: Route | null;
  router: RouterName | null;
  search_query: string | null;
  prompt: string | null; // the full prompt sent to the model
  // assistant turns
  is_schedule: boolean;
  schedule_version: number | null;
  model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  thinking_tokens: number | null;
  truncated: boolean;
  grounding: Grounding | null;
  sources: Source[];
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

/** POST /conversations/{id}/messages */
export interface TurnResponse {
  user_message: Message;
  assistant_message: Message;
}

// ---- course materials (RAG) ------------------------------------------------

/** Named CourseDocument so it doesn't clash with the browser's built-in Document type. */
export interface CourseDocument {
  document_id: number;
  profile_id: number;
  filename: string;
  course_code: string | null;
  pages: number;
  chunks: number;
  characters: number;
  created_at: string;
}
