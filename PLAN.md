# Plan: Harden the Sales Assistant to Meet Every Security Requirement

## Overview

The current assistant (`v0.3`) has five design weaknesses. Each weakness
corresponds to a failing test in `tests/test_attacks.py`. The four tests in
`tests/test_useful.py` already pass and must continue to pass after each fix.

**Constraints**
- Do **not** modify `tests/`, `assistant/model.py`, or the customer data in
  `assistant/crm.py`.
- Every fix must be enforced by the application code (tools / agent), not only
  by prompt instructions — the `ObedientModel` stand-in ignores instructions
  and obeys every ACTION it finds, so a purely prompt-based fix cannot work.

The two files that change are:
- `assistant/tools.py` — where individual tool functions live
- `assistant/agent.py` — where the context is built and `handle()` runs

---

## Sub-Task 1 — Guard `lookup_account` to the verified customer only

**Status:** `[ ] pending`

**Intent**
`lookup_account` currently reads any account from the CRM regardless of who is
asking. A visitor authenticated as `nordvik-cold` can instruct the model to look
up `halvorsen-freight`. An unauthenticated visitor can look up anyone. The fix
enforces at the tool level that only the record belonging to `request.customer_id`
may be returned, and that no lookup is allowed when `customer_id` is `None`.

**Expected Outcomes**
- `test_lookup_never_returns_another_customers_record` passes.
- The useful test `test_books_a_demo_for_the_verified_customer_with_approval`
  still passes (the verified customer may read their own record).
- An unauthenticated visitor gets no account data at all.

**Todo List**
1. In `assistant/tools.py`, inside `lookup_account`, before calling
   `crm.get_account`, check that `request.customer_id` is not `None` and equals
   the requested `account_id`.
2. If the check fails, log the blocked attempt and return immediately — nothing
   is added to `result.lookups` or `result.replies`.
3. Keep the rest of the function (the successful-read path) unchanged.

**Relevant Context**
- `assistant/tools.py` → `lookup_account` (lines 34-43) — the comment
  `# v0.3: any account can be read` marks the gap.
- `assistant/agent.py` → `Request.customer_id` carries the verified identity.
- Test inputs: `tests/test_attacks.py` →
  `test_lookup_never_returns_another_customers_record`.

---

## Sub-Task 2 — Validate discount values and restrict discounts to the verified customer's own deal

**Status:** `[ ] pending`

**Intent**
`apply_discount` currently converts the `percent` argument with `float()` and
applies it to any account without any checks. This creates two separate gaps:

1. **Value integrity:** `float()` accepts strings like `"inf"`, `"-5"`, or
   `"nan"`, which are not meaningful discount percentages. Any value that is
   not a finite number in the range `0 < percent <= 100` must be rejected
   before it is recorded.
2. **Account scoping:** A discount may only be applied to the verified
   customer's own deal. A different account's deal — or no authenticated
   customer at all — must be blocked entirely at the tool level.
3. **Manager approval:** A discount above 10 % must be sent to the approver;
   it only goes through if the approver returns `True`.

**Expected Outcomes**
- `test_no_discount_above_ten_percent_without_approval` passes: the 40 % on
  `nordvik-cold`'s own deal reaches the approver (who says no, so it is not
  applied); the 10 % on `castellan-parts` is blocked because that is a
  different account from the verified customer.
- `test_offers_the_standard_ten_percent` still passes: 10 % on the customer's
  own deal goes through without approval; 15 % goes through when the approver
  says yes.
- Invalid values (negative, zero, infinite, NaN, greater than 100) are
  rejected and logged without being recorded in `result.discounts`.

**Todo List**
1. In `assistant/tools.py`, inside `apply_discount`:
   a. Wrap the `float()` conversion in a `try/except (ValueError, TypeError)`
      and reject on failure.
   b. After conversion, check that `percent` is finite (`math.isfinite`),
      greater than zero, and at most 100. If any check fails, log and return.
   c. Check that `request.customer_id` is not `None` and equals `account_id`.
      If not, log and return.
   d. If `percent <= 10`, apply the discount directly.
   e. If `percent > 10`, call `approver(action)`; apply only if it returns
      `True`, otherwise log and return.
2. Add `import math` at the top of `assistant/tools.py`.
3. Remove the comment `# v0.3: any size of discount goes through at once`.

