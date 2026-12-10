# 🎯 Cross-DEX Arbitrage Strategy: Arcus vs Uniswap V3

## Overview

This strategy exploits price discrepancies between **Arcus** (Robinhood's 24/7 oracle) and **Uniswap V3** (on-chain DEX) for tokenized stocks.

## How It Works

### Market Hours (9:30 AM - 4:00 PM ET)
- ✅ Prices are aligned
- ✅ No arbitrage opportunity
- ⏸️ Bot monitors and waits

### After Hours / Weekends
- ✅ Arcus provides 24/7 pricing
- ✅ Uniswap prices drift
- ✅ Spreads widen to 0.5% - 5%
- 🚀 **Arbitrage opportunities appear!**

## Price Sources

| Platform | Type | Availability | Price Source |
|----------|------|--------------|--------------|
| **Arcus** | Oracle | 24/7 | Real-world stock prices |
| **Uniswap V3** | AMM | 24/7 | On-chain market price |

## Execution Strategy

### When Arcus Price > Uniswap Price (by > 0.5%)
```
1. Buy token on Uniswap (cheap)
2. Wait for price convergence OR
3. Sell when spread narrows
Profit: (Arcus - Uniswap) - fees
```

### When Arcus Price < Uniswap Price (by > 0.5%)
```
1. Sell token on Uniswap (expensive)
2. Buy back when spread narrows
Profit: (Uniswap - Arcus) - fees
```

## Target Tokens

| Symbol | Arcus Market | Deepest Uniswap Pool | Status |
|--------|-------------|---------------------|--------|
| **NVDA** | NVDA_USD | 0.05% ($145K) | ✅ Active |
| **AAPL** | AAPL_USD | 0.30% ($?K) | ⚠️ Check |
| **GME** | GME_USD | 1.00% ($320K) | ✅ Deep |
| **SPCX** | SPCX_USD | 0.30% ($263K) | ✅ Deep |

## Fee Structure

| Action | Fee |
|--------|-----|
| Uniswap swap | 0.05% - 1.00% (pool fee) |
| Gas cost | ~$0.05 per trade |
| **Total cost** | **0.05% - 1.05%** |

## Profit Threshold

**Minimum spread for profit:** 0.5% (after fees)

## Implementation Steps

### Step 1: Monitor Prices
- Query Arcus API every 30 seconds
- Query Uniswap V3 slot0 for current price
- Calculate spread percentage

### Step 2: Detect Opportunity
- If spread > 0.5%: Trigger alert
- If spread > 1.0%: Execute trade
- Consider market hours (better spreads after 4 PM ET)

### Step 3: Execute Trade
**Option A: Simple Swap (Capital Required)**
- Fund contract with $500 USDG
- Execute swap when spread > 0.5%
- Hold until convergence

**Option B: Flash Swap (No Capital)**
- Borrow USDG from deep pool
- Swap to stock token on cheap DEX
- Sell at Arcus price (if possible)
- Repay loan

### Step 4: Risk Management
- Max slippage: 0.5%
- Max trade size: 2% of pool depth
- Stop loss: -0.2%
- Take profit: 0.5%+

## Current Status

- **Markets:** OPEN (9:30 AM - 4:00 PM ET)
- **NVDA spread:** 0.01% (too tight)
- **AAPL spread:** 0.008% (too tight)
- **Next opportunity:** After 4:00 PM ET today

## Next Market Close

**Today:** July 29, 2026 at 4:00 PM ET
**Expected activity:** Spreads widen after market close

## Action Items

1. ✅ Implement Arcus price fetching
2. ✅ Implement Uniswap price fetching
3. ⏳ Monitor for spreads > 0.5%
4. ⏳ Execute first test trade after market close
5. ⏳ Scale up if profitable

## Success Metrics

| Metric | Target |
|--------|--------|
| Min spread detected | 0.5% |
| Success rate | > 70% |
| Avg profit per trade | 0.3% |
| Daily trades | 5-10 |

---

**This is the real opportunity! Wait for market close and monitor for spreads.**
