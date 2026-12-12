#!/usr/bin/env python3
"""
Longtail Watchdog — Solana long-tail token monitoring agent.
长尾看门狗：盯住一篮子 Solana 代币，发现异动就写一份带数据来源的简报。

Free-only design (全免费设计):
- CoinGecko Keyless Public API: no key, no sign-up, no card.
  https://api.coingecko.com/api/v3  (~5 calls/min shared IP, so this
  agent makes at most 2 calls per run and sleeps 15s between them.)
- If COINGECKO_API_KEY is set (Demo key = free, or the hackathon
  Analyst key), it is sent as x-cg-demo-api-key / x-cg-pro-api-key
  and unlocks higher limits + onchain endpoints.
- Solana JSON-RPC public endpoint: read-only checks only
  (getAccountInfo to verify a mint exists, getBalance for a watched
  wallet). No private key, no signing, no funds move, ever.
- Python standard library only. No pip install, no paid LLM:
  the "agent" is a deterministic sense -> decide -> report loop,
  so every alert is explainable and every number is traceable.

Usage:
    python3 watchdog.py [--once] [--no-trending]
    --once        run a single check and exit (default: single run)
    --no-trending skip the /search/trending call (saves rate limit)

Outputs (in this folder):
    state.json     last run's prices, so the next run can spot moves
    report.md      human-readable briefing with sources + timestamps
    dashboard.html static dashboard (open in any browser, no server)
    alerts.log     append-only alert history
"""
import json
import os
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
WATCHLIST = os.path.join(BASE, "watchlist.json")
STATE_FILE = os.path.join(BASE, "state.json")
REPORT_FILE = os.path.join(BASE, "report.md")
DASHBOARD_FILE = os.path.join(BASE, "dashboard.html")
ALERTS_LOG = os.path.join(BASE, "alerts.log")

CG_BASE = "https://api.coingecko.com/api/v3"
CG_KEY = os.environ.get("COINGECKO_API_KEY", "").strip()
# Pro keys (hackathon Analyst key) go to pro-api; demo keys stay on api.
CG_HOST = "https://pro-api.coingecko.com/api/v3" if os.environ.get(
    "COINGECKO_API_KEY_TYPE", "demo") == "pro" else CG_BASE
SOLANA_RPC = os.environ.get("SOLANA_RPC_URL",
                            "https://api.mainnet-beta.solana.com")

# --- alert thresholds (all visible, all tunable in watchlist.json) ---
DEFAULTS = {
    "alert_24h_change_pct": 8.0,   # |24h change| >= 8% -> ALERT
    "alert_move_since_last_run_pct": 5.0,  # move vs last run >= 5% -> ALERT
    "active_volume_mcap_ratio": 0.5,      # 24h vol / mcap > 0.5 -> "unusually active"
    "near_high_low_pct": 2.0,      # within 2% of 24h high/low -> NOTE
}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def cg_get(path):
    """One CoinGecko GET with key header if a key is configured."""
    url = CG_HOST + path
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    if CG_KEY:
        header = ("x-cg-pro-api-key" if "pro-api" in CG_HOST
                  else "x-cg-demo-api-key")
        req.add_header(header, CG_KEY)
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        print(f"[warn] CoinGecko {path} -> HTTP {e.code}: {body}", file=sys.stderr)
        return None
    except Exception as e:  # network error etc.
        print(f"[warn] CoinGecko {path} failed: {e}", file=sys.stderr)
        return None


def sol_rpc(method, params, attempts=3):
    """One Solana JSON-RPC call with retries (public endpoint is flaky).
    Returns result dict or None on any failure."""
    payload = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    ).encode()
    req = urllib.request.Request(
        SOLANA_RPC, data=payload,
        headers={"Content-Type": "application/json"})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if "error" in data:
                return {"_rpc_error": data["error"].get("message", "unknown")}
            return data.get("result")
        except Exception as e:
            if attempt < attempts - 1:
                time.sleep(2)
                continue
            print(f"[warn] Solana RPC {method} failed after {attempts} tries: {e}",
                  file=sys.stderr)
            return None


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except Exception as e:
        print(f"[warn] cannot read {path}: {e}", file=sys.stderr)
        return default


