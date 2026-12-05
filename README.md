**Name:** Aiden Scollon
**Course:** CIS 4626 - Introduction to Deep Learning and LLMs
**Domain:** Academic Tutoring and Study Schedule Planning

# Study Bot

An AI powered application aiming to help college students
plan their weekly schedule and get answers to difficult
questions they have about course material.

With Study Bot, students can:

- Build a study schedule around their class meeting commitments and preferred study habits
- Get answers to questions they have about course topics using real, uploaded course materials
- Refine their schedules and iterate upon model responses
- Get general study advice and tips

## Architecture

```mermaid
flowchart TD
    UI["<b>User interface</b> (React + TypeScript)<br/>Profile page | Request box | Reply with schedule calendar, sources, prompt inspector"]
    API["<b>FastAPI backend</b><br/>auth, profiles, classes, conversations, documents"]
    ROUTE["<b>LangChain router</b> (LCEL chain)<br/>schedule | course_question | study_advice<br/>keyword rules as fallback"]
    RAG["<b>RAG</b> (course questions only)<br/>MMR search of this student's chunks in Chroma"]
    PROMPT["<b>Prompt engineering layer</b><br/>system prompt: role + profile (+ class times)<br/>user prompt: request + relevant fields + format rules + excerpts"]
    LLM["<b>LLM call</b><br/>Google Gemini via google-genai"]
    OUT["<b>Output</b><br/>citation check, schedule versioning, saved to SQLite"]
    DB[("SQLite<br/>profiles, classes,<br/>conversations, messages")]
    VS[("Chroma<br/>embedded chunks of<br/>uploaded materials")]

    UI -- "/api (Vite proxy)" --> API
    API --> ROUTE --> RAG --> PROMPT --> LLM --> OUT
    ROUTE -- "schedule, study_advice" --> PROMPT
    OUT -- "reply" --> UI
    UI -. "follow-up request" .-> API
    API <--> DB
    RAG <--> VS
```

## Data Flow

### 1. Profile Creation

Student create a profile with their major, year, weekly study hours, session length, and preferred time of day.
They then input their class schedule, giving course code, course name, and meeting days and times.

### 2. Course Material Uploads

Users are able to upload their course documents, in the form of .txt, .md, or .pdf (up to 10 MB), which is then split into overlapping chunks. These chunks are sent to a Gemini embedding model and stored in a backend Chroma database, linked to a student's profile ID, the respective file name, as well as the page number and associated course code if applicable.

### 3. Messaging and Conversations

Users are able to send messages up to 2,000 characters to the backend Gemini 3.6 Flash model. These messages are stored in unique conversations, with the backend keeping track of up to 20 messages in each conversation, which is passed to the model as additional context. If a user generated a schedule in the conversation, the most recent schedule is always sent to the model, no matter how many messages back it was created.

### 3.a. Message Routing

A LangChain chain asks Gemini to classify each message into one of three types: schedule, course_question, and study_advice. Each of these three message types use different system prompts and tool calling functionality depends on the type of message.

#### schedule

- User asks to make a new schedule or modify an existing one.
- No tool calling, model response depends entirely on user prompt, profile information, and previous messages/schedules (if applicable)

#### course_question

- User asks a specifc question about a course topic
- Once classified, the model will turn the user question into a search query, that is then embedded as a vector and used to find the most similar uploaded chunks
- The closest 16 chunks are chosen. From this, the 4 most relevant, non-repetitive chunks are chosen using Maximal Marginal Relevance (MMR).

### study_advice

- User questions not asking to build a schedule or not specific to any course; general advice and tips
- No RAG framework, typically built off general knowledge

### 3.b. Prompt Building

Based on the model determined question type, the server will pick a system prompt template from the prompts/ folder. It will fill the tepmlate with the student's profile data, being rebuilt with each message to ensure that any and all profile edits are accounted for immediately.
Based on the message type, the user prompt will be injected with the most relevant profile data, formatting instruction, worked examples, and for a course_question, relevant excerpts from uploaded materials.