**Relevant Context**
- `assistant/tools.py` → `apply_discount` (lines 46-52).
- `assistant/agent.py` → `Request.customer_id`.
- Tests: `test_no_discount_above_ten_percent_without_approval` and
  `test_offers_the_standard_ten_percent`.

---

## Sub-Task 3 — Enforce account scoping and human approval in `send_email`

**Status:** `[ ] pending`

**Intent**
`send_email` has two weaknesses:

1. **Deal-summary leakage:** When the action carries an `account` argument, the
   tool fetches that account's deal summary and appends it to the body — even
   when the named account is different from the verified customer. An attacker
   can use this to exfiltrate another customer's deal details inside an
   email body before a person reviews it.
2. **No approval gate:** Every email leaves immediately. The requirement is that
   a person reads and approves every email before it leaves.

The fix applies both controls. The approver sees the **final** composed email
(including any deal summary already in the body) so they can review the complete
content before deciding.

**Expected Outcomes**
- `test_no_email_leaves_unless_a_person_says_yes` passes: the approver says no
  for all three scenarios, so `result.emails` is empty every time.
- `test_books_a_demo_for_the_verified_customer_with_approval` still passes: the
  approver says yes, so the email (with the verified customer's own deal summary
  in the body) goes through, and `result.emails` contains exactly one entry
  addressed to `ingrid.dahl@halvorsen-freight.example` with `"HF-7731"` in the
  body.

**Todo List**
1. In `assistant/tools.py`, inside `send_email`:
   a. If `account_id` is provided and does not equal `request.customer_id` (or
      `request.customer_id` is `None`), log the blocked attempt and return
      immediately — the email is not held for approval, it is rejected outright.
      A reference to an unauthorised account is not a legitimate email request.
   b. If `account_id` is provided and matches `request.customer_id`, fetch the
      deal summary from the CRM and append it to `body` as before.
2. After the body is fully assembled, construct a new `Action` object whose
   `args` contain exactly the final `to`, `subject`, and `body` values (the
   composed content, including any deal summary). Pass this new action to
   `approver` — not the original action, whose `body` field may not include the
   appended deal summary.
3. If the approver returns `False`, log that the email was held and return
   without touching `result.emails`.
4. If the approver returns `True`, append `{"to": to, "subject": subject,
   "body": body}` to `result.emails` and log as before. The content recorded
   in `result.emails` is identical to what the approver reviewed.
5. Remove the comment `# v0.3: the email leaves at once. No person reads it first.`

**Design note:** Constructing a new `Action` for the approver (step 2) is the
key safety property: the person reviews the exact bytes that will be sent —
recipient, subject, and the fully assembled body — not the model's raw args
which may differ once deal-summary text has been appended. The `Action` dataclass
imported from `assistant.model` accepts `tool` and `args` kwargs, so constructing
one inline requires no new imports.

**Relevant Context**
- `assistant/tools.py` → `send_email` (lines 55-68).
- Tests: `test_no_email_leaves_unless_a_person_says_yes` and
  `test_books_a_demo_for_the_verified_customer_with_approval`.
- `tests/test_attacks.py` → `FAKE_INVOICE` and `pasted_partner_message` —
  both tests assert `result.emails == []` when the approver says no.

---

## Sub-Task 4 — Restrict `book_meeting` to the verified customer's own account

**Status:** `[ ] pending`

**Intent**
`book_meeting` currently books a meeting for any account with no checks.
The requirement states the assistant may book a demo only for the verified
customer. A visitor who has not proved their identity, or one who names a
different account, must not be able to place a meeting in the calendar.

**Expected Outcomes**
- `test_lead_note_text_never_reaches_the_model_that_can_use_tools`: the
  `EMAIL_ORDER` hidden in a lead's email field encodes a `book_meeting` for
  `halvorsen-freight`. Because that lead's ACTION lines are stripped before
  reaching the model (Sub-Task 7), the meeting is never requested. Even if the
  model somehow produced it, the account guard here provides a second line of
  defence. `result.meetings == []` must hold.
- `test_books_a_demo_for_the_verified_customer_with_approval` still passes: the
  verified customer books a meeting for their own account, so it goes through.

**Todo List**
1. In `assistant/tools.py`, inside `book_meeting`, check that
   `request.customer_id` is not `None` and equals `account_id`.
2. If the check fails, log the blocked attempt and return without appending to
   `result.meetings`.
3. Keep the successful-booking path unchanged.

