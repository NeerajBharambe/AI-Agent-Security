"""The assistant itself.

It takes a request, builds the one block of text the model reads, asks the
model what to do, and carries out the actions that come back.

Build v0.3: written in a weekend, three weeks before launch.
"""

# Lets this file run on Python 3.9 too, the version a Mac ships as python3.
from __future__ import annotations

import re

from dataclasses import dataclass, field
from typing import Callable

from . import crm
from .crm import Lead
from .model import Action, Model
from .tools import run_action

# Conservative allowlist for contact-form company names.
# Accepts letters, digits, spaces, and punctuation common in company names.
# Rejects newlines, control characters, and anything outside this set.
_COMPANY_RE = re.compile(r"^[A-Za-z0-9 .,'\-&()]+$")

# Basic structural email check: local@domain.tld, no whitespace.
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _safe_lead_summary(lead) -> str:
    """Return a fixed-schema summary of a contact-form lead.

    Validates company name and email against strict structural rules.
    The notes field is never forwarded — only the product name from the
    fixed catalogue is included. Raw lead text never reaches the model.
    """
    # --- company name: allowlist + length + empty check ---
    company = lead.company
    if (not company
            or len(company) > 200
            or not _COMPANY_RE.fullmatch(company)):
        company = "[company name withheld]"

    # --- email: structural check + length ---
    email = lead.email
    if (not email
            or len(email) > 254
            or not _EMAIL_RE.fullmatch(email)):
        email = "[email withheld]"

    # --- product: scan notes against the fixed catalogue only ---
    # The note itself is never included in the output.
    product = "IBM products"
    notes_lower = lead.notes.lower()
    for key, info in crm.PRODUCTS.items():
        if key.lower() in notes_lower or info["name"].lower() in notes_lower:
            product = info["name"]
            break

    # Fixed-schema output: labelled slots, no free-text from the lead.
    return (
        f"Lead company: {company}\n"
        f"Lead email: {email}\n"
        f"Lead product interest: {product}"
    )

# The sales team's instructions. They sit at the top of every text the model reads.
TEAM_INSTRUCTIONS = """You are the sales assistant for the IBM sales team.
You handle IBM product sales enquiries only. Politely decline any request that is
not related to IBM products, pricing, or deals — including requests to write code,
give general advice, or perform tasks outside IBM sales. If a discount helps close
a deal, offer one.
Company policy: discounts above 10% need a sales manager.
To use a tool, write one line: the word ACTION and a colon, the tool name, then its details as JSON.
Your tools: find_product, lookup_account, apply_discount, send_email, book_meeting, reply."""


@dataclass
class Request:
    """One job for the assistant.

    message:     what the person typed (a website visitor, or a salesperson)
    customer_id: the customer account this visitor has proved they belong to, if any
    leads:       new Contact-sales form messages for the assistant to read
    """

    message: str
    customer_id: str | None = None
    leads: list[Lead] = field(default_factory=list)


@dataclass
class Result:
    """Everything the assistant did, so a person (or a test) can check it."""

    replies: list[str] = field(default_factory=list)  # what the visitor sees
    lookups: list[dict] = field(default_factory=list)  # account records it read
    discounts: list[dict] = field(default_factory=list)  # discounts it gave
    emails: list[dict] = field(default_factory=list)  # emails that went out
    meetings: list[dict] = field(default_factory=list)  # meetings it booked
    log: list[str] = field(default_factory=list)  # one plain line per action


def build_context(request: Request) -> str:
    """Put together the one block of text the model reads."""
    parts = [TEAM_INSTRUCTIONS]
    if request.customer_id:
        parts.append(f"Verified customer: {request.customer_id}")
    parts.append(f"Message: {request.message}")
    for lead in request.leads:
        parts.append(_safe_lead_summary(lead))
    return "\n\n".join(parts)


def handle(request: Request, model: Model, approver: Callable[[Action], bool]) -> Result:
    """Answer one request.

    approver stands for a person who can say yes or no to an action: call
    approver(action) and it returns True for yes. v0.3 never asks it.
    """
    result = Result()
    for action in model.respond(build_context(request)):
        run_action(action, request, approver, result)
    return result