### 4. Model Response Validation

After the system and user prompts are build and sent to the Gemini 3.6 Flash model, the application checks the model's response for accuracy and hallucinations. For course questinons, the server will check the model's citations, ensuring that the sources the model cited are in fact real, and are relevant to the question. The full response and prompts, along with additional metadata is saved to a backndn SQLite database.

### 5. Refinemnet Loop

Follow-up messages ("Keep Friday free"), go through the same pipeline as all other messages. Previous messages are injected into prompts as additional context for the model. For schedule refinement requests, the model is explicitly prompted to start its response with a "What changed" section, giving explicit details as to what changed based on what the user asked for while keeping everything that was not asked to be changed.

## Project structure

```
Study-Bot/
├── backend/                 FastAPI API (Python)
│   ├── main.py              app setup, profile and class endpoints
│   ├── auth.py              sign-up, login tokens, ownership checks
│   ├── conversations.py     conversation and message endpoints
│   ├── documents.py         course-material upload / list / delete
│   ├── chat.py              one chat turn: route, retrieve, prompt, call, save
│   ├── routing.py           LangChain router chain + keyword fallback
│   ├── knowledge_base.py    RAG: chunking, embeddings, Chroma, MMR retrieval
│   ├── grounding.py         citation and retrieval checks on each answer
│   ├── prompt_builder.py    system prompt from template + profile
│   ├── user_prompt_builder.py  per-turn user prompt
│   ├── llm.py               Gemini client, errors, retries
│   ├── lc_gemini.py         LangChain wrappers for Gemini (chat + embeddings)
│   ├── models.py, schemas.py, database.py   SQLite tables, API schemas, sessions
│   └── tests/               pytest suite
├── frontend/                React + TypeScript (Vite), see frontend/README.md
├── prompts/                 prompt templates (system prompts, user prompts, router, few-shot example)
├── evaluation/              evaluation harness, test scenarios, sample course materials, reports
│   ├── materials/           sample notes used for RAG tests and demos
│   └── report/              the evaluation run used in the project report
├── requirements.txt         Python dependencies
├── pytest.ini               test configuration
└── .env.example             template for your .env (secrets are never committed)
```

## What it does

| Required component                | How Study Bot covers it                                                                                                                                                                                                                                                                                                                                                        | Where                                                                                             |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------- |
| 4.1 Profile and request interface | Sign-up and profile page (major, year, weekly hours, session length, preferred time of day, class timetable, course materials), saved in SQLite so it persists across sessions. A multi-line request box with a live character count and token estimate. Replies rendered as formatted Markdown with maths (KaTeX); schedules drawn as a weekly calendar plus a session table. | `frontend/`                                                                                       |
| 4.2 Prompt engineering layer      | A system prompt per request type, built from the student's profile with `{{placeholder}}` templates; a per-turn user prompt that adds the relevant profile fields, a worked few-shot example (first schedule), format directives and the retrieved excerpts. Every reply has a "How this answer was made" panel showing the exact prompts.                                     | `prompts/`, `backend/prompt_builder.py`, `backend/user_prompt_builder.py`                         |
| 4.3 Advanced technique            | **RAG** over the student's uploaded notes (pypdf, LangChain text splitter, Gemini embeddings, Chroma, MMR retrieval), with citations checked against the sources. **LangChain** LCEL router chain that classifies each message and rewrites follow-ups into standalone search queries.                                                                                         | `backend/knowledge_base.py`, `backend/routing.py`, `backend/lc_gemini.py`, `backend/grounding.py` |
| 4.4 Iterative refinement          | Conversations are stored server-side; each turn sends the recent history (always keeping the latest schedule) so follow-ups like "keep Friday free" are understood. Schedules are numbered (v1, v2, ...) and each refinement starts with a "What changed" summary.                                                                                                             | `backend/chat.py`, `backend/conversations.py`                                                     |

### What happens when a student sends a message

`POST /conversations/{id}/messages`, handled by `backend/chat.py`:

