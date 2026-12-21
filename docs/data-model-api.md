# Ethiopian student helper — data model & API contract

One backend serves three clients (web, Telegram bot, mobile app). This document defines the Postgres schema and the API contract everything else builds on.

## 1. Data model (Postgres)

Vector embeddings themselves live in Chroma/pgvector; this schema stores the relational data — users, entitlements, payments, and citation metadata that lets a vector `chunk_id` resolve into a real "Biology Gr.11, Unit 4, p.112" reference.

```sql
-- Users, shared across all three clients
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    phone_number TEXT UNIQUE,          -- only on accounts made before signup became email-only; still a login
    email TEXT UNIQUE,
    full_name TEXT,
    grade_level SMALLINT,              -- 9-12, student's current grade
    password_hash TEXT,                -- null if the account is Telegram-only
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Links a Telegram account to a user (student may sign up on web, then link the bot)
CREATE TABLE telegram_links (
    telegram_user_id BIGINT PRIMARY KEY,
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    linked_at TIMESTAMPTZ DEFAULT now()
);

-- Mobile/web push tokens, for "your payment went through" notifications
CREATE TABLE devices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    platform TEXT CHECK (platform IN ('ios','android','web')),
    push_token TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Textbook catalog
CREATE TABLE textbooks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    grade SMALLINT NOT NULL CHECK (grade BETWEEN 9 AND 12),
    subject TEXT NOT NULL,
    title TEXT NOT NULL,
    edition_year SMALLINT,
    source_file_path TEXT,             -- original MoE PDF location
    created_at TIMESTAMPTZ DEFAULT now()
);

-- One row per retrievable chunk; mirrors vector store metadata so a
-- vector hit can resolve into a real citation
CREATE TABLE chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    textbook_id UUID REFERENCES textbooks(id) ON DELETE CASCADE,
    unit_or_chapter TEXT,
    section TEXT,
    page_start INT,
    page_end INT,
    text_excerpt TEXT,                 -- short excerpt for display, not the full chunk
    vector_id TEXT NOT NULL            -- id in Chroma/pgvector
);

-- Canonical, deduplicated exam questions — the reusable cache
CREATE TABLE exam_questions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    grade SMALLINT,
    subject TEXT,
    exam_year SMALLINT,
    question_text TEXT NOT NULL,
    question_embedding_id TEXT,        -- id in vector store, used for similarity lookup
    times_asked INT DEFAULT 1,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Cached, verified answers to canonical exam questions
CREATE TABLE exam_answers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    exam_question_id UUID REFERENCES exam_questions(id) ON DELETE CASCADE,
    answer_text TEXT NOT NULL,
    citation_chunk_ids UUID[],         -- references into chunks
    verification_status TEXT CHECK (verification_status IN ('auto_verified','needs_review','human_reviewed')),
    reviewed_by UUID REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Credit ledger — balance = SUM(delta) per user, never store a running total
CREATE TABLE credit_ledger (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    delta INT NOT NULL,                -- positive = granted, negative = spent
    reason TEXT,                       -- 'purchase' | 'exam_solve_new' | 'exam_solve_cached' | 'free_daily_grant'
    related_exam_question_id UUID REFERENCES exam_questions(id),
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Optional subscriptions, alongside or instead of pay-per-credit
CREATE TABLE subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    plan TEXT,                         -- e.g. 'monthly_unlimited_explain'
    status TEXT CHECK (status IN ('active','expired','cancelled')),
    current_period_end TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Payment transactions. Manual receipt + admin approval, not a payment gateway (Chapa was
-- dropped - no TIN/business registration; see esh_payments_manual_receipt memory). A student
-- submits a receipt photo + the transaction id they read off it; payments/receipt_verification.py
-- reads the photo with a vision model and auto-completes the payment only when both the
-- transaction id and the amount match what was claimed - anything it isn't confident about stays
-- 'pending' for a human admin (users.is_admin) to approve or reject via the Telegram bot.
CREATE TABLE payments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    gateway TEXT,                      -- always 'manual' now
    gateway_tx_ref TEXT UNIQUE,        -- our own generated reference, not a gateway's
    amount_etb NUMERIC(10,2),
    status TEXT CHECK (status IN ('initiated','pending','completed','failed','refunded')),
    credits_granted INT,
    receipt_photo_path TEXT,
    submitted_transaction_id TEXT,     -- what the student typed, checked against the photo
    verification_method TEXT,          -- 'auto' | 'manual'
    verification_note TEXT,            -- why it did or didn't auto-approve
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,  -- the admin, for a manual review
    created_at TIMESTAMPTZ DEFAULT now(),
    completed_at TIMESTAMPTZ
);
```

