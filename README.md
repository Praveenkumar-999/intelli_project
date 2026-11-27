# Intellina — AI-Powered Diagnostic Study Assistant

Full-stack diagnostic study application ("study doctor") that ingests course materials (`.pdf` / `.txt`), maps a structured syllabus with past-paper exam weightage, runs strictly grounded RAG quizzes with exact page citations, diagnoses knowledge gaps (**Weak**, **Medium**, **Strong**), builds an adaptive time-bound revision plan, and provides a grounded "Explain this topic" tutor chat.

## Architecture

- **Backend:** FastAPI + SQLAlchemy (SQLite) + ChromaDB + PyMuPDF (`fitz`) + Google GenAI SDK (`google-genai`)
- **Frontend:** React 18 + Vite + Tailwind CSS v4 + Lucide Icons
- **Demo Credentials:** `student@demo.com` / `demo123` (pre-seeded with Physics syllabus, notes, past papers, topics, and baseline attempts)

## Quick Start

### 1. Configure Environment (Optional for Live Gemini Mode)
Edit `.env` and set your `GEMINI_API_KEY`:
```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```
*(If `GEMINI_API_KEY` is left empty, the backend automatically uses a deterministic local grounded fallback so all workflows and tests run offline.)*

### 2. Start Backend API
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
```

### 3. Start Frontend Dev Server
```powershell
cd frontend
npm run dev
```
Open `http://localhost:5173` in your browser and click **Use Demo** to sign in as `student@demo.com`.

### 4. Run Backend Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
