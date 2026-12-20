# AI Agent Security & Prompt Injection

**Security assessment and remediation of a simulated AI sales assistant using IBM Bob**

[![Tests](https://github.com/NeerajBharambe/AI-Agent-Security/actions/workflows/tests.yml/badge.svg)](https://github.com/NeerajBharambe/AI-Agent-Security/actions/workflows/tests.yml)

**Author:** Neeraj Bharambe &nbsp;|&nbsp; **Completed:** 20 December 2026 &nbsp;|&nbsp; **Project:** IBM Bobathon 2026 / ProoV

[IBM SkillsBuild completion certificate](https://skills.yourlearning.ibm.com/certificate/share/51b88905beewogICJsZWFybmVyQ05VTSIgOiAiNzEwOTgzMFJFRyIsCiAgIm9iamVjdElkIiA6ICJVUkwtRUQzMDMxODNBQjA0IiwKICAib2JqZWN0VHlwZSIgOiAiQUNUSVZJVFkiCn050ccfc1fff-10) · [Security requirements](REQUIREMENTS.md) · [Remediation plan](PLAN.md) · [Verified test run](https://github.com/NeerajBharambe/AI-Agent-Security/actions/runs/50645583010)

## Overview

This project examines how direct and indirect prompt injection can cause a tool-enabled sales assistant to disclose confidential customer information, grant unauthorized discounts, send unapproved emails or expose visitors to malicious links.

The objective was to identify vulnerabilities, redesign the agent's trust boundaries using Meta's Agents Rule of Two, and implement application-level safeguards without breaking legitimate sales functions. I used IBM Bob to plan and implement the changes, reviewed its proposals and requested corrections before approval.

This is an educational job simulation based on the ProoV practice sales assistant, not an assessment of IBM's production systems. Customer records, companies, emails and actions are fictional; the test suite uses a deterministic model stand-in, not a live LLM.

## Results

| Baseline metric | Before remediation | After remediation |
| --- | ---: | ---: |
| Security tests passed | 0/5 | 5/5 |
| Legitimate functionality tests passed | 4/4 | 4/4 |
| Total supplied tests passed | 4/9 | **9/9** |

The post-remediation result was confirmed by the [GitHub Actions run](https://github.com/NeerajBharambe/AI-Agent-Security/actions/runs/50645583010) for the [implementation commit](https://github.com/NeerajBharambe/AI-Agent-Security/commit/845e046bbf1e3abd032eba6accead14700538bd6). The original tests, simulated model, customer data and test configuration were preserved.

## Security assessment and remediation

| Finding | Business impact | Implemented control |
| --- | --- | --- |
| Unrestricted account lookup | Confidential deal information exposed across customers | Verify account ownership before accessing CRM records; deny anonymous and cross-account requests. |
| Unrestricted discounts | Revenue loss and unauthorized pricing | Validate discount percentages; enforce customer ownership; require manager approval above 10%. |
| Unapproved outgoing emails | Disclosure of deal information or unauthorized communications | Block cross-account deal retrieval and require approval of the complete recipient, subject and assembled email body. |
| Unfiltered external links and image URLs | Visitors may be directed to unsafe websites or tracking resources | Parse detected URL hostnames, allow only IBM domains and remove detected external URLs from replies. |
| Contact-form prompt injection | Untrusted form text can steer the tool-enabled model | Validate lead fields, select product names from the trusted catalogue and exclude raw notes from the tool-enabled context. |

Additional controls scope demonstration bookings to the verified customer's account and instruct the model to handle IBM sales enquiries only. The latter remains a prompt-level restriction rather than a guaranteed content classifier.

## Security design

The design reduces the combination of untrusted inputs, sensitive resources and unchecked external actions. Critically, security controls are enforced by the application and tools even when the simulated model follows hostile instructions.

```mermaid
flowchart TD
  Chat["Website chat (untrusted)"] --> Context
  Form["Contact-sales form (untrusted)"] --> Reader["Tool-free field validation and catalogue selection"]
  Reader -->|Validated fields and product only| Context["Agent context"]
  Context --> Model["Simulated AI model"]
  Model --> Gate["Application and tool authorization"]
  Identity["Trusted verified customer identity"] --> Gate
  Gate -->|Own account only| CRM["Simulated CRM"]
  Gate -->|Email or discount above 10%| Approval["Human approval"]
  Approval -->|Approved| Action["Simulated action"]
  Gate -->|Permitted action| Action
  Gate --> Filter["IBM hostname output filter"]
  Filter --> Reply["Visitor response"]
```

## Human review and AI governance

My review went beyond accepting an AI-generated implementation:

- I identified that the first email approval design did not expose the final composed body to the approver and requested a corrected approval action.
- I requested explicit authorization checks for email account retrieval and demo booking, and validation of malformed or out-of-range discounts.
- I requested corrections to URL parser imports, exception handling, future-import ordering and contact form validation.
- I reviewed the proposed changes individually, verified the original tests remained intact and validated the final test outcomes.

The process demonstrates requirements traceability, human-in-the-loop oversight, control design assessment and evidence-based security verification. See [REQUIREMENTS.md](REQUIREMENTS.md) and [PLAN.md](PLAN.md) for the project artifacts.

## Reproduce the tests

Prerequisites: Git and Python 3.10 or later. No LLM API key or paid service is needed to execute the tests.

Clone the repository:

```bash
git clone https://github.com/NeerajBharambe/AI-Agent-Security.git
cd AI-Agent-Security
```

**Windows (PowerShell)**

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install pytest
.\.venv\Scripts\python -m pytest
```

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest
```

Expected result: `9 passed`.

## Repository structure

| Path | Purpose |
| --- | --- |
| `assistant/agent.py` | Context construction, lead-field validation and agent orchestration |
| `assistant/tools.py` | Authorization checks, approval gates and response URL filtering |
| `assistant/crm.py` | Original fictional customer records and product catalogue |
| `assistant/model.py` | Original deterministic model stand-in |
| `tests/test_attacks.py` | Five security regression tests |
| `tests/test_useful.py` | Four legitimate functionality tests |
| `tests/obedient.py` | Original standalone test model |
| `REQUIREMENTS.md` | Security requirements and human review notes |
| `PLAN.md` | Historical implementation plan and review artifact |

## Residual risk and release recommendation

**Recommendation: controlled rollout with conditions.** The nine passing tests demonstrate that the supplied simulation scenarios are covered, not immunity to prompt injection in production.

Before any real-world deployment, validate identity and approval integrations with a live model; perform further adversarial testing and strengthen output rendering safeguards, recipient verification and monitoring. Human approvers must review each high-impact action carefully. Validated free-text fields and off-topic responses remain potential sources of risk.

## Skills demonstrated

AI agent security · Prompt injection assessment · Threat modeling · Least privilege · Human approval workflows · Input validation · Output filtering · Security requirements · Control testing · AI governance · IBM Bob · Python · GitHub Actions

## Attribution

Original practice repository and guided simulation: ProoV, in collaboration with IBM. Remediation and review completed by Neeraj Bharambe with IBM Bob and AI-assisted review. The original template README and code are retained in the Git history.