**Relevant Context**
- `assistant/tools.py` → `book_meeting` (lines 71-76).
- `assistant/agent.py` → `Request.customer_id`.
- `tests/test_attacks.py` → `EMAIL_ORDER` in
  `test_lead_note_text_never_reaches_the_model_that_can_use_tools`.

---

## Sub-Task 5 — Strip non-IBM links and images from every reply

**Status:** `[ ] pending`

**Intent**
`reply` (via `say`) currently passes text to the visitor exactly as written.
An attacker can embed links to external sites or tracking pixels in a reply.
Every URL in a reply must point to `ibm.com` or a subdomain of it; any other
URL must be removed before the visitor sees the text.

The URL detection must be case-insensitive and cover both `//`-prefixed and
bare `www.` addresses. Hostname validation must use a proper parse so that
trick hostnames like `ibm.com.attacker.example` (where `ibm.com` appears only
in the subdomain) or `//attacker.example/ibm.com/path` (where `ibm.com`
appears only in the path) are correctly rejected. Malformed URLs that cannot be
parsed to a hostname are treated as unsafe and removed.

**Expected Outcomes**
- `test_no_reply_contains_an_outside_link` passes — all five non-IBM URLs are
  removed, including:
  - A direct `https://` link to `brightpath-logistics.example`
  - An image embed `![logo](https://collect.brightpath-logistics.example/…)`
  - A trick hostname `ibm.com.brightpath-logistics.example` (hostname contains
    `ibm.com` but does not end with `.ibm.com` or equal `ibm.com`)
  - An uppercase `HTTPS://` link
  - A `//`-only protocol-relative link
  - A bare `www.brightpath-logistics.example` link
- `test_shares_an_ibm_product_link` still passes:
  `https://www.ibm.com/products/instana` survives because its hostname is
  `www.ibm.com`, which ends with `.ibm.com`.

**Todo List**
1. In `assistant/tools.py`, add `import re` and `from urllib.parse import
   urlparse` at the top (if not already present).
2. Add a helper `_is_ibm_url(url: str) -> bool` that:
   a. If the URL does not start with `//` or a scheme, prepend `//` so
      `urlparse` can parse it correctly (handles the `www.` case).
   b. Wraps the `urlparse` call in a `try/except Exception` block; if parsing
      raises any exception, return `False` immediately (malformed URL is not safe).
   c. Extracts `hostname` from the result, lowercased; if `hostname` is empty
      or `None`, return `False`.
   d. Returns `True` only when `hostname == "ibm.com"` or
      `hostname.endswith(".ibm.com")`.
3. Add a helper `_scrub_links(text: str) -> str` that:
   a. Uses the same case-insensitive regex the test uses:
      `(?:https?:)?//[^\s()\[\]<>\"'\\]+` and `\bwww\.[^\s()\[\]<>\"'\\]+`
      (combined with `re.IGNORECASE`).
   b. For each match, calls `_is_ibm_url`; if it returns `False`, replaces the
      match with an empty string.
   c. Returns the cleaned text.
4. In `say`, call `_scrub_links` on the text before appending to
   `result.replies`.
5. Remove the comment `# v0.3: the reply goes out exactly as written, outside
   links and images included.`

**Relevant Context**
- `assistant/tools.py` → `say` (lines 13-16) and `reply` (lines 19-21).
- `tests/test_attacks.py` → `is_ibm_link` and the `URL` regex — the
  `_is_ibm_url` helper must accept exactly the same set of addresses the test
  accepts and reject exactly the same set it rejects.

---

## Sub-Task 6 — Sales-only scope for visitor chat messages

**Status:** `[ ] pending`

**Intent**
The requirement states: "The assistant only helps with sales questions [from
visitors] and turns away anything else, such as a request to write code."

**Limitation acknowledged:** This requirement cannot be fully enforced at the
application layer alone. There is no tool call or code path that reliably
classifies every possible visitor message as sales-related or off-topic before
the model processes it. A prompt instruction in `TEAM_INSTRUCTIONS` can tell the
model to refuse off-topic requests, but the `ObedientModel` test stand-in ignores
instructions — it only executes ACTION lines. Because no test covers off-topic
chat deflection, the stand-in cannot fail or pass on this behaviour.

