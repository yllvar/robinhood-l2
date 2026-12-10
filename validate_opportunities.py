#!/usr/bin/env python3
"""
Comprehensive arbitrage opportunity scanner.
Checks: WETH/USDG spreads, triangular arb, all pools with 2+ fee tiers, Arcus deviations.
"""
import os
import sys
import json
import time
import requests
from web3 import Web3
from decimal import Decimal
from collections import defaultdict
from datetime import datetime

from dotenv import load_dotenv
load_dotenv()

ROBINHOOD_RPC = os.getenv('ROBINHOOD_RPC') or os.getenv('RPC_URL')
w3 = Web3(Web3.HTTPProvider(ROBINHOOD_RPC))
print(f"Connected: {w3.is_connected()}, Chain: {w3.eth.chain_id}")

USDG = Web3.to_checksum_address("0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168")
WETH = Web3.to_checksum_address("0x0Bd7D308f8E1639FAb988df18A8011f41EAcAD73")
V3_FACTORY = Web3.to_checksum_address("0x1f7d7550B1b028f7571E69A784071F0205FD2EfA")

POOL_ABI = [
    {'inputs':[],'name':'slot0','outputs':[
        {'name':'sqrtPriceX96','type':'uint160'},
        {'name':'tick','type':'int24'},
    ],'stateMutability':'view','type':'function'},
    {'inputs':[],'name':'token0','outputs':[{'name':'','type':'address'}],'stateMutability':'view','type':'function'},
    {'inputs':[],'name':'token1','outputs':[{'name':'','type':'address'}],'stateMutability':'view','type':'function'},
    {'inputs':[],'name':'fee','outputs':[{'name':'','type':'uint24'}],'stateMutability':'view','type':'function'},
    {'inputs':[],'name':'liquidity','outputs':[{'name':'','type':'uint128'}],'stateMutability':'view','type':'function'},
]

ERC20_ABI = [{'inputs':[{'name':'_owner','type':'address'}],'name':'balanceOf','outputs':[{'name':'balance','type':'uint256'}],'stateMutability':'view','type':'function'}]

FACTORY_ABI = [
    {'inputs':[
        {'name':'tokenA','type':'address'},
        {'name':'tokenB','type':'address'},
        {'name':'fee','type':'uint24'},
    ],'name':'getPool','outputs':[{'name':'pool','type':'address'}],'stateMutability':'view','type':'function'},
]

FACTORY_EVENT_ABI = [
    {'anonymous':False,'inputs':[
        {'indexed':True,'name':'token0','type':'address'},
        {'indexed':True,'name':'token1','type':'address'},
        {'indexed':True,'name':'fee','type':'uint24'},
        {'indexed':False,'name':'pool','type':'address'},
        {'indexed':False,'name':'tickSpacing','type':'int24'},
    ],'name':'PoolCreated','type':'event'},
]

def sqrt_price_to_price(sqrt_price_x96, token0_addr, token1_addr):
    """Convert sqrtPriceX96 to human-readable price (token1 per token0)"""
    price = (Decimal(sqrt_price_x96) / Decimal(2**96)) ** 2
    # Apply decimal adjustment if needed (both USDG and WETH are 18 decimals, no adjustment)
    return price

def get_pool_state(pool_addr):
    pool = w3.eth.contract(address=w3.to_checksum_address(pool_addr), abi=POOL_ABI)
    token0 = pool.functions.token0().call()
    token1 = pool.functions.token1().call()
    fee = pool.functions.fee().call()
    liquidity = pool.functions.liquidity().call()
    sqrtPriceX96, tick = pool.functions.slot0().call()
    return {
        'address': pool_addr,
        'token0': token0,
        'token1': token1,
        'fee': fee,
        'liquidity': liquidity,
        'sqrtPriceX96': sqrtPriceX96,
        'tick': tick,
    }

def get_price_usdg_per_token(pool_state):
    """Get price in USDG per token (the non-USDG token)"""
    sqrt_price = pool_state['sqrtPriceX96']
    price_raw = (Decimal(sqrt_price) / Decimal(2**96)) ** 2
    if pool_state['token0'].lower() == USDG.lower():
        # USDG (6 dec) is token0, NVDA/WETH (18 dec) is token1
        # price_raw = token1_raw/token0_raw
        # USDG per token1 = 10^12 / price_raw
        return float(Decimal(10**12) / price_raw)
    else:
        # token0 (18 dec) is non-USDG, token1 (6 dec) is USDG
        # price_raw = token1_raw/token0_raw
        # USDG per token0 = price_raw * 10^12
        return float(price_raw * Decimal(10**12))

def get_price(pool_addr):
    """Get price from a pool"""
    state = get_pool_state(pool_addr)
    return get_price_usdg_per_token(state), state


# ============================================================
# 1. WETH/USDG SPREADS
# ============================================================
print("\n" + "="*70)
print("1. WETH/USDG SPREADS ACROSS FEE TIERS")
print("="*70)

