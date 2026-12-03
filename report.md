# Longtail Watchdog — briefing 2026-12-03T09:49:54+00:00 (UTC)

Data by CoinGecko API (`GET /coins/markets`, `GET /search/trending` where shown). On-chain checks via Solana JSON-RPC (read-only). Prices in USD. This report is not investment advice.

## Alerts (4)
- 🔴 SOL 24h -9.0% (price $65.74) — exceeds ±8% threshold.
- 🔴 JUP 24h -9.7% (price $0.215277) — exceeds ±8% threshold.
- 🔴 RAY 24h -8.1% (price $1.24) — exceeds ±8% threshold.
- 🔴 PYTH 24h -9.1% (price $0.0449233) — exceeds ±8% threshold.

## Notes (5)
- SOL: price is near its 24h low ($66.22).
- JUP: price is near its 24h low ($0.217597).
- RAY: price is near its 24h low ($1.24).
- PYTH: price is near its 24h low ($0.0457527).
- BONK: price is near its 24h low ($2.04e-06).

## Watchlist
| Token | Price | 24h | 24h vol | Mkt cap | 24h high / low |
|---|---|---|---|---|---|
| SOL (Solana) | $65.74 | -9.05% | $4,319,612,815 | $38,955,842,862 | $72.76 / $66.22 |
| JUP (Jupiter) | $0.215277 | -9.72% | $41,226,659 | $713,833,572 | $0.243523 / $0.217597 |
| RAY (Raydium) | $1.24 | -8.06% | $20,551,757 | $334,461,122 | $1.39 / $1.24 |
| PYTH (Pyth Network) | $0.0449233 | -9.15% | $16,613,434 | $353,621,763 | $0.050068 / $0.0457527 |
| BONK (Bonk) | $2.03e-06 | -6.31% | $23,353,808 | $178,157,839 | $2.2e-06 / $2.04e-06 |
| USDC (USDC) | $0.999026 | -0.06% | $15,880,055,561 | $68,398,260,668 | $0.999617 / $0.999041 |

## Solana on-chain verification (mint addresses)
- SOL: mint verified on-chain, decimals=9, mintAuthority=none (fixed supply), freezeAuthority=none
- JUP: mint verified on-chain, decimals=6, mintAuthority=none (fixed supply), freezeAuthority=none
- RAY: mint verified on-chain, decimals=6, mintAuthority=none (fixed supply), freezeAuthority=none
- PYTH: mint verified on-chain, decimals=6, mintAuthority=none (fixed supply), freezeAuthority=none
- BONK: mint verified on-chain, decimals=5, mintAuthority=none (fixed supply), freezeAuthority=none
- USDC: RPC unreachable — not verified this run

## Watched wallets (read-only, no keys held)
- Vale's agent wallet (make.fun payouts): 0.0000 SOL

---
Rules: alert if |24h change| ≥ 8%, or move since last run ≥ 5%. Thresholds are in watchlist.json.