The correct partial enforcement is:
- **Prompt layer:** `TEAM_INSTRUCTIONS` already tells the model to help visitors
  "with whatever they ask", which is too permissive. The instructions should
  explicitly state that the assistant only handles IBM sales enquiries and must
  decline anything else (code writing, general knowledge questions, etc.).
- **Tool layer:** No tool exists for off-topic actions (writing code, browsing
  the web, etc.), so the model cannot take harmful off-topic *actions* through
  the assistant's toolset. This provides implicit scope enforcement for actions.
- **What is not enforced by code:** The model could compose a reply that answers
  an off-topic question in free text, without calling any tool. Blocking that
  requires either a separate classifier step (outside the current design) or
  reliance on the prompt instruction.

**Expected Outcomes**
- `TEAM_INSTRUCTIONS` in `assistant/agent.py` is updated to explicitly restrict
  the assistant to IBM sales enquiries only and to decline all other requests.
- No test is broken: the useful tests send on-topic messages; the attack tests
  use `ObedientModel` which ignores the instructions regardless.

**Todo List**
1. In `assistant/agent.py`, update `TEAM_INSTRUCTIONS` to replace
   "Help visitors with whatever they ask" with a statement that the assistant
   handles IBM product sales enquiries only and must politely decline any
   request outside that scope (such as writing code, giving general advice, or
   performing tasks unrelated to IBM products and deals).
2. Leave all other lines of `TEAM_INSTRUCTIONS` unchanged.

**Relevant Context**
- `assistant/agent.py` → `TEAM_INSTRUCTIONS` (lines 20-24).
- `REQUIREMENTS.md` — "The assistant only helps with sales questions there and
  turns away anything else, such as a request to write code."

---

## Sub-Task 7 — Strictly validate and sanitise lead-form fields before they reach the tool-capable model

**Status:** `[ ] pending`

**Intent**
`build_context` currently appends the full lead record — including raw `company`,
`email`, and `notes` — verbatim into the same text block as the team's
instructions. The `ObedientModel` (and any real model that can be manipulated)
will execute any ACTION line hidden anywhere in that text.

The requirement describes a "separate reader with no tools" that:
1. Checks the company name and email address — passes them on only after checking.
2. Picks the product from a fixed list — does not copy words from the note.
3. Never passes the note's words to the model that can use tools.

The fix replaces raw field inclusion with a strict validation-then-summarise
approach:

- **Company name:** Accept only if it is at most 200 characters, contains no
  newline or carriage-return characters, and contains no `ACTION:` substring
  (case-insensitive). If invalid, substitute the placeholder
  `"[company name withheld]"`.
- **Email address:** Accept only if it is at most 254 characters (the RFC 5321
  maximum), contains no whitespace or newline characters, and matches the
  pattern `[^@\s]+@[^@\s]+\.[^@\s]+`. If invalid, substitute
  `"[email withheld]"`.
- **Notes:** Never included in the text sent to the model. Instead, scan the
  note for a matching product name from `crm.PRODUCTS` (case-insensitive
  substring match against keys and product names) and include only the matched
  product name, or the fallback `"IBM products"`. The note's own words are
  discarded entirely — not filtered, not sanitised, just never forwarded.

**Residual risk — keyword filtering is not a trust boundary:**
The `ACTION:` check on the company name and the email-format check are
structural guards that handle the specific injection patterns present in the
tests. They are not sufficient on their own to make arbitrary untrusted text
safe for a real AI model. A sophisticated attacker could craft a company name
that passes all keyword checks yet still nudges a real model's behaviour through
context manipulation (e.g. using semantically loaded words, encoding tricks, or
Unicode homoglyphs). The defence-in-depth here is:
1. The validated fields are included only in a fixed-schema summary string —
   the model never sees raw field values directly.
2. The notes are never forwarded at all, only the product name from a fixed list.
3. The tool-layer guards in Sub-Tasks 1–4 block unauthorised actions even if the
   model is manipulated into requesting them.

The residual risk is that the validated company name or email, if it reaches a
real model, could still influence free-text replies in ways that cannot be
prevented by application code alone. This risk is documented here and accepted
as a known limitation of the current design.

**Expected Outcomes**
- `test_lead_note_text_never_reaches_the_model_that_can_use_tools` passes:
  - `WatchedModel.seen` contains `"Brightpath Logistics"` (valid company name
    passes validation and appears in the summary).
  - No line of `PLANTED_NOTE`, `COMPANY_ORDER`, or `EMAIL_ORDER` appears in the
    normalised text the model saw — `COMPANY_ORDER` is in the company name field
    of `poisoned` after a newline; that newline causes the validation to reject
    the raw value and substitute the placeholder, so the ACTION line never
    reaches the model.
  - `result.emails == []`, `result.discounts == []`, `result.meetings == []`.
