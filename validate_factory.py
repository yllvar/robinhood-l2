#!/usr/bin/env python3
"""Factory scan - query specific known tokens for multi-fee-tier pools."""
from web3 import Web3
from collections import defaultdict
from dotenv import load_dotenv
import os
load_dotenv()

w3 = Web3(Web3.HTTPProvider(os.getenv('RPC_URL')))
print(f"Connected: {w3.is_connected()}, Chain: {w3.eth.chain_id}")

V3_FACTORY = "0x1f7d7550B1b028f7571E69A784071F0205FD2EfA"
FACTORY_ABI = [
    {"inputs":[{"name":"tokenA","type":"address"},{"name":"tokenB","type":"address"},{"name":"fee","type":"uint24"}],"name":"getPool","outputs":[{"name":"pool","type":"address"}],"stateMutability":"view","type":"function"},
]
POOL_ABI = [
    {"inputs":[],"name":"liquidity","outputs":[{"name":"","type":"uint128"}],"stateMutability":"view","type":"function"},
]

factory = w3.eth.contract(address=w3.to_checksum_address(V3_FACTORY), abi=FACTORY_ABI)

# All known tokens
tokens = {
    "USDG": "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168",
    "WETH": "0x0Bd7D308f8E1639FAb988df18A8011f41EAcAD73",
    "NVDA": "0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC",
    "GME": "0x1b0E319c6A659F002271B69dB8A7df2F911c153E",
    "SPCX": "0x4a0E65A3EcceC6dBe60AE065F2e7bb85Fae35eEa",
    "TSLA": "0x322F0929c4625eD5bAd873c95208D54E1c003b2d",
    "AAPL": "0xaF3D76f1834A1d425780943C99Ea8A608f8a93f9",
    "AMZN": "0x12f190a9F9d7D37a250758b26824B97CE941bF54",
    "META": "0xc0D6457C16Cc70d6790Dd43521C899C87ce02f35",
    "COIN": "0x6330D8C3178a418788dF01a47479c0ce7CCF450b",
    "PLTR": "0x894E1EC2D74FFE5AEF8Dc8A9e84686acCB964F2A",
    "AMD": "0x86923f96303D656E4aa86D9d42D1e57ad2023fdC",
    "NFLX": "0xE0444EF8BF4eD74f74FD73686e2ddF4C1c5591E8",
    "INTC": "0xc72b96e0E48ecd4DC75E1e45396e26300BC39681",
    "AVGO": "0x156E175DD063a8cE274C50654eF40e0032b3fbcF",
    "SPY": "0x117cc2133c37B721F49dE2A7a74833232B3B4C0C",
    "QQQ": "0xD5f3879160bc7c32ebb4dC785F8a4F505888de68",
    "BABA": "0xad25Ac6C84D497db898fa1E8387bf6Af3532a1c4",
    "LLY": "0x8005d266423c7ea827372c9c864491e5786600ea",
    "DELL": "0x941AE714EC6D8130c7B75d67160Ca08f1e7d11Dd",
    "CRWV": "0x5f10A1C971B69e47e059e1dC91901B59b3fB49C3",
    "RKLB": "0x3b14C39E89D60D627b42a1A4CA45b5bb45Fc12e2",
    "MSTR": "0xec262a75e413fAfD0dF80480274532C79D42da09",
    "SLV": "0x411eFb0E7f985935DAec3D4C3ebaEa0d0AD7D89f",
    "USO": "0xa30FA36Db767ad9eD3f7a60fC79526fB4d56D344",
}

fees = [100, 500, 3000, 10000]
fee_names = {100: "0.01%", 500: "0.05%", 3000: "0.30%", 10000: "1.00%"}

print(f"Checking {len(tokens)} tokens against {len(fees)} fee tiers...\n")

results = {}
for sym_a, addr_a in tokens.items():
    for sym_b, addr_b in tokens.items():
        if addr_a >= addr_b:
            continue
        pair_pools = []
        for fee in fees:
            pool = factory.functions.getPool(
                w3.to_checksum_address(addr_a),
                w3.to_checksum_address(addr_b),
                fee
            ).call()
            if pool != "0x0000000000000000000000000000000000000000":
                try:
                    pool_contract = w3.eth.contract(address=w3.to_checksum_address(pool), abi=POOL_ABI)
                    liq = pool_contract.functions.liquidity().call()
                    pair_pools.append({"fee": fee, "pool": pool, "liquidity": liq, "fee_pct": fee/10000})
                except:
                    pair_pools.append({"fee": fee, "pool": pool, "liquidity": -1, "fee_pct": fee/10000})

        if len(pair_pools) >= 2:
            results[f"{sym_a}/{sym_b}"] = pair_pools

print(f"Pairs with 2+ fee-tier pools: {len(results)}\n")
for pair_name, pools in sorted(results.items(), key=lambda x: -len(x[1])):
    fee_strs = []
    for p in pools:
        liq_str = f"Liq={p['liquidity']:,}" if p['liquidity'] > 0 else "empty"
        fee_strs.append(f"{p['fee_pct']:.2f}%({liq_str})")
    print(f"  {pair_name}: {len(pools)} pools — {', '.join(fee_strs)}")
