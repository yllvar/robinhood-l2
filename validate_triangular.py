#!/usr/bin/env python3
"""
Simulate triangular arbitrage: USDG → WETH → NVDA → USDG
All prices expressed as USDG per token.
"""
import os
from web3 import Web3
from decimal import Decimal, getcontext
from dotenv import load_dotenv
load_dotenv()

getcontext().prec = 78

ROBINHOOD_RPC = os.getenv('ROBINHOOD_RPC') or os.getenv('RPC_URL')
w3 = Web3(Web3.HTTPProvider(ROBINHOOD_RPC))

USDG_ADDR = "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168"
WETH_ADDR = "0x0Bd7D308f8E1639FAb988df18A8011f41EAcAD73"
NVDA_ADDR = "0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC"

POOL_ABI = [
    {'inputs':[],'name':'slot0','outputs':[{'name':'sqrtPriceX96','type':'uint160'}],'stateMutability':'view','type':'function'},
    {'inputs':[],'name':'token0','outputs':[{'name':'','type':'address'}],'stateMutability':'view','type':'function'},
    {'inputs':[],'name':'token1','outputs':[{'name':'','type':'address'}],'stateMutability':'view','type':'function'},
]
ERC20_ABI = [{'inputs':[],'name':'decimals','outputs':[{'name':'','type':'uint8'}],'stateMutability':'view','type':'function'}]

def get_decimals(addr):
    return w3.eth.contract(address=w3.to_checksum_address(addr), abi=ERC20_ABI).functions.decimals().call()

DEC = {
    USDG_ADDR.lower(): get_decimals(USDG_ADDR),
    WETH_ADDR.lower(): get_decimals(WETH_ADDR),
    NVDA_ADDR.lower(): get_decimals(NVDA_ADDR),
}
print(f"Decimals: USDG={DEC[USDG_ADDR.lower()]}, WETH={DEC[WETH_ADDR.lower()]}, NVDA={DEC[NVDA_ADDR.lower()]}")

def get_token_price_in_usdg(pool_addr):
    """
    Get price of the non-USDG token in USDG terms.
    Returns: (usdg_per_token, token_symbol, fee_from_pool)
    """
    pool = w3.eth.contract(address=w3.to_checksum_address(pool_addr), abi=POOL_ABI)
    t0 = pool.functions.token0().call()
    t1 = pool.functions.token1().call()
    sqrt_price = pool.functions.slot0().call()
    price_raw = (Decimal(sqrt_price) / Decimal(2**96)) ** 2
    # price_raw = token1_raw / token0_raw

    dec0 = DEC.get(t0.lower(), 18)
    dec1 = DEC.get(t1.lower(), 18)

    # price_human = token1_per_token0 (in human units)
    price_human = price_raw * Decimal(10 ** (dec0 - dec1))

    # Identify which token is USDG
    if t0.lower() == USDG_ADDR.lower():
        # USDG is token0, other is token1
        # price_human = other_per_USDG
        # We want USDG per other = 1 / price_human
        usdg_per_token = float(Decimal(1) / price_human)
        token = t1
    elif t1.lower() == USDG_ADDR.lower():
        # USDG is token1, other is token0
        # price_human = USDG_per_other
        usdg_per_token = float(price_human)
        token = t0
    else:
        # Neither is USDG — for WETH/NVDA pools
        # Return raw cross-rate
        usdg_per_token = float(price_human)
        token = None  # Special case

    return usdg_per_token, token

# Pool addresses
pools = {
    'WETH_USDG_005': '0x69BfaF19C9f377BB306a89aEd9F6B07e2c1a8d9a',
    'WETH_USDG_030': '0xa9188730Fe85Be88ad499D7d52B099e800fB0334',
    'NVDA_USDG_005': '0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3',
    'NVDA_USDG_030': '0xb944cec30bd4175855215d767adc81f39e5f7e2b',
    'WETH_NVDA_005': '0x62AB521f71431f78ac374CdbadC6cda3c8916b6C',
    'WETH_NVDA_030': '0xC0Be1cb0f674D9737C72B2A63fC542361185b807',
}

print("\n--- Pool Prices ---")
pool_prices = {}
for name, addr in pools.items():
    try:
        pool = w3.eth.contract(address=w3.to_checksum_address(addr), abi=POOL_ABI)
        t0 = pool.functions.token0().call()
        t1 = pool.functions.token1().call()
        sqrt_price = pool.functions.slot0().call()
        price_raw = (Decimal(sqrt_price) / Decimal(2**96)) ** 2
        dec0 = DEC.get(t0.lower(), 18)
        dec1 = DEC.get(t1.lower(), 18)
        price_human = price_raw * Decimal(10 ** (dec0 - dec1))
        
        # Determine what this price represents
        if t0.lower() == USDG_ADDR.lower():
            # price_human = token1 per USDG
            usdg_per_token1 = float(Decimal(1) / price_human)
            print(f"  {name}: {t1[:8]}... = ${usdg_per_token1:.4f} USDG (token0=USDG)")
            pool_prices[name] = {'price': usdg_per_token1, 'token': t1, 'direction': 'usdg_per_token'}
        elif t1.lower() == USDG_ADDR.lower():
            # price_human = USDG per token0
            print(f"  {name}: {t0[:8]}... = ${float(price_human):.4f} USDG (token1=USDG)")
            pool_prices[name] = {'price': float(price_human), 'token': t0, 'direction': 'usdg_per_token'}
        else:
            # WETH/NVDA pool — no USDG
            # price_human = NVDA per WETH (if token0=WETH, token1=NVDA)
            if t0.lower() == WETH_ADDR.lower():
                nvda_per_weth = float(price_human)
                print(f"  {name}: WETH → NVDA = {nvda_per_weth:.6f} NVDA/WETH")
                pool_prices[name] = {'price': nvda_per_weth, 'direction': 'nvda_per_weth'}
            else:
                weth_per_nvda = float(price_human)
                print(f"  {name}: NVDA → WETH = {weth_per_nvda:.6f} WETH/NVDA")
                pool_prices[name] = {'price': weth_per_nvda, 'direction': 'weth_per_nvda'}
    except Exception as e:
        print(f"  {name}: ERROR - {e}")

