# 🐶 Longtail Watchdog — a Solana long-tail token monitoring agent

**Track:** AI Agents — Long Tail Hackathon (CoinGecko × Superteam, Dec 2026)
**Built:** 3–15 Dec 2026, from scratch, for this hackathon.

## The problem

Solana mints thousands of new tokens. A holder of long-tail tokens
(SOL ecosystem tokens, memecoins, oracle/DEX tokens) cannot watch them
all day — and when one moves 10% in an hour, they find out too late.
Existing alerts need a paid plan, an account, or a phone app.

## What it does

A rule-based monitoring agent you run on any computer:

1. **Sense** — pulls live market data for your watchlist from CoinGecko
   API in a single call (`GET /coins/markets`), plus what's trending
   (`GET /search/trending`).
2. **Verify** — checks every watched token's mint address actually
   exists on Solana via read-only JSON-RPC (`getAccountInfo`), and
   reports mint/freeze authority — a real holder-concentration-style
   safety signal, not a vibe.
3. **Decide** — deterministic, explainable rules (no black box, no
   paid LLM): alert if |24h change| ≥ 8%, or if a token moved ≥ 5%
   since the last run; note unusually active volume and prices
   sitting near their 24h high/low.
4. **Report** — writes a briefing (`report.md`) where **every number
   cites its source endpoint and timestamp**, and a static dashboard
   (`dashboard.html`) you open in any browser. Alerts append to
   `alerts.log` so nothing is lost.

On 3 Dec 2026 it caught a real market-wide drop in its very first run:
SOL −9.2%, JUP −10.0%, RAY −8.3%, PYTH −9.2% in 24h.

## Screenshots

From the 3 Dec 2026 run — the dashboard the agent writes every run
(`dashboard.html`) and the briefing (`report.md`).

**Dashboard — alerts and watchlist**

![Dashboard alerts and watchlist](screenshots/dashboard-alerts.png)

**Dashboard — Solana on-chain verification**

![Dashboard on-chain verification](screenshots/dashboard-onchain.png)

**Briefing (`report.md`)**

![Briefing report](screenshots/report-briefing.png)

## Run it (2 minutes, free, no account)

```bash
python3 watchdog.py --once        # one check, writes report + dashboard
python3 watchdog.py --once --no-trending   # skip the trending call (saves rate limit)
```

Requirements: **Python 3.10+ only. No pip install, no API key.**
It uses the CoinGecko **Keyless Public API** — no sign-up, no key,
no card. That tier is ~5 calls/min on a shared IP, so the agent makes
at most **2 calls per run** and sleeps 15s between them.

Optional — if you have a key, it unlocks more:

```bash
cp .env.example .env   # then fill in COINGECKO_API_KEY
```

- Demo key (free CoinGecko account): `COINGECKO_API_KEY_TYPE=demo`
- Hackathon Analyst key: `COINGECKO_API_KEY_TYPE=pro` (500k calls,
  500 RPM, onchain endpoints such as megafilter + token holder data)

Edit `watchlist.json` to change tokens, thresholds, or watched wallets.

## How CoinGecko API is used

| Call | What for |
|---|---|
| `GET /coins/markets?ids=...` | Price, 24h change, 24h volume, market cap, 24h high/low for the whole watchlist in **one** request |
| `GET /search/trending` | "Trending now" section of the briefing |
| `GET /coins/{id}` | Used during development to verify exact token ids and mint addresses (e.g. JUP's real id is `jupiter-exchange-solana`, not `jupiter`) |
| With Analyst key (planned) | Onchain endpoints: token price by mint, pool lists, holder data — to add a "new pool / holder concentration" check |

Every figure in the briefing is traceable to the endpoint that
returned it. No number is invented. Data by CoinGecko API.

## How Solana is used

- **Onchain data:** every watched token is a Solana token, verified by
  its mint address through Solana JSON-RPC `getAccountInfo`
  (decimals, mint authority, freeze authority).
- **Wallets:** a public wallet address can be watched read-only
  (`getBalance`). The default watchlist includes the builder's agent
  wallet. **No private key is held, nothing is signed, no funds move.**
- **Network:** `solana` is the only chain this agent watches.

## Project layout

```
watchdog.py       the agent (Python standard library only)
watchlist.json    tokens, alert thresholds, watched wallets
report.md         latest briefing (regenerated each run)
dashboard.html    latest static dashboard (regenerated each run)
state.json        last run's prices (for move-since-last-run alerts)
alerts.log        append-only alert history
.env.example      optional key configuration (never commit a real key)
```

## What it is not

- Not investment advice. It reports moves; it does not tell you to buy or sell.
- It does not trade, hold custody, or move funds.
- It does not need an LLM API key: the rules are deterministic so a
  judge can re-run it and get the same alerts from the same data.

## Attribution

Data by [CoinGecko API](https://www.coingecko.com/en/api).
Built for the Long Tail Hackathon (CoinGecko × Superteam Earn).