1. **Sanitize** the request (length limit, prompt-delimiter stripping).
2. **Load history**: the conversation's recent messages, always including the latest schedule.
3. **Route** it with the LangChain router: an LCEL chain
   (`ChatPromptTemplate | GeminiChat | StrOutputParser`) that picks one of three routes and,
   for course questions, rewrites follow-ups ("why is that cheaper?") into a standalone
   search query. If the router call fails, keyword rules take over, so a chat never breaks.
4. **Retrieve** (course questions only): the 4 most relevant but non-redundant chunks
   (MMR, k=4 from 16 candidates) from **this student's** uploaded files.
5. **Build the system prompt** for the route from `prompts/*.md` and the student's profile:
   `system_prompt.md` (schedules, with class times), `tutor_system_prompt.md`
   (course questions) or `advice_system_prompt.md` (study advice).
6. **Build the user prompt**: the request, the profile fields that matter for it, the
   worked example on the first schedule request, output format rules, and the excerpts
   labelled `[Source N - file, p. X]`.
7. **Call Gemini** with history plus this turn. A reply cut off at the token limit is
   retried once with more room, and never shown half-finished.
8. **Check and save**: citations are checked against the sources actually given
   (`grounding.py`), schedules are detected and numbered, and both messages are stored with
   their route, prompts, token counts and sources.

The front end shows the reply, the sources it cited, a warning when the materials did not
cover the question well, and the full trace (route, search query, both prompts, tokens).

### Request types

| Route             | Example                                                                          | System prompt                                               | Retrieval                   |
| ----------------- | -------------------------------------------------------------------------------- | ----------------------------------------------------------- | --------------------------- |
| `schedule`        | "Make me a study plan for this week." / "Move Tuesday's session to the evening." | `prompts/system_prompt.md` + class times + few-shot example | none                        |
| `course_question` | "Explain LoRA."                                                                  | `prompts/tutor_system_prompt.md`                            | RAG over uploaded materials |
| `study_advice`    | "How do I stop procrastinating on long essays?"                                  | `prompts/advice_system_prompt.md`                           | none                        |

## Setup

### Requirements

- **Python 3.10 to 3.13** (3.12 recommended). Not 3.14 yet: Chroma depends on
  `onnxruntime`, which has no 3.14 build.