## 2. API contract

All endpoints are behind `/v1`. Auth is a bearer token issued at signup/login; the Telegram bot exchanges a Telegram user ID for a token via `/auth/telegram-link`, so the same token scheme works across all three clients.

### Auth
| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/auth/signup` | Create account (email required) |
| POST | `/v1/auth/login` | Returns bearer token |
| POST | `/v1/auth/telegram-link` | Links a `telegram_user_id` to a `user_id`, returns a token the bot caches |

### Content
| Method | Path | Purpose |
|---|---|---|
| GET | `/v1/textbooks?grade=11&subject=Biology` | List available textbooks/units for a grade+subject picker |

### Explain mode
```
POST /v1/explain
{
  "grade": 11,
  "subject": "Biology",
  "question": "What is the difference between mitosis and meiosis?"
}

200 →
{
  "answer": "...",
  "citations": [
    {"textbook": "Biology Grade 11", "unit": "Unit 4", "page": "110-113"}
  ],
  "credits_charged": 0
}
```

### Exam-solver mode
```
POST /v1/exam/solve
{
  "grade": 12,
  "subject": "Physics",
  "exam_year": 2025,
  "question_text": "...",       // or image_base64 if submitted as a photo
}

200 →
{
  "exam_question_id": "uuid" | null,     // null unless the answer is stored in the solve cache
  "exam_bank_question_id": 123 | null,   // set when source is "exam_bank": the esslce_questions id
  "answer": "step-by-step explanation...",
  "citations": [...],
  "source": "exam_bank" | "cache" | "generated" | "unverified" | "no_match"
}
```
Flow inside this endpoint: OCR if image →
1. **Past-paper bank** (`exams/bank_lookup.py`): the nearest questions in the `esslce_exams` index (same subject) are re-checked against the database. One is served when it is approved and keyed, every one of its options appears in the student's text, and the student's numbers are exactly the question's (plus at most the item number and the paper's year). Free, no model call, nothing stored.
2. **Solve cache** (`exams/cache.py`): a stored answer whose question is within distance 0.15 and has the same numbers in the same order. Free.
3. Otherwise the full agent workflow runs. A verified answer is stored in the cache and uses one free action; `no_match` and `unverified` answers are neither stored nor charged.

### Entitlements & payments (manual receipt + admin approval, not a gateway)
| Method | Path | Purpose |
|---|---|---|
| GET | `/v1/me/credits` | Current credit balance + active subscription status |
| POST | `/v1/payments/submit-receipt` | Student submits a bundle choice + transaction id + receipt photo; auto-completes the payment when a vision-model read of the photo confirms both, else leaves it `pending` and pushes a review notification to every admin's Telegram chat |
| GET | `/v1/payments/pending` | Admin-only (`users.is_admin`); lists payments awaiting manual review |
| POST | `/v1/payments/{id}/approve` | Admin-only; completes the payment and grants credits |
| POST | `/v1/payments/{id}/reject` | Admin-only; marks the payment failed |

Every paid endpoint (`/v1/exam/solve` past the free tier) checks `/v1/me/credits` server-side before running — never trust a client's local credit display.

## 3. Open decisions to settle before building

- Similarity threshold for exam-question cache matching (too loose → wrong cached answer served; too tight → cache barely helps)
- Whether cached answers cost fewer credits than freshly generated ones
- Daily free-tier cap for explain mode
- Android distribution: Play Store (Play Billing implications) vs direct APK

## 4. Suggested build order

1. Textbook ingestion pipeline + vector index (grade/subject filtered)
2. `/v1/explain` end-to-end on the web client only
3. Exam schema + `/v1/exam/solve` with cache lookup
4. Payments (`/v1/payments/submit-receipt` + admin approval) gated behind exam-solve
5. Telegram bot as a thin client against the same API
6. Mobile app (Flutter) last, once the API contract is stable

## 5. Project folder structure

A monorepo keeps the shared API contract visible to every client while they're built. Content (textbook PDFs, exam papers) stays out of version control — it's large, and MoE textbook redistribution is a licensing question you'll want to settle rather than something to solve by committing files to a repo.

```
ethio-student-helper/
├── backend/                         # FastAPI + LangGraph agent service (extends docchat)
│   ├── agents/
│   │   ├── relevance_checker.py
│   │   ├── research_agent.py
│   │   ├── citation_agent.py        # new: turns retrieved chunks into structured citations
│   │   └── verification_agent.py
│   ├── workflow.py                  # LangGraph graph definition
│   ├── ingestion/
│   │   ├── textbook_ingest.py       # batch job: MoE PDFs -> chunks -> vector index
│   │   ├── ocr.py                   # exam photo -> text
│   │   └── chunkers/
│   ├── retriever/
│   │   ├── textbook_retriever.py    # grade/subject filtered hybrid retriever
│   │   └── exam_cache_retriever.py  # similarity search over exam_questions
│   ├── payments/
│   │   ├── receipt_verification.py  # vision-model read of a receipt photo, checked against what was claimed
│   │   ├── admin_notify.py          # pushes a review notification to every admin's Telegram chat
│   │   └── entitlement.py           # single guard fn every paid route calls
│   ├── db/
│   │   ├── models.py                # SQLAlchemy models matching section 1's schema
│   │   ├── migrations/              # Alembic
│   │   └── session.py
│   ├── api/
│   │   ├── routes_auth.py
│   │   ├── routes_explain.py
│   │   ├── routes_exam.py
│   │   ├── routes_payments.py
│   │   └── routes_textbooks.py
│   ├── config/
│   │   ├── settings.py
│   │   └── constants.py
│   ├── tests/
│   ├── requirements.txt
│   └── main.py                      # FastAPI app entrypoint
│
├── web/                              # web client
│   ├── src/
│   │   ├── pages/ (or app/)
│   │   ├── components/
│   │   └── api/                      # thin wrapper calling backend endpoints
│   ├── public/
│   └── package.json
│
├── telegram_bot/                     # thin client, python-telegram-bot
│   ├── handlers/
│   │   ├── explain_handler.py
│   │   ├── exam_handler.py
│   │   └── payment_handler.py
│   ├── bot.py
│   └── requirements.txt
│
├── mobile/                           # Flutter app
│   ├── lib/
│   │   ├── screens/
│   │   ├── services/                 # API client
│   │   └── main.dart
│   ├── android/
│   ├── ios/
│   └── pubspec.yaml
│
├── content/                          # NOT committed — .gitignore this whole folder
│   ├── moe_textbooks/
│   │   ├── grade_9/
│   │   ├── grade_10/
│   │   ├── grade_11/
│   │   └── grade_12/
│   └── past_exams/
│
├── docs/
│   ├── data-model-api.md             # this document
│   └── architecture.md
│
├── docker-compose.yml                 # local dev: postgres, chroma, backend
└── README.md
```

Each client folder (`web/`, `telegram_bot/`, `mobile/`) only ever talks to `backend/api/` — none of them touch the database, vector store, or payment gateway directly. That's what keeps the "one backend, three clients" design from section 2 actually true in the codebase, not just on paper.