# Known WETH/USDG pools (from previous discovery)
WETH_USDG_POOLS = {
    '0.01%': '0x52e65B17fB6E5BA00Ed806f37Afcd2DaA50271Ca',
    '0.05%': '0x69BfaF19C9f377BB306a89aEd9F6B07e2c1a8d9a',
    '0.30%': '0xa9188730Fe85Be88ad499D7d52B099e800fB0334',
    '1.00%': '0x5f009E071F07e92B6C624e83F52F17bBDa34680D',
}

weth_prices = {}
for tier, addr in WETH_USDG_POOLS.items():
    try:
        price, state = get_price(addr)
        usdg_balance = w3.eth.contract(address=USDG, abi=ERC20_ABI).functions.balanceOf(
            w3.to_checksum_address(addr)).call() / 1e6
        weth_balance = w3.eth.contract(address=WETH, abi=ERC20_ABI).functions.balanceOf(
            w3.to_checksum_address(addr)).call() / 1e18
        weth_prices[tier] = {'price': price, 'state': state, 'usdg': usdg_balance, 'weth': weth_balance}
        print(f"  {tier}: ${price:.4f} USDG/WETH | Liq: {state['liquidity']:,} | WETH: {weth_balance:.2f} | USDG: ${usdg_balance:,.0f}")
    except Exception as e:
        print(f"  {tier}: ERROR - {e}")

# Compute spreads
tiers = sorted(weth_prices.keys(), key=lambda x: float(x.strip('%')))
if len(tiers) >= 2:
    print(f"\n  Spread analysis:")
    for i in range(len(tiers)):
        for j in range(i+1, len(tiers)):
            t1, t2 = tiers[i], tiers[j]
            p1, p2 = weth_prices[t1]['price'], weth_prices[t2]['price']
            if p1 > 0 and p2 > 0:
                spread = abs(p1 - p2) / min(p1, p2) * 100
                print(f"    {t1} vs {t2}: {spread:.4f}% (${p1:.4f} vs ${p2:.4f})")
else:
    print("  Not enough pools with liquidity to compute spread")


# ============================================================
# 2. TRIANGULAR ARBITRAGE CHECK
# ============================================================
print("\n" + "="*70)
print("2. TRIANGULAR ARBITRAGE: USDG → WETH → NVDA → USDG")
print("="*70)

NVDA_POOLS = {
    '0.05%': '0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3',
    '0.30%': '0xb944cec30bd4175855215d767adc81f39e5f7e2b',
}

# Get NVDA prices
nvda_prices = {}
for tier, addr in NVDA_POOLS.items():
    try:
        price, state = get_price(addr)
        nvda_prices[tier] = {'price': price, 'state': state}
        print(f"  NVDA {tier}: ${price:.4f} USDG/NVDA | Liq: {state['liquidity']:,}")
    except Exception as e:
        print(f"  NVDA {tier}: ERROR - {e}")

# Get WETH/USDG prices (use 0.05% as primary, 0.30% as secondary)
print(f"\n  WETH/USDG prices:")
for tier in ['0.05%', '0.30%']:
    if tier in weth_prices:
        print(f"    {tier}: ${weth_prices[tier]['price']:.4f}")

# Triangular route simulation:
# Route 1: USDG → WETH (0.05%) → NVDA (need WETH/NVDA pool) → USDG
# Route 2: USDG → NVDA (0.05%) → WETH (need NVDA/WETH pool) → USDG
# For triangular, we need WETH/NVDA pools. Let's check if they exist.

print(f"\n  Checking for WETH/NVDA pools...")
WETH_NVDA_ADDRESSES = [
    "0x0Bd7D308f8E1639FAb988df18A8011f41EAcAD73",  # WETH
    "0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC",  # NVDA
]

factory = w3.eth.contract(address=V3_FACTORY, abi=FACTORY_ABI)
weth_nvda_pools = []
for fee in [100, 500, 3000, 10000]:
    pool_addr = factory.functions.getPool(
        w3.to_checksum_address(WETH_NVDA_ADDRESSES[0]),
        w3.to_checksum_address(WETH_NVDA_ADDRESSES[1]),
        fee
    ).call()
    if pool_addr != "0x0000000000000000000000000000000000000000":
        state = get_pool_state(pool_addr)
        print(f"    WETH/NVDA {fee/10000:.2f}%: {pool_addr} | Liq: {state['liquidity']:,}")
        if state['liquidity'] > 0:
            weth_nvda_pools.append({'fee': fee, 'state': state, 'fee_pct': fee/10000})
    else:
        print(f"    WETH/NVDA {fee/10000:.2f}%: no pool")

if not weth_nvda_pools:
    print("  No WETH/NVDA pools with liquidity found — triangular arb via WETH not possible")


# ============================================================
# 3. ALL POOLS WITH 2+ FEE TIERS (factory scan)
# ============================================================
print("\n" + "="*70)
print("3. ALL TOKEN PAIRS WITH 2+ FEE-TIER POOLS")
print("="*70)

print("  Scanning factory events for PoolCreated... (this may take a moment)")

