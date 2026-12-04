# InterviewSpar: client walkthrough and role flow

Use this guide to explain the working product. **Student and candidate are the same learner account.** A college referral and a direct company invitation lead to the same interview journey.

## Explain it in one minute

1. **Admin** checks the company, college and professional interviewer.
2. **Company** creates a hiring role. It can invite candidates directly or work with a college.
3. **College** connects with the company, agrees which role to support, screens consenting students and refers suitable students.
4. **Learner** accepts their own company invitation and gives available times.
5. **Company** chooses a matching interviewer and shared time. Admin prepares a test quote, the company owner approves it, and the interviewer accepts.
6. **Learner and interviewer** join the company's meeting and each confirm attendance. The interviewer submits an evaluation.
7. **Company** reviews the evaluation, makes the hiring decision and releases feedback. The learner sees the released result; the college sees only permitted placement progress and explicitly shared feedback.

Private practice is a separate learning journey. All financial activity is simulated: **no real charge, transfer, refund or payout happens.**

## Overview: how all roles connect

The editable overview is [client-flow.mmd](client-flow.mmd). The detailed diagrams below split the same journey into readable parts.

```mermaid
flowchart TB
  A["Admin approves company, college and interviewer"]
  C["Company creates hiring role"]
  P["Company and college accept partnership and role interview request"]
  S["College screens consenting students and refers them"]
  L["Learner accepts company invitation and shares times"]
  W["Company posts interviewer work; verified expert applies; company shortlists"]
  B["Company chooses matching expert, shared time and meeting link"]
  Q["Admin test quote → Company owner approval → Expert acceptance"]
  I["Learner and expert join company meeting and confirm attendance"]
  E["Expert evaluates → Company reviews and decides"]
  F["Company releases feedback to learner; optionally to consenting college"]
  R["Learner private practice and preparation"]
  A --> C
  A --> P
  A --> W
  C --> P --> S --> L
  C -->|"direct candidate invitation"| L
  C --> W --> B
  L --> B --> Q --> I --> E --> F
  L -. "separate learning journey" .-> R
```

## 1. Account, platform approval and partner connections

| Role | Start here | Who acts next? |
| --- | --- | --- |
| Learner | Sign up, verify email, open My interviews or private practice | Learner responds to their own invitations |
| Company owner | Create company, check details, request platform approval | Admin reviews the request |
| College owner | Create college, check details, request platform approval | Admin reviews the request |
| Interviewer | Submit skills, experience, professional evidence and availability | Admin reviews the professional application |
| Admin | Review company, college and interviewer evidence | Approve, ask for corrections through the review note, reject or suspend |

Platform approval means an organization may use recruitment features. A company-college partnership is a **separate agreement between those two organizations**. Admin cannot accept that agreement on their behalf.

```mermaid
flowchart TB
  SIGN["Person signs up and verifies email"]
  TYPE{"What do they want to do?"}
  LEARN["Learner: practice or respond to invitations"]
  ORG["Company or college: create organization and request approval"]
  PRO["Interviewer: submit skills, experience and evidence"]
  REV["Admin reviews evidence"]
  FIX["Applicant reads review note and corrects application"]
  YES["Organization or interviewer is approved"]
  DIR["Approved company and college find each other"]
  REQ["Either side requests a partnership"]
  OTHER{"Other organization accepts?"}
  ACTIVE["Partnership active; each side can see the connection"]
  ROLE["Company creates an open hiring role"]
  ASK["Either side requests interviews for that role"]
  RESPONSE{"Other organization accepts?"}
  READY["College can refer eligible students to this role"]
  STOP["Declined or ended: no new referrals through this agreement"]
  SIGN --> TYPE
  TYPE --> LEARN
  TYPE --> ORG --> REV
  TYPE --> PRO --> REV
  REV -->|"approved"| YES
  REV -->|"rejected with reason"| FIX --> REV
  YES --> DIR --> REQ --> OTHER
  OTHER -->|"yes"| ACTIVE
  OTHER -->|"no"| STOP
  ACTIVE --> ASK
  ROLE --> ASK --> RESPONSE
  RESPONSE -->|"yes"| READY
  RESPONSE -->|"no"| STOP
```

The requester cannot accept their own request. Either organization can end an agreement; admin can end it for platform oversight. Ending it stops future referrals and preserves existing interview records under the agreed access rules. Pending-request reminders do not automatically accept requests.

## 2. Learner, college screening and company invitations

Both candidate routes below use **My interviews**. A learner does not create another account to become a candidate.

