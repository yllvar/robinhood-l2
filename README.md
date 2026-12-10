# Robinhood L2 Arbitrage Bot

Detects and simulates Uniswap V3-style swap cycles across tokenized stock
pools (TSLA, NVDA, AMZN, PLTR, NFLX, ...) paired with USDG/WETH on
Robinhood Chain (chain 4663).

Pipeline: **discovery → graph → simulator → arbitrage → execution → alerts**

| Package | Role |
|---|---|
| `discovery/` | V3 factory pool discovery, in-memory cache, `eth_getLogs` polling listener |
| `graph/` | Token adjacency graph, cycle search, route enumeration |
| `simulator/` | Uniswap V3 swap simulation (Decimal tick/price math, no floats) |
| `arbitrage/` | Cycle detection, gas/fee estimation, profit calculation, ranking |
| `execution/` | Transaction building/signing via SwapRouter (opt-in, `--execute`) |
| `alerts/` | Telegram + Discord alerts |
| `oracles/` | Arcus/Yahoo stock-price oracle; off-hours deviation logging |
| `contracts/` | `FlashSwapArbitrage.sol` — atomic flash-swap executor (Foundry) |

## Honest status

Markets are efficient when calm: typical pool-to-pool spreads (~0.03%) are
below pool fees, so opportunities are rare and appear mainly during
volatility. The bot is primarily a **monitor/alert tool** today; execution
is disabled unless `--execute` is passed. See `AGENTS.md` and `docs/` for
the full assessment, including known limitations of the simplified
(single-tick) simulator and unproven end-to-end contract execution.

Best-known route: `USDG→NVDA→USDG` across the 0.01% and 0.05% fee pools
(0.06% total fee). Deployed executor:
`0xAf51d835D5508863B23E1C23dfBa50f4692645e6` (see `contracts/DEPLOY.md`).

## Run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in RPC_URL / PRIVATE_KEY — never commit .env
python main.py         # interactive: event-driven, polling, or daily summary
python main.py --auto  # polling loop (VPS-friendly)
```

## Tests

```bash
python test_tick_math.py          # TickMath round-trip checks
forge test                        # Solidity unit tests (29)
forge test --match-contract ForkArbTest  # fork tests, needs ROBINHOOD_RPC
```

## Deployment

See `deploy/vps/README.md` for the systemd-based VPS setup (monitor-only).
