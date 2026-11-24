# AION Protocol

[![tests](https://github.com/Sourabh1845/aion-protocol/actions/workflows/ci.yml/badge.svg)](https://github.com/Sourabh1845/aion-protocol/actions/workflows/ci.yml)

**The trust layer for AI agents — identity, limits, and court-ready proof for every agent action.**

AI agents don't just chat anymore — they spend money, run code, delete files, and call other agents.
What they're missing is a bank-grade control layer. AION gives every agent:

- 🪪 **Identity** — a signed Intent Mandate (budget + payee allowlist + expiry) the agent cannot exceed
- 🚦 **Limits** — one-time, amount-and-payee-bound payment authorizations (replay-proof)
- 🧾 **Proof** — hash-chained receipts, externally anchorable, secrets auto-redacted
- ⚖️ **Disputes** — exportable, third-party-verifiable evidence bundles (math, not trust)

AION doesn't move money — rails like [x402](https://www.x402.org) do.
AION decides **whether a payment is allowed, and proves what happened.**

---

## Quickstart

```bash
pip install aion-core
aion doctor        # verify your install (5 seconds)
aion demo          # see the whole trust layer in 60 seconds
```

**Wire it into your agent:** [INTEGRATION.md](INTEGRATION.md) — LangChain, CrewAI,
MCP, or plain Python. Runnable starters: `aion example quickstart` (and
`langchain_agent`, `crewai_agent`).

> **Package name note:** AION ships as **`aion-core`** on PyPI (v2.1+).
> The older `aion-protocol` package (v2.0.0) predates the Payment Trust Rails
> and x402 adapter — use `aion-core` for the full trust layer.

---

## What AION Blocks

| Attack | AION response |
|---|---|
| Replay a settled payment | `ALREADY_SETTLED` |
| Spend over per-payment limit | `AMOUNT_LIMIT` |
| Spend over total budget (race-safe) | `BUDGET_EXHAUSTED` |
| Pay an unapproved payee | `PAYEE_NOT_ALLOWED` |
| Tamper with stored payment terms | `INVALID_SIGNATURE` |
| Tamper with the receipt chain | `chain_intact: false` |
| Rogue sub-agent | `AGENT_MISMATCH` |

---

## Honest status

- One maintainer, no funding, **no security audit yet** — see [SECURITY.md](SECURITY.md) and [THREAT_MODEL.md](THREAT_MODEL.md) before trusting this with real money.
- Tamper-evidence holds **only if you publish the chain root somewhere you don't control** (see `aion anchor`).

---

## Links

- **PyPI:** https://pypi.org/project/aion-core/
- **Live API:** https://aion-protocol.onrender.com (free tier — first request can take ~30-60s to wake up)
- **Landing Page:** https://sourabh1845.github.io/aion-protocol
- **API Documentation:** https://aion-protocol.onrender.com/docs

---

Built by Sourabh Ranjan Sahoo