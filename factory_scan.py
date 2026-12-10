from web3 import Web3
import os
from dotenv import load_dotenv
load_dotenv()

w3 = Web3(Web3.HTTPProvider(os.getenv('RPC_URL')))
FACTORY_ABI = [{"inputs":[{"name":"tokenA","type":"address"},{"name":"tokenB","type":"address"},{"name":"fee","type":"uint24"}],"name":"getPool","outputs":[{"name":"pool","type":"address"}],"stateMutability":"view","type":"function"}]
POOL_ABI = [{"inputs":[],"name":"liquidity","outputs":[{"name":"","type":"uint128"}],"stateMutability":"view","type":"function"}]
factory = w3.eth.contract(address=w3.to_checksum_address("0x1f7d7550B1b028f7571E69A784071F0205FD2EfA"), abi=FACTORY_ABI)

base_tokens = {
    "USDG": "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168",
    "WETH": "0x0Bd7D308f8E1639FAb988df18A8011f41EAcAD73",
}
stock_tokens = {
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
    "SPY": "0x117cc2133c37B721F49dE2A7a74833232B3B4C0C",
    "QQQ": "0xD5f3879160bc7c32ebb4dC785F8a4F505888de68",
    "CRWV": "0x5f10A1C971B69e47e059e1dC91901B59b3fB49C3",
    "RKLB": "0x3b14C39E89D60D627b42a1A4CA45b5bb45Fc12e2",
    "MSTR": "0xec262a75e413fAfD0dF80480274532C79D42da09",
}

fees = [100, 500, 3000, 10000]
EMPTY = "0x0000000000000000000000000000000000000000"
results = []

# USDG vs all stocks
for sname, saddr in stock_tokens.items():
    found = []
    for fee in fees:
        pool = factory.functions.getPool(w3.to_checksum_address(base_tokens["USDG"]), w3.to_checksum_address(saddr), fee).call()
        if pool != EMPTY:
            pc = w3.eth.contract(address=w3.to_checksum_address(pool), abi=POOL_ABI)
            liq = pc.functions.liquidity().call()
            found.append((fee, liq, pool))
    if len(found) >= 2:
        results.append(("USDG", sname, found))

# WETH vs all stocks
for sname, saddr in stock_tokens.items():
    found = []
    for fee in fees:
        pool = factory.functions.getPool(w3.to_checksum_address(base_tokens["WETH"]), w3.to_checksum_address(saddr), fee).call()
        if pool != EMPTY:
            pc = w3.eth.contract(address=w3.to_checksum_address(pool), abi=POOL_ABI)
            liq = pc.functions.liquidity().call()
            found.append((fee, liq, pool))
    if len(found) >= 2:
        results.append(("WETH", sname, found))

# USDG vs WETH
found = []
for fee in fees:
    pool = factory.functions.getPool(w3.to_checksum_address(base_tokens["USDG"]), w3.to_checksum_address(base_tokens["WETH"]), fee).call()
    if pool != EMPTY:
        pc = w3.eth.contract(address=w3.to_checksum_address(pool), abi=POOL_ABI)
        liq = pc.functions.liquidity().call()
        found.append((fee, liq, pool))
if len(found) >= 2:
    results.append(("USDG", "WETH", found))

# WETH vs stocks (cross-token arb)
for s1name, s1addr in stock_tokens.items():
    for s2name, s2addr in list(stock_tokens.items()):
        if s1addr >= s2addr:
            continue
        found = []
        for fee in fees:
            pool = factory.functions.getPool(w3.to_checksum_address(s1addr), w3.to_checksum_address(s2addr), fee).call()
            if pool != EMPTY:
                pc = w3.eth.contract(address=w3.to_checksum_address(pool), abi=POOL_ABI)
                liq = pc.functions.liquidity().call()
                found.append((fee, liq, pool))
        if len(found) >= 2:
            results.append((s1name, s2name, found))

print(f"Pairs with 2+ fee-tier pools: {len(results)}\n")
for base, quote, pools in results:
    fee_strs = []
    for fee, liq, addr in pools:
        liq_str = f"liq={liq:,}" if liq > 0 else "empty"
        fee_strs.append(f"{fee/10000:.2f}%({liq_str})")
    print(f"  {base}/{quote}: {len(pools)} pools — {', '.join(fee_strs)}")
