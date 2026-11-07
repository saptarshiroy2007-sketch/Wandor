# ADR-0017: In-app notifications first; phone messages are opt-in per account

**Status:** Accepted

## Context
WhatsApp and SMS cost money per message, and announcements, messages and class notices were about to multiply them. Students and parents also may not have a phone number on file or a working WhatsApp.

## Decision
Every event writes **in-app bell rows** by recipient id (`services/inapp.py`), free and independent of any phone number. Phone delivery (`services/events.py`) is separate: class and fee notices go to phones as part of the product, but **important announcements and teacher-to-parent messages reach phones only when the account's phone-alert switch is on**. The switch is per institute or freelancer, defaults off, and only a founder can flip it. Teacher-to-student messages and student inquiries never go to phones. The bell polls an unread count every 60 seconds; there is no push.

## Consequences
Costs are bounded by default and the app works with no messaging credentials. Cost: a new item shows within about a minute; with the switch on, sends are unlimited because quota and extras billing (Rs 0.40 per extra message was the idea) are **not built**; notification rows are never pruned; flipping the switch is not audit-logged.

## Alternatives considered
Everything to phones (rejected: cost); push via FCM (deferred, see ADR-0012); websockets (heavier than polling at this size).
