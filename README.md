# Study Bot

An AI study assistant for college students. Study Bot builds weekly study schedules around a
student's classes and exams, answers questions about course topics using the student's own
uploaded notes (with citations), and gives general study advice. Students can keep refining
a schedule or an answer in the same conversation.

| | |
| --- | --- |
| **Team members** | Aiden Scollon |
| **Course** | CIS 4626 - Introduction to Deep Learning and LLMs |
| **Domain** | Academic tutoring and study schedule planning |
| **Stack** | React + TypeScript (Vite), FastAPI, LangChain, Google Gemini, Chroma, SQLite |

**Contents:** [Features](#features) ·
[Architecture](#architecture) ·
[Project structure](#project-structure) ·
[Setup](#setup) ·
[Tests and evaluation](#tests-and-evaluation) ·
[Privacy and safeguards](#privacy-and-safeguards)

## Features

- **Weekly study schedules.** Built from the student's profile: class times, upcoming exams,
  weekly study hours, session length and preferred time of day.
- **Course Q&A from uploaded notes (RAG).** The student uploads PDF, .txt or .md files.
  Answers are based on the most relevant excerpts and cite them as `[Source N]`.
- **Study advice.** General tips on focus, procrastination, exam preparation and so on.
- **Iterative refinement.** Follow-ups such as "keep Friday free" change the latest schedule.
  Each new version is numbered and starts with a "What changed" summary.
- **Transparency.** Under every reply, "How this answer was made" shows:
  - the route;
  - the search query;
  - the exact system and user prompts;
  - token counts.

## Architecture

```mermaid
flowchart LR
    UI["<b>User interface</b><br/>React + TypeScript<br/>profile, request box,<br/>replies, prompt inspector"]

    subgraph API["FastAPI backend"]
        direction LR
        ROUTE["<b>1. LangChain router</b><br/>Gemini classifies:<br/>schedule | course_question<br/>| study_advice"]
        RAG["<b>2. RAG retrieval</b><br/>embed query, MMR search<br/>of this student's chunks"]
        PROMPT["<b>3. Prompt building</b><br/>system prompt + profile<br/>user prompt + excerpts"]
        LLM["<b>4. Gemini reply</b><br/>history + this turn"]
        OUT["<b>5. Checks and save</b><br/>citation check,<br/>schedule versions"]
        UP["<b>Upload</b><br/>extract, split,<br/>embed with Gemini"]
        ROUTE -- course_question --> RAG --> PROMPT
        ROUTE -- "schedule, study_advice" --> PROMPT
        PROMPT --> LLM --> OUT
    end

    GEM{{"Google Gemini API"}}
    VS[("Chroma<br/>embedded chunks")]
    DB[("SQLite<br/>profiles, classes, exams,<br/>conversations, messages,<br/>documents, logins")]

    UI -- "message (/api)" --> ROUTE
    UI -- "file upload" --> UP --> VS
    RAG <--> VS
    DB -- "profile, history" --> PROMPT
    OUT --> DB
    OUT -- "reply, sources, trace" --> UI
    LLM <-.-> GEM
```

The browser only talks to the FastAPI backend. In development, Vite forwards every `/api/...`
request to the backend on port 9999. The backend stores everything in two places:

- a SQLite database for accounts, profiles and conversations;
- a Chroma vector store for the embedded chunks of uploaded notes.

Every model call goes to the Google Gemini API: routing, replies and embeddings.

### Data flow

**1. Profile.** A student signs up with a username and password. They enter their major, year,
weekly study hours, session length and preferred time of day. On the Profile page they add:

- their class meeting times;
- their upcoming exams;
- their course materials.

**2. Course material upload.** An uploaded file (.pdf, .txt or .md, up to 10 MB) goes
through five steps:

1. Its text is extracted.
2. It is split into overlapping chunks: 1,000 characters, with a 150-character overlap.
3. Each chunk is embedded with a Gemini embedding model.
4. Each chunk is stored in Chroma with this metadata:
   - the student's profile id;
   - the file name;
   - the page number;
   - the course code (if one was given).
5. A record of the file is kept in SQLite.

**3. A message.** A message (up to 2,000 characters) is handled by `backend/chat.py` in
eight steps:

1. **Sanitize.** The request is checked for length and cleaned of prompt delimiters.
2. **Load history.** Up to the last 20 messages of the conversation are loaded. The latest
   schedule is always kept, however far back it is.
3. **Route.** A LangChain LCEL chain (`ChatPromptTemplate | GeminiChat | StrOutputParser`)
   picks one of three routes. For a course question, it also rewrites a follow-up into a
   standalone search query. For example, "why is that cheaper?" becomes "why is LoRA cheaper
   than full fine-tuning". If the router call fails, keyword rules pick the route instead.
4. **Retrieve.** This step runs for course questions only.
   - The search query is embedded.
   - Chroma returns the 16 closest chunks from **this student's** files.
   - Maximal Marginal Relevance (MMR) keeps the 4 that are relevant without repeating each
     other.
5. **Build the system prompt.** The route's template in `prompts/` is filled with the
   student's profile. It is rebuilt every turn, so profile edits apply right away.
6. **Build the user prompt.** It contains:
   - the request;
   - the profile fields that matter for it;
   - output format rules;
   - a worked example, for the first schedule request;
   - the retrieved excerpts, for a course question, labelled `[Source N - file, p. X]`.
7. **Call Gemini.** The history and the new prompts are sent to Gemini. If a reply is cut
   off at the token limit, it is retried once with a higher limit. It is never shown
   half-finished.
8. **Check and save.** The checks are:
   - the citations are compared with the sources that were actually given;
   - an answer with no citations, invalid citations or weak retrieval is flagged;
   - schedules are detected and numbered.

   Both messages are then saved, along with the route, prompts, token counts and sources.

**4. Refinement.** A follow-up goes through the same pipeline. The earlier messages are sent
as context, so the model can change only what was asked. For a schedule refinement, the user
prompt also asks the model to:

- start with a "What changed" section;
- keep everything else the same.

### Request types

| Route | Example | System prompt | Retrieval |
| --- | --- | --- | --- |
| `schedule` | "Make me a study plan for this week." / "Move Tuesday's session to the evening." | `prompts/system_prompt.md` + class times + exams + worked example | none |
| `course_question` | "Explain LoRA." | `prompts/tutor_system_prompt.md` | RAG over uploaded materials |
| `study_advice` | "How do I stop procrastinating on long essays?" | `prompts/advice_system_prompt.md` | none |

## Project structure

```
Study-Bot/
├── backend/                     FastAPI API (Python)
│   ├── main.py                  app setup: loads .env, CORS, error handling, mounts the routers
│   ├── auth.py                  passwords, login tokens, ownership checks
│   ├── profiles.py              sign-up, profile and class endpoints
│   ├── conversations.py         conversation and message endpoints
│   ├── documents.py             course-material upload / list / delete
│   ├── exams.py                 exam endpoints
│   ├── chat.py                  one chat turn: route, retrieve, prompt, call, save
│   ├── routing.py               LangChain router chain + keyword fallback
│   ├── knowledge_base.py        RAG: chunking, embeddings, Chroma, MMR retrieval
│   ├── grounding.py             citation and retrieval checks on each answer
│   ├── prompt_builder.py        system prompt from a template + the profile
│   ├── user_prompt_builder.py   per-turn user prompt
│   ├── llm.py                   Gemini client, errors, retries
│   ├── lc_gemini.py             LangChain wrappers for Gemini (chat + embeddings)
│   ├── models.py, schemas.py, database.py   SQLite tables, API schemas, sessions
│   ├── data/                    created on first run: SQLite database + Chroma store (git-ignored)
│   └── tests/                   pytest suite
├── frontend/                    React + TypeScript (Vite); see frontend/README.md
├── prompts/                     every prompt template (system, user, router, worked examples, judge)
├── data/
│   └── sample_materials/        sample course notes for RAG demos and the evaluation
├── evaluation/                  evaluation harness, scenarios and tests
│   └── results/                 evaluation runs (latest: 20261206-225757)
├── .env.example                 template for your .env (copy it; never commit .env)
├── requirements.txt             Python dependencies
├── package.json                 runs the front end's npm scripts from the root
└── pytest.ini                   test configuration
```

## Setup

### Requirements

- **Python 3.10 to 3.13** (3.12 recommended). Python 3.14 does not work yet: Chroma depends
  on `onnxruntime`, which has no 3.14 build.
- **Node.js 20.19+ or 22.12+**, for Vite.
- A **Google Gemini API key**. You can get one free from
  [Google AI Studio](https://aistudio.google.com/apikey).

### 1. Get the code

```bash
git clone https://github.com/aidenscollon/Study-Bot.git
```

```bash
cd Study-Bot
```

### 2. Configure environment variables

All settings, including the API key, are read from a `.env` file in the repository root,
next to `.env.example`. Copy the template:

```bash
cp .env.example .env
```

On Windows (Command Prompt), use `copy .env.example .env` instead.

Open `.env` and fill in the two required values:

```
GEMINI_API_KEY=your-key-here
GEMINI_MODEL=gemini-3.6-flash
```

The backend loads `.env` when it starts, so restart the backend after you change it.
Everything else is optional; the defaults are shown in `.env.example`.

| Variable | Required | What it does |
| --- | --- | --- |
| `GEMINI_API_KEY` | **yes** | Your Gemini API key. |
| `GEMINI_MODEL` | **yes** | The Gemini model for replies. The evaluation used `gemini-3.6-flash`. See the [model list](https://ai.google.dev/gemini-api/docs/models). |
| `ROUTER_MODEL` | no | Model for the LangChain router. Defaults to `GEMINI_MODEL`; a smaller, faster model works well. |
| `EMBEDDING_MODEL` | no | Embedding model for course materials (default `gemini-embedding-001`). If you change it later, upload your files again. |
| `RAG_LOW_RELEVANCE` | no | Relevance score (0 to 1) below which an answer is flagged as weakly supported. Default `0.64`, calibrated with `evaluation/retrieval_eval.py`. |
| `LLM_TEMPERATURE` | no | Sampling temperature for replies (default `0.4`). |
| `LLM_MAX_OUTPUT_TOKENS` | no | Output token limit for a reply (default `8192`). |
| `LLM_TIMEOUT_SECONDS` | no | Timeout for a Gemini call (default `60`). |
| `AUTH_TOKEN_TTL_HOURS` | no | How long a login lasts (default `168` hours, 7 days). |
| `BCRYPT_ROUNDS` | no | Password hashing cost (default `12`). |
| `APP_DB_PATH` | no | Location of the SQLite database (default `backend/data/app.db`). |
| `CHROMA_DIR` | no | Location of the Chroma vector store (default `backend/data/chroma`). |
| `FRONTEND_ORIGIN` | no | Origin allowed by CORS (default `http://localhost:5173`). This is only needed if you serve the front end without the Vite proxy. |
| `JUDGE_MODEL` | no | Model for the evaluation's LLM judge (evaluation only; defaults to `GEMINI_MODEL`). |

The front end has one optional variable of its own. `BACKEND_URL` tells Vite where the
backend runs (default `http://localhost:9999`). Set it in the terminal that runs
`npm run dev`, not in `.env`.

#### Keep your API key out of git

- Put API keys and other secrets **only** in `.env`. Never put them in source code, in
  `.env.example`, or in a commit.
- `.env` is listed in `.gitignore`. To confirm git ignores it, run
  `git check-ignore .env`. This should print `.env`.
- `.env.example` is the only env file in the repository, and it holds no real values.
- If a key is ever committed or shared, delete it in Google AI Studio and create a new one.
  Removing it from git afterwards is not enough.

### 3. Install the backend

From the repository root, create and activate a virtual environment:

```bash
python3.12 -m venv .venv
```

```bash
source .venv/bin/activate
```

On Windows, activate it with `.venv\Scripts\activate` instead. If you use conda, run
`conda create -n studybot python=3.12` and then `conda activate studybot`.

Install the Python dependencies:

```bash
python -m pip install -r requirements.txt
```

### 4. Install the front end

```bash
cd frontend
```

```bash
npm install
```

```bash
cd ..
```

Running `npm install` in the repository root does the same thing: the root `package.json`
passes it on to `frontend/`.

### 5. Run it locally

You need two terminals: one for the backend and one for the front end.

**Terminal 1, the backend.** Make sure the Python environment is active, then run:

```bash
cd backend
```

```bash
python -m uvicorn main:api --reload --port 9999
```

On first start, the SQLite database is created in `backend/data/`. The vector store is
created next to it on the first upload. Interactive API docs are at
http://localhost:9999/docs.

**Terminal 2, the front end:**

```bash
cd frontend
```

```bash
npm run dev
```

Open **http://localhost:5173** in your browser. The front end sends its requests to
`/api/...`, and Vite forwards them to the backend on port 9999, so no CORS setup is needed.

### 6. Try it

1. **Create an account.** Enter a username and password, your major and year, weekly study
   hours, session length and preferred time of day.
2. **Fill in the Profile page.**
   - Add your class times and any upcoming exams.
   - Under **Course materials**, upload some notes (PDF, .txt or .md). Sample notes are in
     `data/sample_materials/`.
3. **Ask questions on the Study page.** Start a conversation and try, for example:
   - "Make me a study plan for this week." Then refine it: "Keep Friday completely free."
   - "Explain LoRA." (with `lora_notes.md` uploaded). Then: "Why is that cheaper than full
     fine-tuning?"
   - "How do I stop procrastinating on long essays?"
4. **See how an answer was made.** Open **How this answer was made** under any reply. It
   shows the route, the search query, both prompts and the token counts.

### Troubleshooting

| Problem | Fix |
| --- | --- |
| Replies fail with an error saying `GEMINI_API_KEY` or `GEMINI_MODEL` is not set | Put `.env` in the repository root, fill in both values, then restart the backend. |
| `pip install` fails on `onnxruntime` or `chromadb` | You are probably on Python 3.14. Create the environment with Python 3.12 or 3.13. |
| The front end loads but every request fails | The backend is not running on port 9999. Start it, or set `BACKEND_URL` to wherever it runs. |
| Gemini returns 429 errors | The free tier's rate limit was reached. The backend retries automatically; wait a minute if it keeps happening. |

## Tests and evaluation

Backend and evaluation tests. Run them from the repository root; they need no API key:

```bash
python -m pytest
```

Front-end tests, type check and lint:

```bash
cd frontend && npm test && npm run typecheck && npm run lint
```

**End-to-end evaluation.** The harness plays scripted conversations for three student
profiles through the real API. It writes a report with:

- the prompts and replies;
- routing accuracy;
- automatic checks;
- an LLM-judged citation faithfulness score.

It uses its own throwaway database, so your data is not touched.

```bash
python evaluation/run_eval.py
```

**Retrieval accuracy.** This script compares similarity search with MMR, using hit@1, hit@k
and MRR. It also suggests a `RAG_LOW_RELEVANCE` threshold.

```bash
python evaluation/retrieval_eval.py
```

Both scripts accept `--offline`, which tests the harness without any API calls. Each run is
saved under `evaluation/results/`. The latest run is `evaluation/results/20261206-225757/`
(`summary.md`). Its results:

- 13/13 messages routed correctly;
- 120 of 122 checks passed;
- 90% average judge faithfulness.

## Privacy and safeguards

- **Accounts.** Passwords are hashed with bcrypt. Logins use random tokens, stored only as
  SHA-256 hashes. Every endpoint checks that the data belongs to the logged-in student.
- **Separate materials.** Each student's materials are searched with a filter on their own
  profile id, so one student never retrieves another student's files.
- **Data sent to Google.** Profile details, requests and uploaded text are sent to Google's
  Gemini API to generate replies and embeddings. The request box and the upload form both
  say so. Don't upload anything private.
- **Account deletion.** A student can delete their account from the Profile page. This
  removes their profile, conversations, files and stored chunks.
- **Grounded answers.** Course answers cite their sources. Answers that are uncited, cite
  invalid sources or rest on weak retrieval are flagged to the student. The tutor prompt
  tells the model to say when the materials don't cover a question, rather than guess.

## References

- [YouTube video](https://www.youtube.com/watch?v=rvFsGRvj9jo&list=PLXsxuNofoTR23GduQXb3z30xH3j0Buxef&index=2)
- [YouTube video](https://www.youtube.com/watch?v=529LYDgRTgQ)
