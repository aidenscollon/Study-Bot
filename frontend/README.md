# Study Bot front end

React + TypeScript, built with [Vite](https://vite.dev). Talks to the FastAPI backend in `../backend`.

## Run it (development)

1. Start the backend (from the repo root, in the project's Python environment):

   ```bash
   cd backend && python -m uvicorn main:api --reload --port 9999
   ```

2. In a second terminal, start the front end:

   ```bash
   cd frontend
   npm install      # first time only
   npm run dev
   ```

3. Open http://localhost:5173

The app calls `/api/...`; Vite forwards those requests to the backend on port 9999
(see `vite.config.ts`), so no CORS setup is needed. To use a different backend address,
set `BACKEND_URL`, e.g. `BACKEND_URL=http://localhost:8000 npm run dev`.

## Scripts

| Command | What it does |
| --- | --- |
| `npm run dev` | Development server with hot reload |
| `npm test` | Run the tests once (Vitest + React Testing Library) |
| `npm run test:watch` | Re-run tests on every save |
| `npm run typecheck` | TypeScript type check |
| `npm run lint` | Lint (oxlint) |
| `npm run build` | Production build into `dist/` |

## Layout

| Path | What it is |
| --- | --- |
| `src/api/client.ts` | The only code that talks to the backend: `request()`, error messages, login-token storage |
| `src/api/types.ts` | TypeScript versions of the backend's response schemas (`backend/schemas.py`) |
| `src/hooks/` | Reusable React hooks (e.g. backend status) |
| `src/components/` | UI components |
| `src/index.css` | All styles; colors and spacing are CSS variables, with automatic dark mode |
| `src/test/setup.ts` | Test setup |
