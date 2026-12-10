from web3 import Web3
from typing import List
import json
import os
import time
from .pool_cache import Pool, PoolCache


class FactoryScanner:
    """Discovers all pools from Uniswap V3 factory"""
    
    FEE_TIERS = [100, 500, 3000, 10000]
    CACHE_FILE = "pool_discovery_cache.json"
    CACHE_TTL = 300
    
    # USDG address for liquidity validation
    USDG = "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168"
    MIN_USDG_LIQUIDITY = 100 * 10**6  # $100 USDG minimum
    
    # ERC20 ABI for balance checks
    ERC20_ABI = [
        {"inputs": [{"name": "_owner", "type": "address"}], "name": "balanceOf", "outputs": [{"name": "balance", "type": "uint256"}], "stateMutability": "view", "type": "function"},
    ]
    
    def __init__(self, w3: Web3, factory_address: str, pool_cache: PoolCache):
        self.w3 = w3
        self.factory_address = Web3.to_checksum_address(factory_address)
        self.pool_cache = pool_cache
        
        self.factory_abi = [
            {
                "inputs": [
                    {"name": "tokenA", "type": "address"},
                    {"name": "tokenB", "type": "address"},
                    {"name": "fee", "type": "uint24"}
                ],
                "name": "getPool",
                "outputs": [{"name": "pool", "type": "address"}],
                "type": "function"
            }
        ]
        
        self.pool_abi = [
            {"inputs": [], "name": "liquidity", "outputs": [{"name": "", "type": "uint128"}], "type": "function"},
            {"inputs": [], "name": "slot0", "outputs": [
                {"name": "sqrtPriceX96", "type": "uint160"},
                {"name": "tick", "type": "int24"},
                {"name": "observationIndex", "type": "uint16"},
                {"name": "observationCardinality", "type": "uint16"},
                {"name": "observationCardinalityNext", "type": "uint16"},
                {"name": "feeProtocol", "type": "uint8"},
                {"name": "unlocked", "type": "bool"}
            ], "type": "function"},
            {"inputs": [], "name": "token0", "outputs": [{"name": "", "type": "address"}], "type": "function"},
            {"inputs": [], "name": "token1", "outputs": [{"name": "", "type": "address"}], "type": "function"},
            {"inputs": [], "name": "fee", "outputs": [{"name": "", "type": "uint24"}], "type": "function"},
            {"inputs": [], "name": "tickSpacing", "outputs": [{"name": "", "type": "int24"}], "type": "function"}
        ]
        
        self.erc20_abi = [
            {"inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "type": "function"}
        ]
        
        self.factory = self.w3.eth.contract(self.factory_address, abi=self.factory_abi)
    
    def discover_pools_for_tokens(self, tokens: List[str]) -> int:
        count = 0
        for i, token_a in enumerate(tokens):
            for token_b in tokens[i+1:]:
                for fee in self.FEE_TIERS:
                    pool_addr = self._get_pool_address(token_a, token_b, fee)
                    if pool_addr and pool_addr != "0x0000000000000000000000000000000000000000":
                        pool = self._fetch_pool_data(pool_addr, debug=False)
                        if pool:
                            self.pool_cache.add_pool(pool)
                            count += 1
        return count
    
    def discover_all_pools(self, known_tokens: List[str]) -> int:
        return self.discover_pools_for_tokens(known_tokens)
    
    def discover_pools_with_quote_tokens(self, tokens: List[str], quote_tokens: List[str]) -> int:
        cached_pools = self._load_cache()
        if cached_pools:
            print(f"  ✅ Loaded {len(cached_pools)} pools from cache")
            for pool_data in cached_pools:
                pool = Pool(
                    address=pool_data['address'],
                    token0=pool_data['token0'],
                    token1=pool_data['token1'],
                    fee=pool_data['fee'],
                    tick_spacing=pool_data['tick_spacing'],
                    liquidity=pool_data['liquidity'],
                    sqrtPriceX96=pool_data['sqrtPriceX96'],
                    tick=pool_data['tick'],
                    token0_decimals=pool_data.get('token0_decimals', 18),
                    token1_decimals=pool_data.get('token1_decimals', 18)
                )
                self.pool_cache.add_pool(pool)
            return len(cached_pools)
        
        print("  ⚡ Cache miss - discovering via Multicall3...")
        return self._discover_via_multicall(tokens, quote_tokens)
    
    def _discover_via_multicall(self, tokens, quote_tokens):
        """All pool discovery via Multicall3 — fully batched"""
        
        multicall3_addr = Web3.to_checksum_address("0xcA11bde05977b3631167028862bE2a173976CA11")
        multicall_abi = [{
            "inputs": [{"components": [
                {"name": "target", "type": "address"},
                {"name": "allowFailure", "type": "bool"},
                {"name": "callData", "type": "bytes"}
            ], "name": "calls", "type": "tuple[]"}],
            "name": "aggregate3",
            "outputs": [{"components": [
                {"name": "success", "type": "bool"},
                {"name": "returnData", "type": "bytes"}
            ], "name": "returnData", "type": "tuple[]"}],
            "stateMutability": "payable",
            "type": "function"
        }]
        multicall = self.w3.eth.contract(address=multicall3_addr, abi=multicall_abi)
        
        factory_addr = Web3.to_checksum_address(self.factory_address)
        
        getPool_sel = Web3.keccak(text="getPool(address,address,uint24)")[:4]
        liquidity_sel = Web3.keccak(text="liquidity()")[:4]
        slot0_sel = Web3.keccak(text="slot0()")[:4]
        token0_sel = Web3.keccak(text="token0()")[:4]
        token1_sel = Web3.keccak(text="token1()")[:4]
        fee_sel = Web3.keccak(text="fee()")[:4]
        tickSpacing_sel = Web3.keccak(text="tickSpacing()")[:4]
        decimals_sel = Web3.keccak(text="decimals()")[:4]
        
        def enc_addr(addr):
            return addr.lower().replace("0x", "").zfill(64)
        
        def enc_uint24(val):
            return hex(val).replace("0x", "").zfill(64)
        
        def make_call(target, selector, data=""):
            return (Web3.to_checksum_address(target), True, bytes.fromhex(selector.hex() + data))
        
        def decode_addr(ret):
            return "0x" + ret[-20:].hex()
        
        def decode_uint(ret):
            return int.from_bytes(ret[-32:], "big")
        
        def decode_int24(ret):
            return int.from_bytes(ret[-32:], "big", signed=True)
        
        BATCH = 200
        
        # Phase 1: getPool calls
        getPool_calls = []
        getPool_pairs = []
        for token in tokens:
            for quote in quote_tokens:
                if token.lower() == quote.lower():
                    continue
                for fee in self.FEE_TIERS:
                    try:
                        getPool_calls.append(make_call(factory_addr, getPool_sel, enc_addr(token) + enc_addr(quote) + enc_uint24(fee)))
                        getPool_pairs.append((token, quote, fee))
                    except Exception:
                        pass
        
        print(f"  📊 Phase 1: {len(getPool_calls)} getPool calls...")
        
        pool_addrs = []
        for i in range(0, len(getPool_calls), BATCH):
            batch = getPool_calls[i:i+BATCH]
            batch_pairs = getPool_pairs[i:i+BATCH]
            try:
                results = multicall.functions.aggregate3(batch).call()
                for j, (success, return_data) in enumerate(results):
                    if success and len(return_data) == 32:
                        addr = decode_addr(return_data)
                        if addr != "0x0000000000000000000000000000000000000000":
                            pool_addrs.append((Web3.to_checksum_address(addr), batch_pairs[j][0], batch_pairs[j][1], batch_pairs[j][2]))
            except Exception as e:
                print(f"  ⚠️  getPool batch failed: {e}")
        
        print(f"  📊 Found {len(pool_addrs)} pools. Fetching state...")
        
        if not pool_addrs:
            self._save_cache([])
            return 0
        
        # Phase 2: Fetch pool state (6 calls per pool)
        data_calls = []
        data_map = []
        for idx, (addr, _, _, _) in enumerate(pool_addrs):
            for sel in [liquidity_sel, slot0_sel, token0_sel, token1_sel, fee_sel, tickSpacing_sel]:
                data_calls.append(make_call(addr, sel))
                data_map.append(idx)
        
        data_results = []
        for i in range(0, len(data_calls), BATCH):
            try:
                results = multicall.functions.aggregate3(data_calls[i:i+BATCH]).call()
                data_results.extend(results)
            except Exception as e:
                print(f"  ⚠️  pool data batch failed: {e}")
                data_results.extend([(False, b"")] * min(BATCH, len(data_calls) - i))
        
        # Assemble pool state
        pool_state = [{} for _ in pool_addrs]
        field_idx = 0
        field_names = ["liquidity", "slot0", "token0", "token1", "fee", "tick_spacing"]
        for idx in range(len(pool_addrs)):
            for fname in field_names:
                if field_idx < len(data_results):
                    success, return_data = data_results[field_idx]
                    if success and len(return_data) >= 32:
                        pool_state[idx][fname] = return_data
                    field_idx += 1
        
        # Phase 3: Token decimals
        unique_tokens = set()
        for pd in pool_state:
            if "token0" in pd:
                unique_tokens.add(Web3.to_checksum_address("0x" + pd["token0"][-20:].hex()))
            if "token1" in pd:
                unique_tokens.add(Web3.to_checksum_address("0x" + pd["token1"][-20:].hex()))
        
        dec_calls = []
        dec_tokens = []
        for t in sorted(unique_tokens):
            dec_calls.append(make_call(t, decimals_sel))
            dec_tokens.append(t)
        
        token_decimals = {}
        if dec_calls:
            dec_results = []
            for i in range(0, len(dec_calls), BATCH):
                try:
                    results = multicall.functions.aggregate3(dec_calls[i:i+BATCH]).call()
                    dec_results.extend(results)
                except Exception:
                    dec_results.extend([(False, b"")] * min(BATCH, len(dec_calls) - i))
            
            for k, (success, return_data) in enumerate(dec_results):
                if success and len(return_data) >= 32:
                    token_decimals[dec_tokens[k]] = decode_uint(return_data)
        
        # Phase 4: Build Pool objects
        discovered = []
        for idx, (pool_addr, tok_a, tok_b, _) in enumerate(pool_addrs):
            state = pool_state[idx]
            try:
                liquidity = decode_uint(state.get("liquidity", b"\x00" * 32))
                slot0_data = state.get("slot0", b"\x00" * 64)
                sqrt_price_x96 = int.from_bytes(slot0_data[:32], "big")
                tick = int.from_bytes(slot0_data[32:64], "big", signed=True) if len(slot0_data) >= 64 else 0
                
                token0_addr = Web3.to_checksum_address(decode_addr(state.get("token0", b"\x00" * 32)))
                token1_addr = Web3.to_checksum_address(decode_addr(state.get("token1", b"\x00" * 32)))
                
                fee_val = decode_uint(state.get("fee", b"\x00" * 32))
                tick_spacing_val = decode_int24(state.get("tick_spacing", b"\x00" * 32))
                
                t0_dec = token_decimals.get(Web3.to_checksum_address(tok_a), 18)
                t1_dec = token_decimals.get(Web3.to_checksum_address(tok_b), 18)
                
                # NEW: Check actual USDG balance to filter dead pools
                # Pools with large L value but tiny USDG balance have stale prices
                usdg_address = Web3.to_checksum_address(self.USDG)
                usdg_in_pool = 0
                try:
                    usdg_contract = self.w3.eth.contract(address=usdg_address, abi=self.ERC20_ABI)
                    if token0_addr == usdg_address:
                        usdg_in_pool = usdg_contract.functions.balanceOf(pool_addr).call()
                    elif token1_addr == usdg_address:
                        usdg_in_pool = usdg_contract.functions.balanceOf(pool_addr).call()
                except Exception:
                    pass
                
                # Skip pools with less than $100 USDG (dead/stale pools)
                if usdg_in_pool < self.MIN_USDG_LIQUIDITY:
                    continue
                
                pool = Pool(
                    address=pool_addr,
                    token0=token0_addr,
                    token1=token1_addr,
                    fee=fee_val,
                    tick_spacing=tick_spacing_val,
                    liquidity=liquidity,
                    sqrtPriceX96=sqrt_price_x96,
                    tick=tick,
                    token0_decimals=t0_dec,
                    token1_decimals=t1_dec
                )
                self.pool_cache.add_pool(pool)
                discovered.append({
                    'address': pool.address, 'token0': pool.token0, 'token1': pool.token1,
                    'fee': pool.fee, 'tick_spacing': pool.tick_spacing, 'liquidity': pool.liquidity,
                    'sqrtPriceX96': pool.sqrtPriceX96, 'tick': pool.tick,
                    'token0_decimals': pool.token0_decimals, 'token1_decimals': pool.token1_decimals
                })
            except Exception:
                pass
        
        if discovered:
            self._save_cache(discovered)
            print(f"  💾 Saved {len(discovered)} pools to cache")
        
        return len(discovered)
    
    def _save_cache(self, pools: list):
        try:
            cache_data = {
                'timestamp': time.time(),
                'factory': self.factory_address,
                'pools': pools
            }
            with open(self.CACHE_FILE, 'w') as f:
                json.dump(cache_data, f, indent=2)
        except Exception as e:
            print(f"  ⚠️  Cache save failed: {e}")
    
    def _load_cache(self) -> list:
        try:
            if not os.path.exists(self.CACHE_FILE):
                return None
            
            with open(self.CACHE_FILE, 'r') as f:
                cache_data = json.load(f)
            
            age = time.time() - cache_data.get('timestamp', 0)
            if age > self.CACHE_TTL:
                print(f"  ⏰ Cache expired ({age:.0f}s old)")
                return None
            
            if cache_data.get('factory') != self.factory_address:
                print("  ⚠️  Cache factory mismatch")
                return None
            
            return cache_data.get('pools', [])
        except Exception as e:
            print(f"  ⚠️  Cache load failed: {e}")
            return None
    
    def _get_pool_address(self, token_a: str, token_b: str, fee: int) -> str:
        try:
            token_a = Web3.to_checksum_address(token_a)
            token_b = Web3.to_checksum_address(token_b)
            return self.factory.functions.getPool(token_a, token_b, fee).call()
        except Exception:
            return "0x0000000000000000000000000000000000000000"
    
    def _fetch_pool_data(self, pool_address: str, debug: bool = False) -> Pool:
        try:
            pool_address = Web3.to_checksum_address(pool_address)
            pool_contract = self.w3.eth.contract(pool_address, abi=self.pool_abi)
            
            liquidity = pool_contract.functions.liquidity().call()
            slot0 = pool_contract.functions.slot0().call()
            
            sqrt_price_x96 = slot0[0]
            tick = slot0[1]
            
            token0 = pool_contract.functions.token0().call()
            token1 = pool_contract.functions.token1().call()
            fee = pool_contract.functions.fee().call()
            tick_spacing = pool_contract.functions.tickSpacing().call()
            
            token0_decimals = self._get_token_decimals(token0)
            token1_decimals = self._get_token_decimals(token1)
            
            return Pool(
                address=pool_address,
                token0=Web3.to_checksum_address(token0),
                token1=Web3.to_checksum_address(token1),
                fee=fee,
                tick_spacing=tick_spacing,
                liquidity=liquidity,
                sqrtPriceX96=sqrt_price_x96,
                tick=tick,
                token0_decimals=token0_decimals,
                token1_decimals=token1_decimals
            )
        except Exception as e:
            print(f"Error fetching pool data for {pool_address}: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def _get_token_decimals(self, token_address: str) -> int:
        try:
            token_address = Web3.to_checksum_address(token_address)
            token_contract = self.w3.eth.contract(token_address, abi=self.erc20_abi)
            return token_contract.functions.decimals().call()
        except Exception:
            return 18
