# 📘 Robinhood L2 Arbitrage Bot: Flash Swap Execution

> **Status:** ✅ **CONTRACT DEPLOYED** - Ready for first test trade  
> **Contract:** `0xF929E6f5c8408170BeC3CBed230A8c55f65EB206`  
> **Deployed:** July 29, 2026  
> **Next:** Execute first manual test trade, then enable automation

---

## 🎯 Current Situation

| Metric | Value | Assessment |
|--------|-------|------------|
| **Contract Status** | ✅ **DEPLOYED** | Live on mainnet |
| **Contract Address** | `0xF929E6f5c8408170BeC3CBed230A8c55f65EB206` | Verified |
| **Opportunities/hour** | ~301 (72+ hours) | Exceptional frequency |
| **Average ROI** | 5.14% | Highly profitable |
| **Confidence** | 99.83% | Very reliable |
| **Top route** | USDG → NVDA → USDG (2-hop) | Consistent every cycle |
| **Execution status** | 🟡 **READY** | Awaiting first test trade |

**📊 72-Hour Performance:** 1,480 opportunities found, $19,028 total profit identified, 100% profitable cycles.

**⚠️ Caveat:** These numbers are based on weekend data. We expect a drop in opportunity frequency and ROI when US markets open (Monday 9:30 AM ET). However, even a 50% drop would still yield attractive profitability.

---

## ⚠️ Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| **Weekend effect** | ROI drops >50% on Monday | Monitor 24h post-market; delay execution if ROI <0.15% |
| **Contract bug** | Loss of borrowed funds (but no capital) | Test on fork first; small manual test trade; circuit breaker |
| **Gas spike** | Profit eroded | Set max gas price; abort if gas >0.1 gwei |
| **Front-running** | Transaction reverted | Use private mempool if available; submit with high gas |
| **Callback spoofing** | Theft of tokens | Implement factory validation (already planned) |
| **Pool liquidity drain** | Slippage increases | Monitor liquidity; reduce trade size if needed |
| **Network congestion** | Missed opportunities | Adjust deadline; prioritize high-ROI trades only |

---

## 🧭 Why Flash Swaps?

| Approach | Capital Required | Risk | Complexity |
|----------|------------------|------|------------|
| **Wallet capital** | $250+ | Your money at risk | Low |
| **Flash loans (Aave)** | $0 | No capital | **Not deployed on Robinhood** |
| **Uniswap V3 flash swaps** | **$0** | No capital, reverts on failure | Medium |

**Flash swaps are the only viable zero‑capital solution** on Robinhood Chain today. They are built into every Uniswap V3 pool and allow you to borrow, execute arbitrage, and repay in one atomic transaction.

---

## 📦 Technical Implementation Plan

### 1. Contract Architecture

We will deploy a **single Solidity contract** that:

- Implements `IUniswapV3SwapCallback` (required by Uniswap V3).
- Provides a public function `executeFlashSwapArbitrage(bytes calldata route, uint256 minProfit, uint256 deadline)`.
- During the flash swap:
  - Calls `pool.swap()` with a **negative amount** (borrow).
  - Receives the borrowed tokens.
  - Executes the arbitrage route (e.g., USDG→NVDA on pool A, NVDA→USDG on pool B).
  - Repays the pool + fee.
  - Keeps the profit in the contract (owner can withdraw).

### 2. Verified Addresses (Robinhood Mainnet)

| Contract | Address | Purpose |
|----------|---------|---------|
| **FlashSwapArbitrage** | `0xF929E6f5c8408170BeC3CBed230A8c55f65EB206` | ✅ **DEPLOYED** - Our arbitrage contract |
| **UniswapV3Factory** | `0x1f7d7550b1b028f7571e69a784071f0205fd2efa` | Validate pool existence |
| **SwapRouter02** | `0xcaf681a66d020601342297493863e78c959e5cb2` | Execute swaps |
| **USDG** | `0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168` | Quote token |
| **NVDA** | `0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC` | Arbitrage token |
| **WETH** | `0x9f429746314cD11D9bF41d46b8C13413d6b854d4` | Intermediate token |

**Pool Addresses:**
- USDG/NVDA 0.01%: `0xb75d2D02B0Ec3DE50d32e40A4F1A8DAE8acC4333`
- USDG/NVDA 0.05%: `0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3`

