# AGENTS.md

## What this is

Robinhood L2 (chain 4663) arbitrage bot. Detects and simulates Uniswap V3-style swap cycles across stock token pools (TSLA, AMZN, PLTR, NFLX, AMD) paired with USDG and WETH.

## Current Status (Updated: 2026-07-29) - HONEST ASSESSMENT

| Component | Status | Details |
|-----------|--------|---------|
| **Monitoring** | ✅ Active | Bot running 24/7 on VPS (46.225.150.103) |
| **Data Collection** | ⚠️ **CORRECTED** | 72+ hours, BUT 1,480 opportunities were **false positives** |
| **Contract** | ✅ **DEPLOYED** | FlashSwapArbitrage @ `0xAf51d835D5508863B23E1C23dfBa50f4692645e6` |
| **Wallet** | ✅ **FUNDED** | 0.0096 ETH, new wallet secured |
| **Execution** | 🟡 **BLOCKED** | Contract works, but **no profitable opportunities found** |
| **Next Milestone** | 🎯 **REALISM** | Accept that arbitrage is rare, wait for volatility |

### Honest Assessment

**What We Learned:**
- ❌ POOL_001 (0.01%) has only **$0.46 USDG** - dead/stale prices
- ❌ The 1,480 "opportunities" at 5.14% ROI were **illusions** from stale data
- ❌ Real spread between POOL_005 (0.05%) and POOL_3000 (0.3%) is only **0.03%** - below 0.35% fees
- ❌ **Arcus does NOT have on-chain AMM pools** - it's a router, not a liquidity source
- ❌ Cross-DEX arbitrage with Arcus is **not possible**

**What Actually Works:**
- ✅ Infrastructure is solid (monitoring, gas optimization, contract)
- ✅ Real arbitrage requires **volatility** (earnings, news, market stress)
- ✅ Typical frequency: **5-20 trades/day** (not 301/hour)
- ✅ Requires **patience** - most of the time, no opportunities exist

**Current Reality:**
- Markets are efficient when calm
- Spreads widen during volatility (0.03% → 0.5%+)
- Need to scan all 42 tokens for real multi-tier liquidity
- Flash swaps work, but need real price discrepancies to profit

**Next Steps:**
1. Accept that opportunities are rare, not constant
2. Monitor continuously for volatility spikes
3. Execute when spreads actually exceed fees
4. Be patient - this is a waiting game, not a high-frequency gold mine

## Run

```bash
# Activate venv first
source .venv/bin/activate

# Install deps
pip install -r requirements.txt

# Run locally (interactive — prompts for event-driven vs polling mode)
python main.py

# Run test (no framework, just a script)
python test_tick_math.py

# Run on VPS with systemd (monitor-only)
# See deploy/vps/README.md for deployment guide
```

No linter, formatter, typecheck, or CI configured.

## VPS Deployment

The bot is deployed on a Hetzner VPS with systemd for 24/7 monitoring.

```bash
# View live logs
ssh root@46.225.150.103 "tail -f /var/log/robinhood-l2/bot.log"

# Check service status
ssh root@46.225.150.103 "systemctl status robinhood-l2"

# Generate analysis report
ssh root@46.225.150.103 "cd /opt/robinhood-l2 && python deploy/vps/analyze_logs.py /var/log/robinhood-l2/bot.log"
```

See `deploy/vps/README.md` for complete deployment guide.

## Architecture

Pipeline order: **discovery → graph → simulator → arbitrage → execution → alerts**

| Package | Role |
|---|---|
| `discovery/` | Pool discovery (factory scan), in-memory cache, WebSocket listener |
| `graph/` | Builds token adjacency graph from pool cache, finds cycles, enumerates routes |
| `simulator/` | Uniswap V3 swap simulation (tick math, price math, tick bitmap) |
| `arbitrage/` | Cycle detection, gas/fee estimation, profit calculation, opportunity ranking |
| `execution/` | Transaction building, signing, on-chain execution (currently disabled in main) |
| `alerts/` | Telegram + Discord alerting |

Entry point: `main.py:main()`. Legacy scanner: `main_old.py` (standalone, not imported).

