# 02 — Existing Application Integration Analysis

**Date:** 2026-12-03  
**Constraint:** Reuse existing Supabase schema and FastAPI/Next.js architecture. No new DB tables unless strictly required; no default raw audio storage.

---

## 1. Current Frontend & Backend Triage Flow (`VERIFIED`)

1. **Frontend Composer (`src/app/patient/triage/page.tsx:153–215`):**
   - Has an editable text composer (`inputText`) and a single send handler `handleSendMessage()`.
   - Generates a stable `requestId = crypto.randomUUID()` per turn (`pendingRequestId.current`).
   - On turn 1 (no `sessionId`), calls `triageService.createSession({ original_input: textToSend, language: "en" })` (`POST /api/v1/triage/sessions`). **Note:** `language` is currently hardcoded to `"en"` at line 199.
   - Calls `triageService.sendMessage(currentSessionId, textToSend, requestId)` (`POST /api/v1/triage/sessions/{id}/messages`).
2. **Backend Triage Endpoints (`backend/app/api/v1/triage.py:143–162`, `backend/app/schemas/triage.py:10–13,78–80`):**
   - `TriageSessionCreate` accepts `original_input` (`str`, 3–2000 chars) and `language` (`str`, default `"en"`, max 10 chars).
   - `TriageMessageCreate` accepts `content` (`str`, 1–4000 chars) and `request_id` (`Optional[UUID]`).
   - `ConversationalTriageOrchestrator.process_patient_turn()` (`backend/app/services/triage/orchestrator.py:117–175`) runs raw red-flag screening, checks `TriageTurnReceipt(session_id, request_id)` for idempotency, extracts clinical evidence, updates `triage_sessions.revision`, and commits `triage_messages`, `triage_assessments`, and `triage_turn_receipts` atomically.
3. **Patient Profile Language (`src/app/patient/profile/page.tsx:34–41`):**
   - Reads `patient.preferred_language`, currently mapping only `es`/`hi`/`zh`/`en` in UI (though the DB column `patients.preferred_language` is `String(10)`).

---

## 2. Schema Reuse Mapping (Zero New Tables Required)

| Existing Column / Mechanism | Type (`VERIFIED`) | Voice / Multilingual ASR Reuse |
|---|---|---|
| `patients.preferred_language` | `String(10)` | Store `"en"`, `"ml"`, or `"ml-en"` as the patient's default intake language preference. |
| `triage_sessions.language` | `String(10)` | Pass selected/detected session language (`"en"`, `"ml"`, `"ml-en"`) at session creation instead of hardcoded `"en"`. |
| `triage_messages.content` | `Text` (UTF-8) | Stores the **patient-confirmed, edited voice transcript** (Malayalam Unicode, English, or mixed script). Partial/unconfirmed ASR hypotheses are **never** submitted here. |
| `triage_messages.extracted_evidence` | `Text` (JSON) | Continues storing structured clinical evidence extracted from the confirmed transcript. |
| `triage_sessions.critical_ambiguities` | `JSON` | Records unresolved ambiguities (including ASR-related uncertainty flagged by the patient or downstream screening, e.g., unclear negation/duration) so outpatient booking remains gated until resolved. |
| `request_id` + `triage_turn_receipts` + `triage_sessions.revision` | `UUID` + `Integer` | Reused unchanged! Voice transcription happens **before** `handleSendMessage()`; transcription retries never create duplicate clinical turns or advance `revision`. |

---

## 3. Proposed Voice-to-Triage Boundary (For Future Implementation Phase)

```
[ Browser Mic (Push-to-Talk) ]
   | (ephemeral audio blob, in-memory only)
   v
[ POST /api/v1/triage/transcribe ]  <-- Authenticated (require_patient), bounded size/duration
   | (ASR adapter -> transcript + detected_language + confidence/warnings)
   | (Audio buffer discarded immediately; NOT persisted to DB or disk)
   v
[ Frontend Editable Composer ]  <-- Patient reviews/edits transcript, then clicks Send
   | (confirmed text + request_id UUID)
   v
[ POST /api/v1/triage/sessions/{id}/messages ]  <-- Existing ConversationalTriageOrchestrator
```

### Privacy & Safety Rules
- **No Raw Audio Storage:** Audio is decoded in memory (or short-lived temp buffer deleted in `finally`) and never written to Supabase Storage or PostgreSQL.
- **Mandatory Transcript Confirmation:** Voice input populates the editable composer (`inputText`) and requires explicit user confirmation/send before calling `POST /api/v1/triage/sessions/{id}/messages`.
- **No URL Health Text:** Dictated transcripts stay in component state, never in URL query parameters.
- **Locale-Aware Safety Gate Prerequisite:** Before enabling Malayalam/code-mixed voice intake in production, Phase 1B/downstream safety screening (`_screen_red_flags_detailed` and `gemini.py`) must be validated for Malayalam/Manglish red flags and negation.
