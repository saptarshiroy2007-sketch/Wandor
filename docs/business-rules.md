# Business rules

**Audience:** developers, support and the co-founders. **Owner:** the founders decide the rules; the lead developer keeps this page matching the code.
Where a rule lives in code is listed so you can check it. If this page and the code disagree, the code wins and this page is a bug.

## 1. Who is who

The product has four kinds of staff (names are final; the UI says "Super admin" only for the founders and "Institute admin" for a coaching-centre owner) plus students and parents. Full detail: [ADR-0014](adr/0014-roles-and-institute-teacher-scope.md).

| Person | Token role | Can do |
|---|---|---|
| **Super admin** (the two founders) | `platform_admin` | `/admin` only: dashboard, account list, directories of institutes and freelancers with student counts and money blocks, ban/lift, extend grace, switch phone alerts. Cannot use tenant data |
| **Institute admin** (centre owner) | `institute_admin` | Their institute only: students, teachers and which batches each teacher gets, batches, fees, billing, timetable and scheduling, per-teacher activity, the parent inbox, announcements. Pays for the institute's plan |
| **Institute teacher** | `teacher` | Only their **assigned batches**: classes, attendance, tests, announcements, parent/student messages. **No money** (fees, payments, receipts, billing) and no structure changes (add/delete students, create/rename/delete batches). Can reset a student's or parent's PIN. Sees nothing until assigned a batch |
| **Freelance teacher** | `teacher` | Everything for their own students, including fees and their own billing. Fully separate from institutes |
| Student | `student` | Timetable, tests, attendance, announcements, pays fees, sends "contact me" inquiries, reads teacher replies |
| Parent | `parent` (`sub` = child's id) | The child's view, pays fees, messages the teacher or asks for a meeting, reads teacher messages. Has a bell only if the child has a parent login |

There is **no owner-teacher flag** any more; it was a hidden second admin and was removed (migration 0022). A parent request always reaches the batch's teachers and the institute admin; the admin also sees requests for a batch nobody teaches.

Tenant data is isolated per institute, or per independent teacher ([ADR-0003](adr/0003-tenant-scoping.md)).

## 2. Plans

Defined in `backend/app/plans.py` (the only place limits live). Prices are **placeholders**, excluding GST; GST (18% by default, `GST_RATE_BPS`) is added on top.

| | Free | Basic | Pro |
|---|---|---|---|
| Monthly price (base) | 0 | 499 | 1499 |
| Yearly price (base) | 0 | 4990 | 14990 |
| Students | 25 | 150 | unlimited |
| Teachers | 1 | 3 | 15 |
| Online fee collection | no | yes | yes |
| Fee reminders (WhatsApp/SMS) | no | yes | yes |

Seats are checked when a teacher or student is added (`assert_can_add_students/teacher`).

New accounts get a Pro trial of `TRIAL_DAYS` days (default 14; 0 turns the trial off). There is **no permanent free tier in practice**: once enforcement is on, free and lapsed accounts follow the same clock ([ADR-0009](adr/0009-no-free-plan.md)).

## 3. Access lifecycle

Computed from the subscription row on every request (`services/access.py`); nothing is stored or scheduled.

```mermaid
timeline
    title Unpaid account, counted from the end of the paid period
    Day 0 : Period ends unpaid
    Days 0-3 : Buffer, full features (BILLING_GRACE_DAYS = 3)
    Days 3-18 : Grace, attendance / tests / analytics paused (LIMITED_GRACE_DAYS = 15)
    Day 18 : Banned, login works but everything returns 403 except Billing
```

| State | What the user sees | What works |
|---|---|---|
| Active (including the 3-day buffer) | Normal; a banner appears once lapsed | Everything |
| Grace | Banner with the ban date; guarded actions return **402** | Viewing, fees, billing; attendance, tests and analytics are off |
| Banned (payment) | **403** with `X-Account-Status: banned_payment` | Billing only, so they can pay. Non-payers (students, institute teachers) are told to contact their institute (`X-Account-Can-Pay` is absent) |
| Banned (admin) | **403** `banned_admin` | Nothing, not even Billing. Only a founder can lift it |

Rules worth knowing:
- **Paying restores access instantly**, unless the account is admin-banned.
- **`ENFORCEMENT_START` blank means the whole lifecycle is off** (everyone is active). When set, accounts with no live paid period start their clock *at that date*, never earlier, so setting it cannot retroactively ban anyone.
- A founder can **extend grace** per account (`grace_until`); it only ever pushes the ban date later.
- Total time to ban is **18 days** (3 + 15). The founders still need to confirm whether they mean 15 or 18 (see [open questions](#8-open-questions)).
- Students and parents are affected through their teacher/institute's state; they cannot pay it.

### Who can pay

Only freelance teachers and institute admins pay Wandor. Institute teachers, students and parents cannot, so a payment-banned institute shows them "contact your institute" with no pay button.

## 4. Subscription billing

- Subscribe: a Razorpay Subscription at the Razorpay Plan price (which must equal base + GST). Plan ids are in config.
- The **webhook is the source of truth**; the browser verify call is only for instant UI.
- Each charge issues a **GST invoice**, numbered `WND/<fy>/<6 digits>`, consecutive per financial year (April to March).
- Upgrade now: pays the **prorated difference** through a one-off Order; the new plan applies once it is captured ([ADR-0013](adr/0013-upgrade-via-order.md)).
- Downgrade or cancel: takes effect at the end of the paid period.

## 5. Student fees

- Money goes **to the teacher or institute** through Razorpay Route to their linked account, not to Wandor. Wandor takes `FEE_PLATFORM_COMMISSION_BPS` (default 0 = nothing).
- Only owners on a plan with `online_fee_collection` can take online payments; others record cash/UPI manually.
- A fee's paid state changes only through the ledger ([ADR-0006](adr/0006-fee-payment-ledger.md)). Partial payments are allowed; a fee is paid when payments sum to the amount.
- Fee amounts: new money columns are integer paise; the legacy `fee_records` columns are rupee floats (see [database.md](database.md)).
- Reminders are a paid message, so only plans with `fee_reminders` get them. They go out once a day at `FEE_REMINDER_HOUR` **UTC**.

## 6. Messages and notices

| What | Reaches | Phone message? |
|---|---|---|
| Class scheduled / rescheduled / cancelled | The batch's students and parents (in-app, and WhatsApp/SMS); a cancellation also tells the institute admin | Always (class notices are part of the product) |
| Absent mark | That student's parent | Yes |
| Test result | Student and parent | Yes |
| Announcement, **normal** | Students and parents who can see it (a batch notice: that batch only) | **No**, in-app only |
| Announcement, **important** | Same people | In-app always; **phones only when the account's phone-alert switch is on** |
| Teacher to **one parent** | That parent | In-app if they have a login; phone only if they have no login **and** the switch is on |
| Teacher to **one student** | That student | Never (in-app only) |
| Student "please contact me" | The batch's teachers (a freelancer's own teacher) | Never; limited to 5 a minute and 20 a day per student |
| Parent message / meeting request | The batch's teachers and the institute admin | Staff alert by phone |
| Admin announcement | The teachers concerned (and students and parents in the bell) | Staff alert by phone |

The **phone-alert switch** is per account (institute, or freelance teacher), default **off**, and only a founder can change it. Institutes can read it, never change it. An institute teacher follows the institute's. Phone messages cost money and **no quota or extras billing exists yet** (the idea was Rs 0.40 per message beyond a quota), so with the switch on, sends are unlimited. Until that is built, leave it off except by hand.

## 7. Tests and attendance

- Attendance and tests are **paused during grace**. Marking a student *late* counts as present, so percentages are unchanged.
- Test submissions are accepted up to `TEST_SUBMIT_GRACE_SECONDS` (120) after the duration ends.
- On Android a locked test pins the screen and **flags** any attempt to leave ([ADR-0008](adr/0008-screen-pinning-lock.md)). It does not prevent leaving.

## 8. Open questions

| Question | Who decides | Effect |
|---|---|---|
| Is the ban 15 or 18 days after the period ends? The code does 3 + 15 = 18; some copy says 15 | Founders | Change `BILLING_GRACE_DAYS`/`LIMITED_GRACE_DAYS` and the wording in the UI |
| Real prices | Founders | Edit `plans.py` and recreate the four Razorpay Plans |
| Commission on fee payments | Founders | `FEE_PLATFORM_COMMISSION_BPS` |
| Build phone-message quota and extras billing, or keep phone alerts off by default for everyone | Founders | Today: unlimited once switched on |
| The `ENFORCEMENT_START` date and how it is announced | Founders | Until it is set, nobody is ever locked for non-payment |
| Allow non-Indian phone numbers? | Founders | `OTP_INDIAN_NUMBERS_ONLY` (default: Indian only) |
| Who files GST for the invoices the app issues | Founders and their accountant | Legal |
| Keep tokens in `localStorage` | Owners (recorded decision) | Security trade-off, see [security.md](security.md) |