def main():
    use_trending = "--no-trending" not in sys.argv
    cfg = load_json(WATCHLIST, {})
    tokens = cfg.get("tokens", [])
    rules = {**DEFAULTS, **cfg.get("rules", {})}
    wallets = cfg.get("watch_wallets", [])
    if not tokens:
        print("watchlist.json has no tokens. Nothing to watch.")
        return 1

    ids = ",".join(t["coingecko_id"] for t in tokens)
    stamp = now_iso()

    # --- Call 1: market data for the whole watchlist in ONE request ---
    markets = cg_get(
        f"/coins/markets?vs_currency=usd&ids={ids}"
        f"&price_change_percentage=24h&order=market_cap_desc&per_page=100&page=1")
    if not markets:
        print("No market data returned (rate limit or network). "
              "Wait a minute and retry — nothing was written.")
        return 2
    by_id = {m["id"]: m for m in markets}

    # --- Call 2 (optional): what is trending right now ---
    trending = None
    if use_trending:
        time.sleep(15)  # respect the keyless ~5 calls/min shared pool
        trending = cg_get("/search/trending")

    prev_state = load_json(STATE_FILE, {})
    prev = prev_state.get("prices", {})
    # A baseline from days ago is not a "move since last run" signal:
    # comparing against it would fire stale alerts (e.g. first run after
    # a week away). Only compare when the last run is within 48h;
    # otherwise reset the baseline silently and say so once.
    prev_fresh = False
    prev_age_h = None
    try:
        prev_dt = datetime.fromisoformat(prev_state.get("updated", ""))
        prev_age_h = (datetime.now(timezone.utc) - prev_dt).total_seconds() / 3600
        prev_fresh = 0 <= prev_age_h <= 48
    except (ValueError, TypeError):
        prev_fresh = False
    alerts, notes, rows = [], [], []
    if prev and not prev_fresh:
        age = f"{prev_age_h:.0f}h" if prev_age_h is not None else "unknown age"
        notes.append(
            f"Baseline reset: previous run was {age} ago (>48h), so "
            "since-last-run alerts were skipped this run to avoid stale "
            "signals. 24h alerts still apply.")

    for t in tokens:
        m = by_id.get(t["coingecko_id"])
        if not m:
            notes.append(f"{t['symbol']}: CoinGecko returned no data this run.")
            continue
        price = m["current_price"]
        chg24 = m.get("price_change_percentage_24h") or 0.0
        vol = m.get("total_volume") or 0
        mcap = m.get("market_cap") or 0
        row = {"symbol": t["symbol"], "name": m["name"], "price": price,
               "chg24": chg24, "vol24": vol, "mcap": mcap,
               "high24": m.get("high_24h"), "low24": m.get("low_24h"),
               "last_updated": m.get("last_updated")}
        rows.append(row)

        if abs(chg24) >= rules["alert_24h_change_pct"]:
            alerts.append(
                f"{t['symbol']} 24h {chg24:+.1f}% (price ${price:,.6g}) "
                f"— exceeds ±{rules['alert_24h_change_pct']:.0f}% threshold.")
        if prev_fresh and t["coingecko_id"] in prev:
            last = prev[t["coingecko_id"]]
            if last:
                move = (price - last) / last * 100
                if abs(move) >= rules["alert_move_since_last_run_pct"]:
                    alerts.append(
                        f"{t['symbol']} moved {move:+.1f}% since last run "
                        f"(${last:,.6g} → ${price:,.6g}).")
        if mcap and vol / mcap > rules["active_volume_mcap_ratio"]:
            notes.append(
                f"{t['symbol']}: 24h volume ${vol:,.0f} is "
                f"{vol / mcap:.1f}x its market cap — unusually active.")
        # Near high/low only makes sense if the 24h range is meaningful;
        # stablecoins (range < 1%) would otherwise trigger both at once.
        range_pct = 0
        if m.get("high_24h") and m.get("low_24h") and m["low_24h"]:
            range_pct = (m["high_24h"] - m["low_24h"]) / m["low_24h"] * 100
        if range_pct >= 1.0 and m.get("high_24h") and price >= m["high_24h"] * (
                1 - rules["near_high_low_pct"] / 100):
            notes.append(f"{t['symbol']}: price is near its 24h high "
                         f"(${m['high_24h']:,.6g}).")
        if range_pct >= 1.0 and m.get("low_24h") and price <= m["low_24h"] * (
                1 + rules["near_high_low_pct"] / 100):
            notes.append(f"{t['symbol']}: price is near its 24h low "
                         f"(${m['low_24h']:,.6g}).")

    # --- Solana on-chain verification (read-only, no key, no signing) ---
    chain = {}
    for t in tokens:
        mint = t.get("mint")
        if not mint:
            continue
        info = sol_rpc("getAccountInfo",
                       [mint, {"encoding": "jsonParsed"}])
        if info is None:
            chain[t["symbol"]] = "RPC unreachable — not verified this run"
        elif isinstance(info, dict) and "_rpc_error" in info:
            chain[t["symbol"]] = f"not found on-chain ({info['_rpc_error']})"
        elif info and info.get("value"):
            parsed = info["value"]["data"]["parsed"]["info"]
            chain[t["symbol"]] = (
                f"mint verified on-chain, decimals={parsed['decimals']}, "
                f"mintAuthority={'set' if parsed.get('mintAuthority') else 'none (fixed supply)'}, "
                f"freezeAuthority={'set' if parsed.get('freezeAuthority') else 'none'}")
        else:
            chain[t["symbol"]] = "account empty — mint not found"
    wallet_status = []
    for w in wallets:
        bal = sol_rpc("getBalance", [w["address"]])
        if bal is None:
            wallet_status.append(f"{w['label']}: RPC unreachable this run")
        elif isinstance(bal, dict) and "_rpc_error" in bal:
            wallet_status.append(
                f"{w['label']}: no on-chain account yet (0 SOL, never funded) "
                f"— {bal['_rpc_error']}")
        else:
            wallet_status.append(
                f"{w['label']}: {bal.get('value', 0) / 1e9:.4f} SOL")

    # --- Save state for the next run ---
    new_state = {"updated": stamp, "prices": {}}
    for r in rows:
        for t in tokens:
            if t["symbol"] == r["symbol"]:
                new_state["prices"][t["coingecko_id"]] = r["price"]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(new_state, f, indent=2)

    with open(ALERTS_LOG, "a", encoding="utf-8") as f:
        for a in alerts:
            f.write(f"{stamp} ALERT {a}\n")

    # --- Report (every number cites its source) ---
    lines = [f"# Longtail Watchdog — briefing {stamp} (UTC)",
             "",
             "Data by CoinGecko API (`GET /coins/markets`, "
             "`GET /search/trending` where shown). "
             "On-chain checks via Solana JSON-RPC (read-only). "
             "Prices in USD. This report is not investment advice.",
             "",
             f"## Alerts ({len(alerts)})"]
    lines += [f"- 🔴 {a}" for a in alerts] or ["- None this run."]
    lines += ["", f"## Notes ({len(notes)})"]
    lines += [f"- {n}" for n in notes] or ["- None this run."]
    lines += ["", "## Watchlist"]
    lines.append("| Token | Price | 24h | 24h vol | Mkt cap | 24h high / low |")
    lines.append("|---|---|---|---|---|---|")
    for r in rows:
        lines.append(
            f"| {r['symbol']} ({r['name']}) | ${r['price']:,.6g} | "
            f"{r['chg24']:+.2f}% | ${r['vol24']:,.0f} | ${r['mcap']:,.0f} | "
            f"${r['high24']:,.6g} / ${r['low24']:,.6g} |")
    lines += ["", "## Solana on-chain verification (mint addresses)"]
    lines += [f"- {s}: {c}" for s, c in chain.items()] or ["- (none)"]
    lines += ["", "## Watched wallets (read-only, no keys held)"]
    lines += [f"- {w}" for w in wallet_status] or ["- (none)"]
    if trending and trending.get("coins"):
        lines += ["", "## Trending now (CoinGecko /search/trending)"]
        for c in trending["coins"][:5]:
            item = c.get("item", {})
            lines.append(f"- {item.get('name')} ({item.get('symbol')}) — "
                         f"market-cap rank {item.get('market_cap_rank')}")
    lines += ["", "---",
              "Rules: alert if |24h change| ≥ "
              f"{rules['alert_24h_change_pct']:.0f}%, or move since last run ≥ "
              f"{rules['alert_move_since_last_run_pct']:.0f}%. "
              "Thresholds are in watchlist.json."]
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # --- Static dashboard ---
    rows_html = "".join(
        f"<tr><td><b>{r['symbol']}</b><br><span class=muted>{r['name']}</span></td>"
        f"<td>${r['price']:,.6g}</td>"
        f"<td class=\"{'up' if r['chg24'] >= 0 else 'down'}\">{r['chg24']:+.2f}%</td>"
        f"<td>${r['vol24']:,.0f}</td><td>${r['mcap']:,.0f}</td></tr>"
        for r in rows)
    alerts_html = "".join(f"<li>🔴 {a}</li>" for a in alerts) or "<li>None this run.</li>"
    notes_html = "".join(f"<li>{n}</li>" for n in notes) or "<li>None this run.</li>"
    chain_html = "".join(f"<li><b>{s}</b>: {c}</li>" for s, c in chain.items())
    wallet_html = "".join(f"<li>{w}</li>" for w in wallet_status)
    html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Longtail Watchdog — Solana token monitor</title>
