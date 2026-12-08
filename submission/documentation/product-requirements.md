# PROSPECT Product Requirements Document

## 1. Product statement

PROSPECT is a web product that helps graduate applicants discover and evaluate
research supervisors, generate evidence-grounded outreach, and track replies.

## 2. Users

| User | Primary need | Out of scope |
| --- | --- | --- |
| Graduate applicant | Search, shortlist, understand and contact supervisors | Admissions decisions |
| University career office | Support a cohort with consistent outreach guidance | Sending mail on behalf of applicants |
| System administrator | Configure providers, corpus and deployment | Authorising automated professor communications |

## 3. Core requirements

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| PR-F1 | Upload and edit a PDF CV | PDF up to 12 MB is parsed; fields are editable and Pydantic-validated |
| PR-F2 | Configure search targets | Country, institution, degree and intake are persisted |
| PR-F3 | Discover supervisors | Agent-style discovery returns ranked matches from the local corpus |
| PR-F4 | Explain matches with evidence | Every professor claim cites a supplied paper and is verified |
| PR-F5 | Draft grounded outreach | Draft mode is bounded to `no_retrieval`, `rag` or `rag_verified`; unsupported claims are marked |
| PR-F6 | Create Gmail drafts without sending | Creating a draft requires user approval and uses no send scope |
| PR-F7 | Track replies and reminders | Only tracked threads are read; classification is suggested, never automatically accepted |
| PR-F8 | Export and delete user data | Profile export and profile deletion are available from the dashboard |

## 4. Acceptance scenarios

1. A valid CV is uploaded and the extracted profile can be corrected.
2. Targets are selected and at least one ranked supervisor is returned.
3. An explanation contains citations that belong to the retrieved papers.
4. A draft does not claim funding or an opening unless explicitly supported.
5. Approving a draft creates a Gmail draft or an explicitly marked local outbox payload.
6. Marking an outreach sent creates a follow-up record for 10 days.
7. A reply classification can be reviewed and confirmed before the status changes.
8. Export returns profile, targets, shortlist, draft and outreach data.
9. Delete removes the profile, shortlist, drafts, outreach, events and uploaded files.

## 5. Non-functional requirements

- Invalid uploads return explicit HTTP errors.
- Provider failures fall back to deterministic behavior.
- SQLite access is parameterised and upload types and sizes are restricted.
- No Gmail send endpoint or send scope is permitted.
- Every model call records provider, model, latency, cost and failure state when available.

## 6. Human acceptance work

SUS participant recruitment and the T2/F4 two-rater study remain external human
activities. Their protocols are in `usability-study.md` and
`rating-protocol.md`; no values are fabricated.