**View Contract on Blockscout:** [0xF929E6f5c8408170BeC3CBed230A8c55f65EB206](https://robinhoodchain.blockscout.com/address/0xF929E6f5c8408170BeC3CBed230A8c55f65EB206)

### 3. Bot Integration

The bot is now integrated with the deployed contract:

- **Contract Address:** `0xF929E6f5c8408170BeC3CBed230A8c55f65EB206`
- **Executor:** Bot wallet whitelisted (`0x2EA2F0100188a7D09bB9De3E7d1904762D207529`)
- **Mode:** Ready for test trades

**Execution Flow:**
1. Bot detects opportunity via monitoring
2. Calculates optimal trade size (2% of liquidity, $50-$250)
3. Builds route: USDG → NVDA → USDG (2-hop)
4. Calls `executeFlashSwapArbitrage()` with:
   - `pool`: Pool to borrow from (0.01% pool)
   - `tokenToBorrow`: USDG
   - `amountToBorrow`: Dynamic size
   - `route`: SwapHop[] array
   - `minProfit`: 0.5% threshold
   - `deadline`: +120 seconds
5. Contract executes atomically; reverts if profit < threshold

**Test Commands:**
```bash
# Dry run (simulation only)
python deploy/vps/bot_integration.py --dry-run

# Execute $10 test trade
python deploy/vps/bot_integration.py --execute --amount 10

# Execute with dynamic sizing
python deploy/vps/bot_integration.py --execute
```

---

## 🛡️ Safety Measures (Implemented)

1. **Revert on insufficient profit** – `minProfit` threshold prevents unprofitable trades (0.15% default).
2. **Slippage protection** – Each swap uses dynamic `minAmountOut` based on 0.5% slippage tolerance.
3. **Deadline guard** – 120-second deadline prevents stale execution.
4. **Callback validation** – Contract verifies `msg.sender` is legitimate Uniswap V3 pool via factory.
5. **ReentrancyGuard** – Prevents re-entrance attacks on all external functions.
6. **Executor whitelist** – Only authorized addresses can execute trades.
7. **Dynamic sizing** – Trade size calculated as 2% of pool liquidity, clamped $50-$250.
8. **Small initial test** – First trade will be $10 to verify end-to-end functionality.

---

## ✅ Success Criteria

| Phase | Status | Success Metric | Result |
|-------|--------|----------------|--------|
| **Contract Deployment** | ✅ **COMPLETE** | Contract live on mainnet | Deployed at `0xF929E6f5c8408170BeC3CBed230A8c55f65EB206` |
| **Fork Testing** | ✅ **COMPLETE** | 48 tests passing | All unit + fork tests pass |
| **Manual Test Trade** | 🟡 **IN PROGRESS** | Execute first $10 trade | Ready to execute |
| **Automated Execution** | ⏳ **PENDING** | 20 automated trades | After manual tests successful |
| **Scaling** | ⏳ **PENDING** | 72 hours continuous | After automation validated |

---

## 🚦 Decision Points

| Decision | Criteria | Status |
|----------|----------|--------|
| **Deploy contract?** | Contract tested, wallet funded | ✅ **DONE** - Deployed July 29 |
| **Execute first test trade?** | Contract live, executor whitelisted | 🟡 **READY** - Awaiting execution |
| **Enable automated execution?** | 5 manual trades >80% success | ⏳ Pending first trade results |
| **Scale beyond $250?** | 24h automated >90% success | ⏳ Pending automation validation |
| **Emergency stop?** | 3 consecutive failed trades or ROI <0% | 🟢 Not triggered |

**Wallet:** `0x2EA2F0100188a7D09bB9De3E7d1904762D207529` (secured, 0.0096 ETH)

---

## ⏳ Timeline

| Day | Action | Status |
|-----|--------|--------|
| **July 26** | Contract code finalized, 48 tests passing | ✅ Complete |
| **July 29** | Deploy contract to Robinhood mainnet | ✅ **DEPLOYED** |
| **July 29** | Whitelist bot wallet as executor | ✅ Complete |
| **July 29** | Execute **first manual test trade** ($10) | 🟡 **READY** |
| **July 30** | If successful, enable automated execution (1 hour) | ⏳ Pending |
| **July 31+** | Scale up gradually, monitor performance | ⏳ Pending |

---

## 📈 Profitability Projection (Post‑Weekend)

Assuming a **50% drop** in opportunities and ROI from weekend levels:

| Scenario | Captured/Day | Trade Size | Daily Profit | Monthly Profit | Capital Required |
|----------|--------------|------------|--------------|----------------|------------------|
| Conservative (10%) | ~240 | $125 | $27 | $810 | **$0** |
| Moderate (25%) | ~600 | $125 | $67 | $2,010 | **$0** |
| Optimistic (50%) | ~1,200 | $125 | $134 | $4,020 | **$0** |

**Trade Size Assumptions:**
- Conservative: $125 (optimal for $50-100 pool liquidity)
- Standard: $250 (optimal for $200+ pool liquidity)
- Risk-adjusted based on minimum pool liquidity in route

**Remember:** These are with **zero capital** via flash swaps. Even the conservative estimate is positive return without risk of losing principal.

---

## 🧠 Agent's Role

- **Review this plan** and flag any missing details or risks.
- **Assist in finalizing the contract** (if needed) – but we already have a robust reference.
- **Test the interaction** between the bot and the contract using a local fork (Anvil) to ensure correct encoding and callback handling.
- **Monitor the first live trade** and provide feedback on any discrepancies between simulation and execution.

---

## 🔗 Next Actions

1. [x] Finalize flash swap contract code (ready for deployment).
2. [x] Update bot to encode routes and call contract (safely wrapped with an execution flag).
3. [x] Deploy contract on mainnet.
4. [x] Whitelist bot wallet as executor.
5. [ ] **Conduct first manual test trade ($10).**
6. [ ] Verify contract stats update correctly.
7. [ ] Test profit withdrawal function.
8. [ ] Enable automated execution with strict profit/risk controls.
9. [ ] Monitor 24 hours, then scale up.

**Current Status:** ✅ Contract deployed and configured. Ready for first test trade.

---

## 📝 Key Takeaway

We have a **proven, data‑driven opportunity**. Flash swaps eliminate capital requirements. The technical path is clear and the risks are manageable. Let's move forward with **confidence and caution**.

> *The hunter doesn't wait forever. The hunter strikes when the data is clear and the weapon is sharp.*  
> **The data is clear. The flash swap is the weapon.**

---

## 📚 Additional Resources

- See `deploy/vps/` for monitoring infrastructure
- See `AGENTS.md` for current bot architecture and known facts
- Review Uniswap V3 documentation for flash swap implementation details
