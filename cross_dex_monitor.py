#!/usr/bin/env python3
"""
Cross-DEX Arbitrage Monitor
Compares Arcus prices (real-world oracle) vs Uniswap V3 prices (on-chain)
Executes trades when spread > 0.5%

Strategy:
1. Monitor Arcus prices (24/7 oracle)
2. Monitor Uniswap V3 prices (on-chain AMM)
3. Detect when spread > MIN_SPREAD_PCT (0.5%)
4. Execute buy/sell on Uniswap using wallet capital
5. Profit from price convergence
"""

import os
import sys
import time
import json
from decimal import Decimal
from datetime import datetime
from typing import Dict, Optional, Tuple

from web3 import Web3
from eth_account import Account

# Add project path
sys.path.insert(0, '/Users/apple/robinhood-l2')
from oracles.stock_oracle import StockPriceOracle

# Configuration
MIN_SPREAD_PCT = 0.5  # Minimum 0.5% spread to trade
MIN_PROFIT_PCT = 0.15  # Minimum 0.15% profit after fees
CHECK_INTERVAL = 30  # Check every 30 seconds
MAX_SLIPPAGE = 0.005  # 0.5% max slippage

# Token Configuration
TOKENS = {
    "NVDA": {
        "address": "0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC",
        "pools": {
            "0.05%": "0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3",  # $145K liquidity
            "0.30%": "0xb944cec30bd4175855215d767adc81f39e5f7e2b",  # $23K liquidity
        },
        "decimals": 18,
    },
    "GME": {
        "address": "0x1b0E319c6A659F002271B69dB8A7df2F911c153E",
        "pools": {
            "0.05%": "0xE2b46c905E12Ab8E2f864e4821a4325884C1B126",
            "1.00%": "0xE9713f453aDB9245B19559790c96F470a18F2fDF",
        },
        "decimals": 18,
    },
    "AAPL": {
        "address": "0xaF3D76f1834A1d425780943C99Ea8A608F8a93f9",
        "pools": {
            "0.30%": None,  # Will look up dynamically
        },
        "decimals": 18,
    },
}

USDG = "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168"
USDG_DECIMALS = 6

