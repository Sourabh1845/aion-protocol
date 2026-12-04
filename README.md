# AION Protocol

[![tests](https://github.com/Sourabh1845/aion-protocol/actions/workflows/ci.yml/badge.svg)](https://github.com/Sourabh1845/aion-protocol/actions/workflows/ci.yml)
[![PyPI version](https://badge.fury.io/py/aion-core.svg)](https://pypi.org/project/aion-core/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **The trust layer for autonomous AI agents.** Identity, limits, and cryptographic proof for every agent action — without trusting the agent.

AI agents no longer just chat — they spend money, execute code, delete files, and delegate to other agents. They need a bank-grade control layer. AION is that layer.

AION does not move money. It decides **whether an agent action is allowed**, and cryptographically proves what happened.

---

## Installation

```bash
pip install aion-core
```

> AION ships as **`aion-core`** on PyPI (v2.1+). The older `aion-protocol` package (v2.0.0) predates the Payment Trust Rails — use `aion-core` for the full trust layer.

---

## Quick Start

Verify your installation:

```bash
aion doctor        # verify your install (~5 seconds)
aion demo          # run the full trust-layer demo (~60 seconds)
```

### 1. CrewAI — Enforce a $5 Spend Limit

Restrict any agent in your CrewAI crew so it cannot authorize spend above $5.00, and ensure every payment is signed, one-time, and replay-protected.

```python
from crewai import Agent, Task, Crew, Process
from aion import issue, enforce, Mandate

# 1. Issue a signed Intent Mandate for the agent
mandate = issue(
    scope="payment.execute",
    amount_limit=5.00,          # $5 maximum spend
    payee_allowlist=["vendor-a.com", "vendor-b.com"],
    ttl_seconds=3600,           # expires in 1 hour
    issuer="compliance-team"
)

# 2. CrewAI agent that must respect AION before spending
spending_agent = Agent(
    role="Procurement Agent",
    goal="Purchase approved supplies within budget",
    backstory="You are a procurement agent with strict spending limits.",
    allow_delegation=False,
)

def authorized_spend(amount: float, payee: str) -> bool:
    """AION gate: verify the mandate before any spend."""
    if amount > mandate.amount_limit:
        return False  # BUDGET_EXHAUSTED
    if payee not in mandate.payee_allowlist:
        return False  # PAYEE_NOT_ALLOWED

    result = enforce(mandate.jti, "payment.execute")
    return result.get("status") == "ENFORCED"

task = Task(
    description="Buy office supplies under $5",
    agent=spending_agent,
    expected_action="Call authorized_spend() before executing payment",
)

crew = Crew(agents=[spending_agent], tasks=[task], process=Process.sequential)
crew.kickoff()
```

### 2. LangChain — Safely Execute Terminal Commands

Wrap any LangChain tool with AION enforcement. The agent cannot run `rm -rf`, `curl`, or unauthorized shell commands without a valid, non-replayable mandate.

```python
from langchain.agents import initialize_agent, AgentType, Tool
from langchain_community.llms import Ollama
from aion import issue, enforce
import subprocess

# 1. Issue a narrow mandate: terminal read-only, one-time use
terminal_mandate = issue(
    scope="terminal.execute",
    command_allowlist=["ls", "pwd", "cat"],
    max_uses=1,               # single-use mandate (replay-proof)
    ttl_seconds=300,
    issuer="security-team"
)

```

## What AION Provides

| Pillar | Mechanism | Guarantee |
|--------|-----------|-----------|
| **🪪 Identity** | Signed Intent Mandates (cryptographic keys) | `AGENT_MISMATCH` — rogue agents cannot forge identity |
| **🔑 Authority & Limits** | Signed mandates with budget + payee allowlist + expiry | `AMOUNT_LIMIT` / `PAYEE_NOT_ALLOWED` — agent cannot exceed bounds |
| **⏳ Scope & Expiry** | TTL, clock-skew tolerance, single-use nonces | `AUTH_EXPIRED` / `AUTH_CONSUMED` — replay attacks impossible |
| **🧾 Audit & Receipts** | Hash-chained tamper-evident ledger | `chain_intact: false` — any tampering detected |
| **⚖️ Disputes & Proof** | Exportable cryptographic evidence bundles | Court-ready proof — math, not trust |

---

## What AION Blocks

| Attack | AION Response |
|--------|---------------|
| Replay a settled payment | `ALREADY_SETTLED` |
| Spend over per-payment limit | `AMOUNT_LIMIT` |
| Spend over total budget (race-safe) | `BUDGET_EXHAUSTED` |
| Pay an unapproved payee | `PAYEE_NOT_ALLOWED` |
| Tamper with stored payment terms | `INVALID_SIGNATURE` |
| Tamper with receipt chain | `chain_intact: false` |
| Rogue sub-agent delegation | `AGENT_MISMATCH` |
| Unauthorized terminal command | `SCOPE_MISMATCH` |

---

## API Reference

AION ships with a hosted verification API and a local CLI.

| Endpoint | Method | Description |
|----------|--------|-------------|
| `GET /health` | GET | Service + database + redis status |
| `POST /issue` | POST | Issue a signed, one-time authority token |
| `POST /enforce` | POST | Consume a token (replay-protected) |
| `GET /verify/{jti}` | GET | Read-only verification of a mandate |
| `POST /revoke/{jti}` | POST | Revoke an authority (kill switch) |

- **Live API:** https://aion-protocol.onrender.com/docs
- **Local CLI:** `aion doctor`, `aion demo`, `aion anchor`

---

## Framework Integrations

Wire AION into your existing agent stack:

- **LangChain / LangGraph** — Tool-level enforcement guardrails
- **CrewAI** — Agent-level mandate and budget constraints
- **MCP** — Tool permission firewall for Model Context Protocol servers
- **Plain Python** — `issue()`, `enforce()`, `delegate()` primitives

See [INTEGRATION.md](./INTEGRATION.md) for full framework walkthroughs.

---

## Honest Status

- One maintainer, no funding, **no third-party security audit yet** — review [SECURITY.md](./SECURITY.md) and [THREAT_MODEL.md](./THREAT_MODEL.md) before production use with real funds.
- Tamper-evidence holds **only if you publish the chain root somewhere you do not control** (see `aion anchor`).

---

## Links

- **PyPI:** https://pypi.org/project/aion-core/
- **Live API:** https://aion-protocol.onrender.com (free tier — first request may take 30–60s to wake up)
- **API Docs:** https://aion-protocol.onrender.com/docs
- **Landing Page:** https://sourabh1845.github.io/aion-protocol
- **GitHub:** https://github.com/Sourabh1845/aion-protocol

---

Built by **Sourabh Ranjan Sahoo**