<style>body{{font-family:system-ui,sans-serif;max-width:820px;margin:32px auto;padding:0 16px;color:#1a1a1a}}
.muted{{color:#666;font-size:.85em}}.up{{color:#0a7d2c;font-weight:700}}.down{{color:#c1121f;font-weight:700}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #ddd;padding:8px 6px;text-align:left}}
h1{{font-size:1.4em}}footer{{color:#666;font-size:.85em;margin-top:24px}}</style></head><body>
<h1>🐶 Longtail Watchdog — Solana long-tail monitor</h1>
<p class="muted">Updated {stamp} (UTC) · Data by CoinGecko API · On-chain checks via Solana RPC (read-only)</p>
<h2>Alerts ({len(alerts)})</h2><ul>{alerts_html}</ul>
<h2>Notes</h2><ul>{notes_html}</ul>
<h2>Watchlist</h2>
<table><tr><th>Token</th><th>Price (USD)</th><th>24h</th><th>24h volume</th><th>Market cap</th></tr>
{rows_html}</table>
<h2>Solana on-chain verification</h2><ul>{chain_html}</ul>
<h2>Watched wallets (read-only)</h2><ul>{wallet_html}</ul>
<footer>Rule-based agent: alert if |24h change| ≥ {rules['alert_24h_change_pct']:.0f}% or move since last run ≥ {rules['alert_move_since_last_run_pct']:.0f}%. Not investment advice. Generated by watchdog.py — run it again to refresh.</footer>
</body></html>"""
    with open(DASHBOARD_FILE, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"Done. {len(rows)} tokens, {len(alerts)} alerts, {len(notes)} notes.")
    print(f"Report: {REPORT_FILE}\nDashboard: {DASHBOARD_FILE}")
    for a in alerts:
        print("ALERT:", a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