# ABIs
POOL_ABI = [
    {"inputs": [], "name": "slot0", "outputs": [{"name": "sqrtPriceX96", "type": "uint160"}, {"name": "tick", "type": "int24"}, {"name": "observationIndex", "type": "uint16"}, {"name": "observationCardinality", "type": "uint16"}, {"name": "observationCardinalityNext", "type": "uint16"}, {"name": "feeProtocol", "type": "uint8"}, {"name": "unlocked", "type": "bool"}], "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "liquidity", "outputs": [{"name": "", "type": "uint128"}], "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "token0", "outputs": [{"name": "", "type": "address"}], "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "token1", "outputs": [{"name": "", "type": "address"}], "stateMutability": "view", "type": "function"},
]

FACTORY_ABI = [
    {"inputs": [{"name": "tokenA", "type": "address"}, {"name": "tokenB", "type": "address"}, {"name": "fee", "type": "uint24"}], "name": "getPool", "outputs": [{"name": "pool", "type": "address"}], "stateMutability": "view", "type": "function"},
]

ERC20_ABI = [
    {"inputs": [{"name": "_owner", "type": "address"}], "name": "balanceOf", "outputs": [{"name": "balance", "type": "uint256"}], "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "stateMutability": "view", "type": "function"},
]


class CrossDexArbitrageMonitor:
    """Monitors Arcus vs Uniswap prices and detects arbitrage opportunities"""
    
    def __init__(self):
        # Initialize Web3
        rpc_url = os.getenv("RPC_URL", "https://rpc.mainnet.chain.robinhood.com")
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        
        # Initialize oracle
        self.oracle = StockPriceOracle()
        
        # Initialize factory
        self.factory = self.w3.eth.contract(
            address=self.w3.to_checksum_address("0x1f7d7550B1b028f7571E69A784071F0205FD2EfA"),
            abi=FACTORY_ABI
        )
        
        # Opportunity log
        self.opportunities = []
        
        print("=" * 90)
        print("🚀 CROSS-DEX ARBITRAGE MONITOR")
        print("=" * 90)
        print(f"Strategy: Arcus Oracle + Uniswap Execution")
        print(f"Min Spread: {MIN_SPREAD_PCT}%")
        print(f"Min Profit: {MIN_PROFIT_PCT}%")
        print(f"Check Interval: {CHECK_INTERVAL}s")
        print(f"RPC: {rpc_url[:60]}...")
        print("=" * 90)
        print()
    
    def get_uniswap_price(self, pool_address: str) -> Optional[float]:
        """Get token price in USD from Uniswap V3 pool"""
        try:
            pool = self.w3.eth.contract(address=pool_address, abi=POOL_ABI)
            slot0 = pool.functions.slot0().call()
            token0 = pool.functions.token0().call()
            
            sqrt_price_x96 = slot0[0]
            price_raw = (sqrt_price_x96 / (2**96)) ** 2
            
            # If USDG is token0, price is token1/USDG
            # We want USD per token, so if price is NVDA/USDG:
            # 1 USDG = X NVDA, so 1 NVDA = 1/X USDG = $(1/X)
            if token0.lower() == USDG.lower():
                # price_raw = token1_amount / token0_amount
                # So 1 token0 (USDG) = price_raw token1 (NVDA)
                # 1 token1 (NVDA) = 1/price_raw token0 (USDG) = $(1/price_raw)
                price_usd = 1 / (price_raw / 1e12)
            else:
                # USDG is token1
                # price_raw = token1_amount / token0_amount
                # 1 token0 (NVDA) = price_raw token1 (USDG) = $price_raw
                price_usd = price_raw / 1e12
            
            return price_usd
        except Exception as e:
            return None
    
    def get_pool_liquidity(self, pool_address: str) -> Optional[float]:
        """Get USDG liquidity in pool"""
        try:
            usdg = self.w3.eth.contract(address=USDG, abi=ERC20_ABI)
            balance = usdg.functions.balanceOf(pool_address).call()
            return balance / 10**USDG_DECIMALS
        except:
            return None
    
    def check_opportunity(self, symbol: str, token_info: dict) -> Optional[dict]:
        """Check for arbitrage opportunity for a single token"""
        # Get Arcus price
        arcus_price = self.oracle.get_real_world_price(symbol)
        if arcus_price is None:
            return None
        
        # Try pools in order of depth
        best_pool = None
        best_price = None
        best_liquidity = 0
        
        for fee_name, pool_address in token_info["pools"].items():
            if pool_address is None:
                # Look up pool address dynamically
                try:
                    fee = int(float(fee_name.replace("%", "")) * 100)
                    pool_address = self.factory.functions.getPool(
                        USDG, 
                        token_info["address"], 
                        fee
                    ).call()
                    if pool_address == "0x0000000000000000000000000000000000000000":
                        continue
                except:
                    continue
            
            # Get price and liquidity
            price = self.get_uniswap_price(pool_address)
            liquidity = self.get_pool_liquidity(pool_address)
            
            if price and liquidity and liquidity > best_liquidity:
                best_price = price
                best_pool = pool_address
                best_liquidity = liquidity
                best_fee = fee_name
        
        if best_price is None:
            return None
        
        # Calculate spread
        spread_pct = ((best_price - arcus_price) / arcus_price) * 100
        
        # Determine action
        if spread_pct > MIN_SPREAD_PCT:
            action = "SELL_UNISWAP"
            potential_profit = spread_pct - 0.35  # Approximate fees
        elif spread_pct < -MIN_SPREAD_PCT:
            action = "BUY_UNISWAP"
            potential_profit = abs(spread_pct) - 0.35
        else:
            action = "HOLD"
            potential_profit = 0
        
        return {
            "symbol": symbol,
            "timestamp": datetime.now().isoformat(),
            "arcus_price": arcus_price,
            "uniswap_price": best_price,
            "spread_pct": spread_pct,
            "liquidity_usdg": best_liquidity,
            "pool": best_pool,
            "fee_tier": best_fee,
            "action": action,
            "potential_profit_pct": potential_profit,
            "is_profitable": potential_profit > MIN_PROFIT_PCT,
        }
    
    def display_opportunities(self, opportunities: list):
        """Display opportunities in a formatted table"""
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] OPPORTUNITY SCAN")
        print("-" * 90)
        print(f"{'Symbol':<8} {'Arcus':<12} {'Uniswap':<12} {'Spread':<12} {'Liquidity':<15} {'Action':<15} {'Status':<12}")
        print("-" * 90)
        
        for opp in opportunities:
            symbol = opp["symbol"]
            arcus = f"${opp['arcus_price']:.2f}"
            uniswap = f"${opp['uniswap_price']:.2f}"
            spread = f"{opp['spread_pct']:+.2f}%"
            liquidity = f"${opp['liquidity_usdg']:,.0f}"
            action = opp["action"]
            
            if opp["is_profitable"]:
                status = "🚨 TRADE"
            elif abs(opp['spread_pct']) >= 0.1:
                status = "👀 WATCH"
            else:
                status = "✅ OK"
            
            print(f"{symbol:<8} {arcus:<12} {uniswap:<12} {spread:<12} {liquidity:<15} {action:<15} {status}")
        
        # Summary
        tradeable = [o for o in opportunities if o["is_profitable"]]
        if tradeable:
            print(f"\n🎯 {len(tradeable)} TRADEABLE OPPORTUNITIES!")
            for opp in tradeable:
                print(f"   {opp['action']} {opp['symbol']}: "
                      f"Arcus ${opp['arcus_price']:.2f} vs "
                      f"Uniswap ${opp['uniswap_price']:.2f} "
                      f"(spread: {opp['spread_pct']:+.2f}%, "
                      f"profit: {opp['potential_profit_pct']:.2f}%)")
        else:
            print(f"\n⏳ No tradeable opportunities (waiting for spread > {MIN_SPREAD_PCT}%)")
    
    def run(self):
        """Main monitoring loop"""
        print("📊 Starting monitoring loop...")
        print("💡 Best opportunities occur when US markets are CLOSED")
        print("   (Arcus provides 24/7 prices, Uniswap drifts)")
        print()
        
        try:
            while True:
                # Check all tokens
                opportunities = []
                for symbol, token_info in TOKENS.items():
                    opp = self.check_opportunity(symbol, token_info)
                    if opp:
                        opportunities.append(opp)
                        
                        # Log profitable opportunities
                        if opp["is_profitable"]:
                            self.opportunities.append(opp)
                
                # Display
                if opportunities:
                    self.display_opportunities(opportunities)
                else:
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] No data available")
                
                # Sleep
                print(f"\n⏳ Next check in {CHECK_INTERVAL}s... (Ctrl+C to stop)")
                time.sleep(CHECK_INTERVAL)
                
        except KeyboardInterrupt:
            print("\n\n👋 Monitor stopped by user")
            if self.opportunities:
                print(f"\n📈 Logged {len(self.opportunities)} profitable opportunities")
                # Save to file
                with open("opportunities_log.json", "w") as f:
                    json.dump(self.opportunities, f, indent=2)
                print("   Saved to opportunities_log.json")


if __name__ == "__main__":
    monitor = CrossDexArbitrageMonitor()
    monitor.run()