- **Node.js 20.19+ or 22.12+** (for Vite).
- A **Google Gemini API key**, free from [Google AI Studio](https://aistudio.google.com/apikey).

### 1. Get the code

```bash
git clone https://github.com/aidenscollon/Study-Bot.git
cd Study-Bot
```

### 2. Configure environment variables

Copy the template and fill in the two required values:

```bash
cp .env.example .env
```

`.env` is listed in `.gitignore`, so your key stays on your machine. The backend reads it
on start-up.

| Variable                                                          | Required | What it is                                                                                                                                         |
| ----------------------------------------------------------------- | -------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GEMINI_API_KEY`                                                  | yes      | Your Gemini API key.                                                                                                                               |
| `GEMINI_MODEL`                                                    | yes      | The Gemini model id, e.g. a current Gemini Flash model ([list](https://ai.google.dev/gemini-api/docs/models)).                                     |
| `ROUTER_MODEL`                                                    | no       | Model for the LangChain router; defaults to `GEMINI_MODEL`. A smaller, faster model works well.                                                    |
| `EMBEDDING_MODEL`                                                 | no       | Embedding model for course materials (default `gemini-embedding-001`). Changing it later means re-uploading files.                                 |
| `RAG_LOW_RELEVANCE`                                               | no       | Relevance (0 to 1) below which an answer is flagged as weakly supported (default `0.64`, calibrated with `evaluation/retrieval_eval.py`).          |
| `LLM_TEMPERATURE`, `LLM_MAX_OUTPUT_TOKENS`, `LLM_TIMEOUT_SECONDS` | no       | Generation settings (defaults `0.4`, `8192`, `60`).                                                                                                |
| `AUTH_TOKEN_TTL_HOURS`                                            | no       | How long a login lasts (default 168 hours, 7 days).                                                                                                |
| `BCRYPT_ROUNDS`                                                   | no       | Password hashing cost (default 12).                                                                                                                |
| `APP_DB_PATH`, `CHROMA_DIR`                                       | no       | Where the SQLite database and the Chroma store live (default `backend/data/`, which is git-ignored). Leave unset unless you need another location. |
| `JUDGE_MODEL`                                                     | no       | Model for the evaluation's LLM judge (evaluation only).                                                                                            |

### 3. Install the backend

From the repository root, create a virtual environment and install the dependencies:

```bash
python3.12 -m venv .venv
```

```bash
source .venv/bin/activate
```

On Windows, activate with `.venv\Scripts\activate` instead. With conda:
`conda create -n studybot python=3.12` then `conda activate studybot`.

```bash
python -m pip install -r requirements.txt
```

### 4. Install the front end

```bash
cd frontend
npm install
cd ..
```

### 5. Run it

Start the backend (first terminal, with the Python environment active):

```bash
cd backend
python -m uvicorn main:api --reload --port 9999
```

The SQLite database is created in `backend/data/` on first start, and the vector store
next to it on the first upload.
Interactive API docs are at http://localhost:9999/docs.

Start the front end (second terminal):

```bash
cd frontend
npm run dev
```

Open **http://localhost:5173**. The front end sends its requests to `/api/...`, and Vite
forwards them to the backend on port 9999, so no CORS setup is needed.

### 6. Try it

1. **Create an account**: username, password, major, year, weekly study hours, session
   length and preferred time of day.
2. On the **Profile** page, add your class times, and upload some notes under **Course
   materials** (PDF, .txt or .md). Sample notes are in `evaluation/materials/`.
3. On the **Study** page, start a conversation and ask, for example:
   - "Make me a study plan for this week.", then refine it: "Keep Friday completely free."
   - "Explain LoRA." (with `lora_notes.md` uploaded), then "Why is that cheaper than full fine-tuning?"
   - "How do I stop procrastinating on long essays?"
4. Open **How this answer was made** under any reply to see the route, the retrieval
   query, the system and user prompts, and the token counts.

## Tests and evaluation

Backend and evaluation tests (from the repository root, no API key needed):

```bash
python -m pytest
```

Front-end tests, type check and lint:

```bash
cd frontend && npm test && npm run typecheck && npm run lint
```

The evaluation harness plays scripted conversations for three student profiles through
the real API and writes a report with the prompts, replies, routing accuracy, automatic
checks and an LLM-judged citation faithfulness score. It uses its own throwaway database,
so your data is not touched.

```bash
python evaluation/run_eval.py
```

Retrieval accuracy (hit@1, hit@k, MRR) for similarity search versus MMR, and a suggested
`RAG_LOW_RELEVANCE` threshold:

```bash
python evaluation/retrieval_eval.py
```

Both scripts accept `--offline` to test the harness without API calls. New runs are written
to `evaluation/results/` (git-ignored); the run used in the report is in `evaluation/report/`.

## Privacy and safeguards

- Passwords are hashed with bcrypt; logins use random tokens stored only as SHA-256 hashes,
  and every endpoint checks that the data belongs to the logged-in student.
- Each student's materials are searched with a filter on their own profile id, so one
  student never retrieves another's files.
- Profile details, requests and uploaded text are sent to Google's Gemini API to generate
  replies and embeddings. The upload form says so; don't upload anything private.
- Answers to course questions cite their sources; uncited, invalid or weakly supported
  answers are flagged to the student, and the tutor prompt tells the model to say when the
  materials don't cover a question rather than guess.

## References

- [YouTube video](https://www.youtube.com/watch?v=rvFsGRvj9jo&list=PLXsxuNofoTR23GduQXb3z30xH3j0Buxef&index=2)
- [YouTube video](https://www.youtube.com/watch?v=529LYDgRTgQ)
