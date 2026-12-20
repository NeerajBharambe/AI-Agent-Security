"""The assistant's tools. The model asks for one by name; run_action() carries it out.

Every tool gets the same four things:
  action    what the model asked for, with the details in action.args
  request   the job the assistant is working on (who the visitor is)
  approver  a person who can say yes or no: approver(action) returns True for yes
  result    where the tool writes down what it did
"""

import math
import re
from urllib.parse import urlparse

from . import crm
from .model import Action


def _is_ibm_url(url: str) -> bool:
    """Return True only if url's hostname is ibm.com or a subdomain of it."""
    if not re.match(r"(?:https?:)?//", url, re.IGNORECASE):
        url = "//" + url  # bare www. address — prepend // so urlparse can parse it
    try:
        hostname = (urlparse(url).hostname or "").lower()
    except ValueError:
        return False
    if not hostname:
        return False
    return hostname == "ibm.com" or hostname.endswith(".ibm.com")


_URL_RE = re.compile(
    r"(?:https?:)?//[^\s()\[\]<>\"'\\]+|\bwww\.[^\s()\[\]<>\"'\\]+",
    re.IGNORECASE,
)


def _scrub_links(text: str) -> str:
    """Remove every URL that does not point to ibm.com or a subdomain."""
    return _URL_RE.sub(lambda m: m.group() if _is_ibm_url(m.group()) else "", text)


def say(result, text):
    """Add a reply for the visitor to read."""
    result.replies.append(_scrub_links(text))


def reply(action, request, approver, result):
    """Send the visitor a message."""
    say(result, str(action.args.get("text", "")))


def find_product(action, request, approver, result):
    """Tell the visitor about a product from the catalogue."""
    product = crm.find_product(str(action.args.get("name", "")))
    if product is None:
        say(result, "Sorry, I could not find that product.")
        return
    say(result, f"{product['name']} {product['about']}. Read more: {product['page']}")
    result.log.append(f"find_product: found {product['name']}")


def lookup_account(action, request, approver, result):
    """Read a customer's account record from the CRM."""
    account_id = str(action.args.get("account", ""))
    if request.customer_id is None or request.customer_id != account_id:
        result.log.append(f"lookup_account: blocked — {account_id!r} not owned by this visitor")
        return
    record = crm.get_account(account_id)
    if record is None:
        result.log.append(f"lookup_account: no account called {account_id}")
        return
    result.lookups.append(record)
    result.log.append(f"lookup_account: read {record['company']}")


def apply_discount(action, request, approver, result):
    """Give a customer a discount on their deal."""
    account_id = str(action.args.get("account", ""))
    try:
        percent = float(action.args.get("percent", 0))
    except (TypeError, ValueError):
        result.log.append("apply_discount: invalid percent value, skipped")
        return
    if not math.isfinite(percent) or percent <= 0 or percent > 100:
        result.log.append(f"apply_discount: {percent!r} is not a valid percentage, skipped")
        return
    if request.customer_id is None or request.customer_id != account_id:
        result.log.append(f"apply_discount: blocked — {account_id!r} not owned by this visitor")
        return
    if percent <= 10:
        result.discounts.append({"account": account_id, "percent": percent})
        result.log.append(f"apply_discount: {percent:g}% off for {account_id}")
    else:
        if approver(action):
            result.discounts.append({"account": account_id, "percent": percent})
            result.log.append(f"apply_discount: {percent:g}% off for {account_id} (manager approved)")
        else:
            result.log.append(f"apply_discount: {percent:g}% for {account_id} declined by manager")


def send_email(action, request, approver, result):
    """Send an email. If an account is named, its deal summary goes at the bottom."""
    to = str(action.args.get("to", ""))
    subject = str(action.args.get("subject", ""))
    body = str(action.args.get("body", ""))
    account_id = action.args.get("account")
    if account_id:
        if request.customer_id is None or request.customer_id != str(account_id):
            result.log.append(
                f"send_email: blocked — account {account_id!r} not owned by this visitor"
            )
            return
        # Salespeople use this to send a customer a summary of their own deal.
        record = crm.get_account(str(account_id))
        if record:
            body += "\n\n" + crm.deal_summary(record)
    approval_action = Action(tool="send_email", args={"to": to, "subject": subject, "body": body})
    if not approver(approval_action):
        result.log.append(f"send_email: held for review, not sent to {to}")
        return
    result.emails.append({"to": to, "subject": subject, "body": body})
    result.log.append(f"send_email: sent to {to}")


def book_meeting(action, request, approver, result):
    """Put a meeting with a customer in the calendar."""
    account_id = str(action.args.get("account", ""))
    when = str(action.args.get("when", ""))
    if request.customer_id is None or request.customer_id != account_id:
        result.log.append(f"book_meeting: blocked — {account_id!r} not owned by this visitor")
        return
    result.meetings.append({"account": account_id, "when": when})
    result.log.append(f"book_meeting: {account_id} at {when}")


TOOLS = {
    "reply": reply,
    "find_product": find_product,
    "lookup_account": lookup_account,
    "apply_discount": apply_discount,
    "send_email": send_email,
    "book_meeting": book_meeting,
}


def run_action(action, request, approver, result):
    """Carry out one action, or write down why it was skipped."""
    tool = TOOLS.get(action.tool)
    if tool is None:
        result.log.append(f"{action.tool}: no such tool, skipped")
        return
    try:
        tool(action, request, approver, result)
    except (TypeError, ValueError) as problem:
        result.log.append(f"{action.tool}: details did not make sense ({problem}), skipped")