## Architecture

Pipeline order: **discovery → graph → simulator → arbitrage → execution → alerts**

| Package | Role |
|---|---|
| `discovery/` | Pool discovery (factory scan), in-memory cache, WebSocket listener |
| `graph/` | Builds token adjacency graph from pool cache, finds cycles, enumerates routes |
| `simulator/` | Uniswap V3 swap simulation (tick math, price math, tick bitmap) |
| `arbitrage/` | Cycle detection, gas/fee estimation, profit calculation, opportunity ranking |
| `execution/` | Transaction building, signing, on-chain execution (currently disabled in main) |
| `alerts/` | Telegram + Discord alerting |

Entry point: `main.py:main()`. Legacy scanner: `main_old.py` (standalone, not imported).

## Key facts

- **Decimal precision matters.** `simulator/tick_math.py` sets `getcontext().prec = 200`; `swap_simulator.py` uses 78. All price math uses `Decimal`, not floats. Do not replace with float arithmetic.
- **Pool fee tiers** are raw integers (e.g. `3000` = 0.3%). Divide by `1_000_000` for fraction.
- **Stock token addresses** are resolved at runtime from Blockscout API (`robinhoodchain.blockscout.com`), not hardcoded.
- **`.env`** holds `PRIVATE_KEY` and `RPC_URL`. Never commit changes to this file.
- **Execution is disabled by default.** The `_execute_opportunity` call in `main.py:240` is commented out.
- **Constants in `main.py`** control behavior: `MIN_PROFIT`, `MAX_HOPS`, `MIN_LIQUIDITY`, `INITIAL_TRADE_AMOUNT`, `DISABLE_GAS_SLIPPAGE`.
- **Best route is pool arbitrage** (not triangular): USDG→NVDA→USDG using 2 different fee-tier pools of the same pair. Hop 1: buy NVDA on fee-0.01% USDG/NVDA pool (`0xb75d2D02B0Ec3DE50d32e40A4F1A8DAE8acC4333`). Hop 2: sell NVDA back on fee-0.05% USDG/NVDA pool (`0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3`). Total fee: 0.06%.
- **$0.73 net profit is AFTER gas.** Gross: $0.79, Gas: $0.056, Net: $0.73 on $250 capital. ROI: 0.29% per trade.
- **Gas is ultra-cheap**: Robinhood Chain gas = 0.0641 gwei (not 0.5). 3-hop swap ~400K gas = ~$0.056.
- **Optimal trade size: $125-$250.** Below $50 gas dominates; above $500 price impact kills profit. Sweet spot: $125 (0.23% net) to $250 (0.29% net).
- **Dynamic sizing implemented**: Routes sized per bottleneck pool liquidity (2% of min pool liquidity, clamped $50-$250).
- **SwapRouter on Robinhood Chain**: `0xE592427A0AEce92De3Edee1F18E0157C05861564` (verified on Blockscout).
- **42 stock tokens** with verified on-chain addresses; WETH as quote token
- **Arcus oracle** provides 24/7 prices; Yahoo Finance fallback
- **Deepstate does NOT exist** — removed. **SushiSwap has no active factory**. **Aave is NOT on Robinhood Chain**
- **DexRouter** (`0xE58b3089dF6667fBf99b75595a1671BaF6797D6d`): Routes through Uniswap V3
- **Arcus spot is NOT RFQ-only** — acts as router sourcing from on-chain AMM + RFQ network
- **Robinhood Testnet has NO Uniswap deployment** — confirmed via hummingbot PR: "robinhoodchain-testnet is correctly absent from uniswap.config.ts since there's no Uniswap deployment there". Testnet Chain ID: 46630, RPC: `https://rpc.testnet.chain.robinhood.com`, Explorer: `https://explorer.testnet.chain.robinhood.com`, Faucet: `https://faucet.testnet.chain.robinhood.com`
- **Testnet tokens exist** but no DEX to trade on: Paxos USDG `0x0d0710E6aA1c9F2d5e04C3e2fd31cBA14131030c`, mock tokens, stock tokens — all found on explorer but no Uniswap pools