# Now simulate triangular routes
# Route: USDG → WETH → NVDA → USDG
# Step 1: Buy WETH with USDG (use WETH/USDG pool)
# Step 2: Buy NVDA with WETH (use WETH/NVDA pool)
# Step 3: Sell NVDA for USDG (use NVDA/USDG pool)

print("\n--- Triangular Arbitrage Simulation ---")
print("Starting with 1000 USDG\n")

START_AMOUNT = 1000

# Get prices
weth_usdg_005 = pool_prices.get('WETH_USDG_005', {}).get('price', 0)  # USDG per WETH
weth_usdg_030 = pool_prices.get('WETH_USDG_030', {}).get('price', 0)
nvda_usdg_005 = pool_prices.get('NVDA_USDG_005', {}).get('price', 0)  # USDG per NVDA
nvda_usdg_030 = pool_prices.get('NVDA_USDG_030', {}).get('price', 0)
nvda_per_weth_005 = pool_prices.get('WETH_NVDA_005', {}).get('price', 0)  # NVDA per WETH
nvda_per_weth_030 = pool_prices.get('WETH_NVDA_030', {}).get('price', 0)

print(f"Prices:")
print(f"  WETH: ${weth_usdg_005:.2f} (0.05%) / ${weth_usdg_030:.2f} (0.30%)")
print(f"  NVDA: ${nvda_usdg_005:.2f} (0.05%) / ${nvda_usdg_030:.2f} (0.30%)")
print(f"  WETH→NVDA: {nvda_per_weth_005:.4f} (0.05%) / {nvda_per_weth_030:.4f} (0.30%)")

# Route 1: USDG → WETH → NVDA → USDG
routes = [
    # (name, weth_usdg_price, nvda_per_weth_price, nvda_usdg_price, total_fees_pct)
    ("USDG→WETH(0.05%)→NVDA(0.05%)→USDG(0.30%)", weth_usdg_005, nvda_per_weth_005, nvda_usdg_030, 0.05+0.05+0.30),
    ("USDG→WETH(0.05%)→NVDA(0.30%)→USDG(0.30%)", weth_usdg_005, nvda_per_weth_030, nvda_usdg_030, 0.05+0.30+0.30),
    ("USDG→WETH(0.30%)→NVDA(0.05%)→USDG(0.30%)", weth_usdg_030, nvda_per_weth_005, nvda_usdg_030, 0.30+0.05+0.30),
    ("USDG→WETH(0.30%)→NVDA(0.30%)→USDG(0.30%)", weth_usdg_030, nvda_per_weth_030, nvda_usdg_030, 0.30+0.30+0.30),
    # With different USDG exit
    ("USDG→WETH(0.05%)→NVDA(0.05%)→USDG(0.05%)", weth_usdg_005, nvda_per_weth_005, nvda_usdg_005, 0.05+0.05+0.05),
    ("USDG→WETH(0.05%)→NVDA(0.30%)→USDG(0.05%)", weth_usdg_005, nvda_per_weth_030, nvda_usdg_005, 0.05+0.30+0.05),
    ("USDG→WETH(0.30%)→NVDA(0.05%)→USDG(0.05%)", weth_usdg_030, nvda_per_weth_005, nvda_usdg_005, 0.30+0.05+0.05),
    ("USDG→WETH(0.30%)→NVDA(0.30%)→USDG(0.05%)", weth_usdg_030, nvda_per_weth_030, nvda_usdg_005, 0.30+0.30+0.05),
]

best_net = -999
best_name = None

for name, w_p, nv_per_w, nv_p, fees in routes:
    if w_p <= 0 or nv_per_w <= 0 or nv_p <= 0:
        continue
    
    # Step 1: USDG → WETH
    weth_amount = START_AMOUNT / w_p
    # Step 2: WETH → NVDA
    nvda_amount = weth_amount * nv_per_w
    # Step 3: NVDA → USDG
    final_usdg = nvda_amount * nv_p
    
    gross_pct = (final_usdg / START_AMOUNT - 1) * 100
    net_pct = gross_pct - fees
    
    marker = " *** PROFITABLE ***" if net_pct > 0 else ""
    print(f"\n  {name}")
    print(f"    {START_AMOUNT} USDG → {weth_amount:.6f} WETH → {nvda_amount:.6f} NVDA → {final_usdg:.2f} USDG")
    print(f"    Gross: {gross_pct:.4f}% | Fees: {fees:.2f}% | Net: {net_pct:.4f}%{marker}")
    
    if net_pct > best_net:
        best_net = net_pct
        best_name = name

print(f"\n{'='*60}")
print(f"Best route: {best_name}")
print(f"Best net profit: {best_net:.4f}%")