```mermaid
flowchart TB
  INV["College invites a student, individually or through a checked CSV"]
  JOIN{"Learner joins college placements?"}
  SHARE{"Learner allows employer referrals?"}
  SCREEN["College screens learner and records evidence"]
  PASS{"Passed screening?"}
  PART["Company partnership and role interview request are both active"]
  REFER["College refers learner to the open hiring role"]
  DIRECT["Company directly invites a candidate to an open hiring role"]
  CI["Company invitation appears in learner's inbox"]
  ACCEPT{"Learner accepts this company interview?"}
  TIMES["Learner agrees to interview information sharing and adds future availability"]
  WAIT["Company can now arrange the interviewer and time"]
  NO["No interview is booked"]
  LEARNING["Learner can continue private practice"]
  INV --> JOIN
  JOIN -->|"yes"| SHARE
  JOIN -->|"no"| NO
  SHARE -->|"yes"| SCREEN --> PASS
  SHARE -->|"no"| LEARNING
  PASS -->|"yes"| REFER
  PASS -->|"not yet / not selected"| LEARNING
  PART --> REFER --> CI
  DIRECT --> CI --> ACCEPT
  ACCEPT -->|"yes"| TIMES --> WAIT
  ACCEPT -->|"declines"| NO
```

College staff can screen a learner who has joined placements. A **referral** additionally needs employer-sharing permission, passed screening and the two accepted company-college agreements. The diagram follows that referral-ready route; a learner may change their sharing choice later.

College referral creates an invitation, **not a confirmed appointment**. The company invitation belongs to the learner's verified email. The college does not receive the learner's private acceptance link. Send invitation email explicitly when email is configured, or share the generated invitation link with the intended person.

The college student list shows participation, screening, employer-sharing choice, interview count and latest permitted status. Staff open one student to see screening, referral choices and that student's consented interview progress.

## 3. Interviewer work, scheduling, interview and outcome

```mermaid
flowchart TB
  WORK["Company posts interviewer work with domain and experience needs"]
  APPLY["Approved matching expert applies with sharing consent and no conflict"]
  SHORT["Company reviews applications and shortlists suitable experts"]
  READY["Candidate has accepted and given available times"]
  PICK["Company chooses an approved independent expert with matching skills"]
  SLOT["Find a time that fits both people; check clashes"]
  OFFER["Company sends offer with time and company meeting link"]
  QUOTE["Admin prepares quote from configurable test pricing"]
  OWNER["Company owner approves the test quote"]
  ANSWER{"Assigned interviewer accepts?"}
  CONF["Interview confirmed; participants get joining details"]
  MEET["Candidate and interviewer join the company meeting"]
  ATT["Each person confirms their own attendance in InterviewSpar"]
  EVAL["Interviewer submits evidence-backed ratings and feedback"]
  REVIEW{"Company reviews evaluation"}
  CORRECT["Company asks interviewer to correct evaluation"]
  DECIDE["Company decides: shortlist, hold, reject or hire"]
  RELEASE["Company explicitly releases feedback and decision"]
  LEARN["Learner sees released feedback and decision"]
  COLLEGE["College sees released feedback only if shared with college and consent remains"]
  EARN["Admin may record test payout after company review and dispute checks"]
  WORK --> APPLY --> SHORT --> PICK
  READY --> PICK --> SLOT --> OFFER --> QUOTE --> OWNER --> ANSWER
  ANSWER -->|"yes, no conflict"| CONF --> MEET --> ATT --> EVAL --> REVIEW
  ANSWER -->|"declines with reason"| PICK
  REVIEW -->|"correction needed"| CORRECT --> EVAL
  REVIEW -->|"accepted"| DECIDE --> RELEASE
  RELEASE --> LEARN
  RELEASE --> COLLEGE
  REVIEW -. "review complete" .-> EARN
```

The interviewer work board helps companies find professionals. Companies may also select a suitable already-approved professional. **Shortlisting a professional does not assign any candidate.** The company opens an accepted candidate's interview and makes the assignment there.

The offered time must fit both people's availability. Slot suggestions help find a match; the final offer checks availability, independence and booking clashes again. If no slot fits, both people add more available times or the company selects a shorter agreed interview length.

The current release uses a **company-provided external meeting link**. Joining the meeting and confirming attendance are separate actions. Both attendance confirmations are needed before an evaluation can be submitted. This flow does not promise built-in video recording or camera monitoring for company meetings.

The hiring team can request an evidence correction before accepting the evaluation. A corrected evaluation needs a fresh review and hiring decision. Previously released feedback stays visible until the company explicitly releases its replacement. If a hiring decision changes, release the updated result so the learner sees it.

## 4. Changes, problems and privacy choices