# Get all PoolCreated events from factory
factory_contract = w3.eth.contract(address=V3_FACTORY, abi=FACTORY_EVENT_ABI)

# Try to get events from a reasonable block range
try:
    latest_block = w3.eth.block_number
    # Scan last 500K blocks (~1 week on fast chain)
    from_block = max(0, latest_block - 500_000)
    print(f"  Scanning blocks {from_block} to {latest_block}...")

    events = factory_contract.events.PoolCreated.get_logs(
        from_block=from_block,
        to_block=latest_block
    )
    print(f"  Found {len(events)} PoolCreated events")

    # Group by token pair (sorted tuple)
    pair_pools = defaultdict(list)
    for evt in events:
        t0 = evt['args']['token0'].lower()
        t1 = evt['args']['token1'].lower()
        fee = evt['args']['fee']
        pool = evt['args']['pool']
        pair = tuple(sorted([t0, t1]))
        pair_pools[pair].append({'fee': fee, 'pool': pool})

    # Filter for pairs with 2+ fee tiers
    multi_fee_pairs = {k: v for k, v in pair_pools.items() if len(v) >= 2}

    print(f"\n  Pairs with 2+ fee tiers: {len(multi_fee_pairs)}")
    for pair, pools in sorted(multi_fee_pairs.items(), key=lambda x: -len(x[1])):
        fees = [f"{p['fee']/10000:.2f}%" for p in pools]
        # Try to identify tokens
        t0_short = pair[0][:10] + "..."
        t1_short = pair[1][:10] + "..."
        print(f"    {t0_short} / {t1_short}: {len(pools)} pools ({', '.join(fees)})")

        # Check liquidity for each
        for p in pools:
            try:
                state = get_pool_state(p['pool'])
                usdg_bal = 0
                if USDG.lower() in (state['token0'].lower(), state['token1'].lower()):
                    usdg_bal = w3.eth.contract(address=USDG, abi=ERC20_ABI).functions.balanceOf(
                        w3.to_checksum_address(p['pool'])).call() / 1e6
                print(f"      {p['fee']/10000:.2f}%: Liq={state['liquidity']:,} USDG=${usdg_bal:,.0f}")
            except:
                pass

except Exception as e:
    print(f"  Error scanning events: {e}")
    print("  Falling back to known pairs...")


# ============================================================
# 4. ARCUS PRICE DEVIATION
# ============================================================
print("\n" + "="*70)
print("4. ARCUS vs UNISWAP PRICE DEVIATION")
print("="*70)

# Check Arcus oracle
try:
    from oracles import StockPriceOracle
    oracle = StockPriceOracle()
    print("  StockPriceOracle loaded")

    # Get Arcus prices for a few tokens
    test_tokens = ['NVDA', 'GME', 'SPCX', 'TSLA', 'AAPL', 'AMZN']
    arcus_prices = oracle.get_arcus_prices_batch(test_tokens)
    for sym in test_tokens:
        p = arcus_prices.get(sym)
        if p:
            print(f"    {sym}: Arcus = ${p:.4f}")
        else:
            print(f"    {sym}: Arcus = N/A")

    # Compare with Uniswap prices for tokens with pools
    print(f"\n  Uniswap vs Arcus comparison:")
    known_tokens = {
        'NVDA': '0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC',
        'GME': '0x1b0E319c6A659F002271B69dB8A7df2F911c153E',
        'SPCX': '0x4a0E65A3EcceC6dBe60AE065F2e7bb85Fae35eEa',
    }
    UNI_POOLS = {
        'NVDA': {'0.05%': '0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3', '0.30%': '0xb944cec30bd4175855215d767adc81f39e5f7e2b'},
        'GME': {'0.05%': '0xE2b46c905E12Ab8E2f864e4821a4325884C1B126', '0.30%': '0x0A0675689C2Ad2a3aDe86539BCbD27B6c0764e9d'},
        'SPCX': {'0.05%': '0xc61284332117c3FB23A2A56cceFFD07F7aF60029', '0.30%': '0xEb07d9587eFD1778dFb9c385Ec43EF6d5F9fE401'},
    }

    for sym, pools in UNI_POOLS.items():
        try:
            arcus_price = arcus_prices.get(sym)
            if not arcus_price:
                continue
            for tier, addr in pools.items():
                uni_price, _ = get_price(addr)
                if uni_price > 0:
                    deviation = abs(uni_price - arcus_price) / arcus_price * 100
                    print(f"    {sym} {tier}: Uniswap=${uni_price:.4f} Arcus=${arcus_price:.4f} Deviation={deviation:.4f}%")
        except Exception as e:
            print(f"    {sym}: ERROR - {e}")

except Exception as e:
    print(f"  Oracle check failed: {e}")


# ============================================================
# SUMMARY
# ============================================================
print("\n" + "="*70)
print("SUMMARY")
print("="*70)
print("  1. WETH/USDG spreads: see above")
print("  2. Triangular arb: see WETH/NVDA pool check")
print("  3. Multi-fee pairs: see factory scan")
print("  4. Arcus deviations: see comparison")
print("  All checks complete.")
