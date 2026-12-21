# Courtly — Live Demonstration Script (8–12 minutes)

## Before class

- Start from `courtly-main-merged` using the command in `COURTLY_MORNING_START_HERE.md`.
- Check that `qwen2.5:3b` is available. Do not load 7B for this laptop.
- Sign in using a presentation account. Do not show a student's private history or an unapproved admin account.
- Prefer **typed input** as the reliable fallback. Test mic/camera only with consent and time.
- If an existing hearing is in progress, use a fresh, synthetic presentation session. Do not overwrite a real student's session.

## 0:00–1:00 — Introduction

**Say:** “Courtly is a local AI-assisted practice environment for business and commercial law advocacy. It gives a student a fictional case, lets the student question an AI client, present evidence, examine witnesses, respond to objections, and receive a report based on saved student submissions. It is a teaching tool, not a source of legal advice.”

Open the dashboard and point out the available practice levels and saved account context. Explain that Free access covers Levels 1 and 2; an active Pro entitlement permits direct access to Levels 1 through 5. There is no live payment provider in this build.

## 1:00–2:00 — Case selection and client

Choose **Nova Systems v. Solis Logistics**, Level 1. The case file states that Nova agreed to receive 5,000 optical sensors by May 15, 2025, in humidity-sealed containers. Delivery occurred June 2, 18 days late. The agreed facts say 1,200 sensors had moisture ingress and failed testing on arrival, and notice followed within 48 hours. Causation, materiality, and the amount of loss remain disputed.

If the private AI Client panel is available, ask:

- “What outcome does Nova want, and what documents can counsel rely on?”
- “When was the moisture first observed, and what do you know versus what remains unknown?”

**Explain:** Client consultation is stored separately from the public hearing transcript. It supplies the fictional client's perspective; it is not independent proof of a fact.

## 2:00–3:30 — Opening submission

Select a side. For the claimant, make a short, careful typed opening such as:

> “The agreed record establishes the deadline, an 18-day delay, moisture ingress in 1,200 sensors on arrival, and notice within 48 hours. I ask the Court to examine the contract and delivery evidence, while keeping causation and the amount of loss open for proof.”

If presenting as defendant, challenge materiality, causal timing, and unsupported loss without denying the agreed condition-on-arrival facts. Let the configured Judge/Counsel respond; do not promise a specific AI sentence.

## 3:30–4:30 — Exhibits and proof limits

Present the two documents that fit the available time:

| Court bundle label | API evidence ID | Name |
| --- | --- | --- |
| EX-01 | `doc-1` | Master Freight Agreement |
| EX-02 | `doc-2` | Bill of Lading and Delivery Confirmation |
| EX-03 | `doc-3` | Notice of Formal Claim |

Say that the bundle gives summaries, not complete primary documents. EX-01's summary identifies the deadline and humidity-sealed requirement; it does not supply full contract text or a force-majeure clause. EX-02's summary describes outer-carton moisture and affected serial numbers. EX-03's summary does not include the underlying letter or exact timestamp. **Presentation is not admission.** Do not quote an exhibit as admitted unless the hearing records that ruling.

## 4:30–6:30 — Witnesses, questions, and objections

Ask the claimant witness Elena Rostova what she personally observed when containers were opened and whether she can identify when or how moisture entered. Ask the defendant witness Marcus Vance how he knows about the transit/weather and handover account and what he personally observed. Keep the questions within their supplied roles: Elena handled procurement and intake; Marcus managed fleet operations and dispatch.

If the generated testimony actually relies on another person's out-of-court account, state a specific objection such as:

> “Your Honor, I object on hearsay grounds to the witness repeating what warehouse staff said. I ask whether the witness personally observed the handover.”

Use this only if the answer supplies that factual basis. Courtly's Judge returns a generated procedural response; explain that model output is for practice and may need human review. If a witness response does not support that objection, ask a narrower follow-up instead.

## 6:30–7:30 — Closing and judgment

For claimant-side closing, summarize only the established delay, condition on arrival, and timely notice; acknowledge that causal timing and loss remain for proof. For defendant-side closing, address what the record does not establish and request a proportionate outcome. Complete the closing/judgment stage if the interface and AI are ready.

## 7:30–9:00 — Report

Complete the hearing if time allows and open the persisted performance report. Point to:

- The overall score indicator and eight-axis radar chart.
- Individual criteria, evidence quotes, explanations, and recommendations.
- Assessment coverage and any unavailable criteria.
- The transcript and any separate presentation-analysis observations.

**Say:** “The backend validates evidence against saved student turns and calculates the weighted percentage. A missing criterion stays unavailable. Our latest documented genuine 3B run assessed six of eight criteria, so the report must be called partial. We do not convert missing scores to zero or call this a complete rubric result.”

Do not repeat evaluation for the sake of obtaining a prettier score. Retry only if the report offers it and time/resource conditions permit; explain that another model call may remain partial.

## 9:00–10:30 — RAG, speech, camera, and subscriptions

- **RAG:** Briefly explain that retrieval finds relevant chunks and provides source metadata/context to supported roles. The local RAG database contains 13 documents/170 chunks: 12 synthetic teaching notes and one international comparative article with noncommercial restrictions. It is not verified Pakistani primary law.
- **Speech:** If mic has been checked and permission is granted, record one short sentence, review the editable transcription, and submit only after correction. Otherwise type. Faster-Whisper is local CPU `base.en`; the overnight check only verified a no-speech error path, so do not claim a verified spoken transcript unless the live test succeeds.
- **Camera:** If time and consent allow, activate the right-side Camera & delivery panel and confirm fresh landmarks and tracking. If permission, performance, or tracking fails, keep camera off; do not infer legal skill, honesty, intelligence, or emotion from appearance.
- **AI voice:** Play one response only after confirming the laptop's output. The browser's speech synthesis service can be unavailable or muted.
- **Subscription:** Show the plan description if needed: Free gets Levels 1–2; Pro gets Levels 1–5. Do not imply payment processing is live.

## 10:30–11:30 — Admin (optional)

Only if a preapproved administrator account is ready, open `/admin`. Show aggregate counts, student search/filter, case inventory, hearing/evaluation status, subscription assignment, certificates, and appeal review. Do not edit or promote a student during the live talk. If no approved admin login is available, skip this step and explain the role boundary without showing credentials.

## Short fallback (3–5 minutes)

1. Use the dashboard and open Nova Systems v. Solis Logistics.
2. Make one typed opening submission and show the fictional case bundle.
3. Explain EX-01/EX-02 labels and the difference between condition-on-arrival and disputed causation.
4. Open a previously saved **synthetic** partial report, if one is available in the presentation account, and point out coverage/unavailable criteria. Clearly identify it as saved data, not a new live evaluation.
5. State that microphone and camera are optional and use typing if inference or device checks are slow.

## Questions likely to come up

- If asked whether the model is always accurate: “No. It can miss criteria or produce an explanation that needs review. The application validates evidence and displays coverage honestly.”
- If asked whether the law is authoritative: “The case and local corpus are educational; the installed corpus does not establish a verified Pakistani primary-law service.”
- If asked whether a camera score affects the academic score: “Presentation observations are separate from the eight legal advocacy criteria.”
- If asked why not use 7B: “On this laptop, the 7B candidate hit the memory safety floor before completing the evaluator benchmark; 3B is retained with the partial-report fallback.”

