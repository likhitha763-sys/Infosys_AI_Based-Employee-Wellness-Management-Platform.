# MoodMentor – Milestone 3

Milestone 3 adds language support, translated journal entries, supportive
suggestions with accept/reject choices, and screen-time tracking with monthly
analytics. Everything from Milestones 1 and 2 still works.

## What was added

### 1. Languages
- Interface and suggestions in English, Hindi, Marathi, Telugu, Tamil,
  Malayalam and Kannada.
- The chosen language is saved in the user's profile and restored after the
  next login.
- Texts live in `backend/app/locales/<code>.json` (interface) and
  `backend/app/locales/recs/<code>.json` (suggestions). A new language needs a
  new file and one line in `backend/app/i18n.py`.
- Journal entries written in these languages are translated to English on the
  server (default model `Helsinki-NLP/opus-mt-mul-en`, run locally) before
  sentiment and emotion analysis. The original text and the English version are
  both stored, and the English version is shown to the user to check.

### 2. Suggestions
- `POST /api/recommend` gives general self-care suggestions for emotions that
  score at least 0.50. Related emotions share one set of tips, there are never
  duplicates, and at most 4 are shown. If no emotion qualifies, a neutral
  message is shown.
- No suggestions are shown next to the urgent-help message.
- Users can choose "I'll try this" or "Not for me" for each tip on a saved
  entry. Choices are stored in `recommendation_feedback`, shown again when the
  entry is reopened, and summarised on the dashboard.
- Suggestions are general ideas, not medical advice or a diagnosis.

### 3. Screen time
- Opt-in (off by default). It can be switched off at any time, and the records
  can be deleted.
- While the user is active, the browser sends a heartbeat every 30 seconds.
  Gaps longer than 2 minutes are never counted.
- Stored per user: sessions, a daily total, and time per activity.
- The Screen Time page shows today's total and a monthly view: total, average
  per active day, most and least active day, weekly totals, comparison with the
  previous month, previous months, and simple supportive insights.
- Days follow `APP_TIMEZONE` (default `Asia/Kolkata`).

### 4. Database (upgraded automatically on start, existing data is kept)
- `users`: `preferred_language`, `screen_time_consent`, `screen_time_consent_at`
- `analyses`: `source_language`, `translated_text`
- New tables: `usage_sessions`, `daily_usage`, `activity_usage`,
  `recommendation_feedback`
- Monthly numbers are calculated from the daily rows when requested.

### 5. New API endpoints (all need login unless noted)
- Language: `GET /api/languages` (no login), `GET /api/translations/{code}`
  (no login), `GET` and `PATCH /api/settings/language`
- Suggestions: `POST /api/recommend`, `POST /api/recommend/feedback`,
  `GET /api/recommend/feedback/{analysis_id}`, `GET /api/recommend/stats`
- Screen time: `GET` and `PATCH /api/screen-time/settings`,
  `POST /api/screen-time/heartbeat`, `GET /api/screen-time/today`,
  `GET /api/screen-time/month`, `DELETE /api/screen-time`
- `/api/analyze`, `/api/analyze/batch` and `/api/history` still work as before.
  `/api/analyze` now also translates and returns `source_language`,
  `translated_text` and `analysis_id`.

## How to run

One-time setup:
```powershell
pip install -r backend/requirements.txt
pip install -r frontend/requirements.txt
```
Settings in `backend/.env`: `SECRET_KEY`, `EMOTION_ENGINE=finetuned`,
optionally `APP_TIMEZONE`, `TRANSLATION_ENABLED=false` to switch translation
off, and `HF_TOKEN` only if the model repository is private.

Start the backend, then the frontend (two terminals):
```powershell
python -m uvicorn backend.app.main:app --reload --port 8000
python -m streamlit run frontend\app.py
```
Open http://localhost:8501. The first translated entry after a restart can take
a while while the translation model loads.

## Tests
Backend tests run as `python -m backend.tests.<name>`, frontend tests as
`python frontend/tests/<name>.py`. The last full run is saved in
`docs/MILESTONE3_ALL_CHECKS.txt`.

## Known limitations
- The emotion model reads English only. Translation can change the meaning (in
  one test, a Hindi sentence about sadness was translated as "excited"), so the
  English translation is shown for the user to check.
- Text typed in English letters (for example Telugu written as "nenu baadhaga
  unnanu") is not supported.
- File uploads (TXT and CSV) support English only. Long entries are translated
  only up to the first 20 sentences, and the emotion model reads about 45 words.
- Suggestions use only the top 3 emotion scores of an entry.
- The urgent-risk check is a short phrase list. It misses many wordings.
- Some screens are still partly in English (edit this line after checking each page).
- Emotion results are estimates, not a diagnosis. The translations were written
  without review by native speakers.

## Future work (Milestone 4)
- Admin dashboard, audit trail and reports
- Finish translating every screen, and review all translations with native speakers
- A list of all past suggestions
- A stronger translation model