| Situation | Simple action | What happens next? |
| --- | --- | --- |
| Invitation expired | Company or college renews the pending invitation | Intended person opens the current invitation |
| Candidate wants another time | Add alternative availability and contact the company | Company sends a fresh offer; interviewer accepts again |
| Interviewer cannot attend | Decline the offer with a reason, or coordinate a new time with the company | Company reschedules or assigns another eligible expert |
| Company changes time or expert | Open the interview and send a new offer | Availability and clashes are checked again; expert must accept |
| Cancellation before evaluation | Participant or authorized hiring staff gives a reason | Interview is cancelled and pending invitations stop |
| Someone did not attend | Company or assigned interviewer records the issue after the appointment ends | A no-show is recorded if both attendance confirmations are not present |
| Attendance evidence is disputed | Raise a support case | Admin reviews the concern; check-in alone is not proof of what happened in a meeting |
| Evaluation needs correction | Company requests correction with a reason | Assigned interviewer resubmits; company reviews again |
| Complaint, refund request or dispute | Authorized participant opens a support case | Admin resolves it; open disputes or refund requests block test payout |
| Learner turns employer sharing off | Save the placement sharing choice | New college referrals stop; existing company interview records remain |
| Learner leaves college placements | Confirm leaving that roster | New referrals and college access stop; separately accepted company interviews continue |
| Company closes a hiring role | Close the role | New invitations stop; existing interview records stay available |
| Partnership or role agreement ends | Either organization ends the agreement | New referrals stop; existing interview access still follows consent |

Rescheduling is coordinated by the company; there is no automatic candidate reschedule approval. Keep an existing appointment available until the company changes or cancels it. A changed expert may require a fresh quotation; collected test charges must be resolved before changing the paid assignment.

## 5. What each role can see

| Role | Normal view | Limits |
| --- | --- | --- |
| Learner | Own invitations, availability, interview status, joining details and released feedback | Company internal notes and unreleased evaluations are hidden |
| College | Own roster, consent choices, screening, referrals and consented placement progress | Feedback needs an explicit company release to the college; private practice stays private |
| Company | Own hiring roles, candidates, interview offers, evaluations, hiring decisions and service total | No automatic access to a learner's private practice or private resume analysis |
| Interviewer | Own profile, applications, assigned interviews, saved role criteria, agreed compensation and earnings | No general candidate directory or other interviewers' assignments |
| Admin | Approval queues, quotations, support, test finance and platform oversight | Cannot accept partnership or learner consent on someone else's behalf |

An organization owner manages its team. Recruiters handle hiring or placement work; viewers read permitted information. Ownership handover requires the named people to confirm it. Student and candidate labels describe the route into recruitment, not different learner permissions.

## 6. Practice, updates and financial records

**Private learning:** learner chooses HR, technical or coding practice, a suitable duration and, where useful, a guided demo, job-description plan or resume preparation. Practice feedback helps learning. It is not an automatic hiring decision or a prediction that a company will hire someone. Company recruitment and private practice remain separate.

**Updates:** in-app updates and next-step links connect invitations, partnership replies, bookings, evaluation and feedback. Email updates depend on verified email, the user's preference and working email configuration. Calendar download is optional; import a new file after changes because external calendars do not update automatically.

**Finance:** admin configures test pricing, tax treatment and commissions; creates a quote; and can record simulated collections, failures, refunds and payouts. The company sees its service total and relevant tax information. The interviewer sees agreed pay, deductions and net earnings. Internal platform pricing detail is reserved for admin. India/INR is the initial operating context, while currency settings are configurable.

Test payout needs company review, available full test collection, no refund and no open dispute or refund request. Duplicate payout is blocked. Test statements are **not valid GST tax invoices**. Actual payment collection and transfers remain disabled until a provider, business verification and approved policies are ready.

Terms and Privacy links explain responsibilities, information use, support and retention. Signup terms acceptance, placement participation, employer sharing and interview information sharing have separate purposes. Private practice camera or recording permissions do not grant recording permission for an external company meeting.

## Quick client demonstration

Use separate normal sign-ins for each role. Sample people, companies and resumes are fictional examples; check the current sample-account guide in [DEMO_DATA.md](DEMO_DATA.md) for working credentials.

| Show | What the client should understand |
| --- | --- |
| Admin approvals | Who may hire, coordinate placements and conduct professional interviews |
| Company role and college connection | Which role the company needs and which college has agreed to help |
| College student record | Consent → screening → referral; clear status for each student |
| Learner inbox | Same learner journey for direct and college-referred candidates |
| Company assignment | Candidate consent and availability come before booking; shared slots reduce coordination |
| Admin quote, owner approval and expert response | Clear responsibility before an interview is confirmed |
| Candidate and expert interview pages | Shared meeting link, own attendance confirmation, clear next action |
| Expert evaluation and company review | Human evidence, correction if needed and company-owned hiring decision |
| Learner result and college progress | Only reviewed, explicitly released feedback reaches the permitted audience |
| Test financial record and support | No real money; cancellation, concerns and disputes remain traceable |

To demonstrate evaluation, use a scheduled sample interview or complete both participant check-ins; do not try to submit an evaluation from an unanswered invitation. To demonstrate no-show handling, use a separate appointment whose end time has passed.