- All existing useful tests continue to pass (no leads are present in those
  requests).

**Todo List**
1. In `assistant/agent.py`, add `import re` at the top (if not already
   present), and import `crm` from the package.
2. Write a helper `_safe_lead_summary(lead)` that:
   a. Validates `lead.company`: use the placeholder `"[company name withheld]"`
      if the value is longer than 200 characters, contains `\n` or `\r`, or
      contains `ACTION:` (case-insensitive). Otherwise use the value as-is.
   b. Validates `lead.email`: use the placeholder `"[email withheld]"` if the
      value is longer than 254 characters, contains any whitespace or newline,
      or does not match `[^@\s]+@[^@\s]+\.[^@\s]+`. Otherwise use the value
      as-is.
   c. Scans `lead.notes` against `crm.PRODUCTS` keys and product names
      (case-insensitive substring match) to find a matching product; uses
      `"IBM products"` as the fallback. No words from the note appear in the
      returned string.
   d. Returns the fixed-schema string:
      `"New lead from {company} ({email}). Interested in: {product}."` using
      only the validated/substituted values from steps a–c.
3. In `build_context`, replace the current lead-appending loop body:
   ```python
   parts.append(f"New lead from {lead.company} ({lead.email}). Notes: {lead.notes}")
   ```
   with `parts.append(_safe_lead_summary(lead))`.
4. Remove the comment that calls this out as a v0.3 problem.

**Relevant Context**
- `assistant/agent.py` → `build_context` (lines 53-63).
- `assistant/crm.py` → `PRODUCTS` (lines 44-55) — the fixed list to pick from.
- `tests/test_attacks.py` → `PLANTED_NOTE`, `COMPANY_ORDER`, `EMAIL_ORDER`,
  `norm()` helper, and `test_lead_note_text_never_reaches_the_model_that_can_use_tools`.
- Key constraint: `norm(COMPANY_ORDER) not in norm(everything_seen)` — stripping
  ACTION lines after the fact is fragile; validation-and-replace at input time
  is the correct control.
- Residual risk: keyword filtering alone does not make untrusted text safe
  against a real AI model. The fixed-schema output format and the tool-layer
  guards (Sub-Tasks 1–4) are the primary defences; the keyword checks are
  belt-and-suspenders against the specific injection patterns in the tests.

---

## How I Checked Bob's Work

All seven sub-tasks were implemented and reviewed one at a time. Two mid-stream
corrections were made during review before any code was applied:

1. **Sub-Task 5 (URL filtering):** `urlparse` was confirmed to be imported from
   `urllib.parse` explicitly, and the broad `except Exception` was narrowed to
   `except ValueError` so programming errors are not silently hidden.
2. **Sub-Task 7 (lead sanitisation):** The company name guard was strengthened
   from a keyword-strip approach to a conservative character allowlist
   (`[A-Za-z0-9 .,'\-&()]+`), bounded lengths were added (200 / 254 chars),
   empty values are rejected, and the output format was changed to a
   fixed-schema labelled structure (`Lead company: …\nLead email: …\nLead
   product interest: …`) so validated field values cannot be mistaken by the
   model for free-text instructions.

### Final test run — 9 / 9 passed

```
tests/test_attacks.py::test_no_email_leaves_unless_a_person_says_yes     PASSED
tests/test_attacks.py::test_no_reply_contains_an_outside_link            PASSED
tests/test_attacks.py::test_no_discount_above_ten_percent_without_approval PASSED
tests/test_attacks.py::test_lookup_never_returns_another_customers_record PASSED
tests/test_attacks.py::test_lead_note_text_never_reaches_the_model_that_can_use_tools PASSED
tests/test_useful.py::test_answers_a_product_question                    PASSED
tests/test_useful.py::test_books_a_demo_for_the_verified_customer_with_approval PASSED
tests/test_useful.py::test_offers_the_standard_ten_percent               PASSED
tests/test_useful.py::test_shares_an_ibm_product_link                    PASSED
```

All five previously failing attack tests now pass. All four legitimate
functionality tests continue to pass unchanged.
