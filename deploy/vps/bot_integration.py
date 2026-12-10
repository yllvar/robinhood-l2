#!/usr/bin/env python3
"""
Bot Integration for FlashSwapArbitrage

This module integrates the arbitrage bot with the deployed FlashSwapArbitrage
contract on Robinhood Chain.

Usage:
    python bot_integration.py --opportunity <data> --execute

Requirements:
    - web3.py
    - eth_account
"""

import os
import json
import time
from decimal import Decimal
from typing import Dict, List, Any, Optional

from web3 import Web3
from eth_account import Account


class FlashSwapBot:
    """Bot interface for FlashSwapArbitrage contract with RPC fallback support"""

    # Contract addresses (Robinhood Mainnet) - Multi-fee pool arbitrage targets
    USDG = "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168"
    
    # Tokens with 2+ deep pools (>$1K USDG each)
    TARGETS = {
        "NVDA": {
            "address": "0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC",
            "pools": {
                "0.05%": "0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3",  # $124K
                "0.30%": "0xb944cec30bd4175855215d767adc81f39e5f7e2b",  # $5.5K
            }
        },
        "GME": {
            "address": "0x1b0E319c6A659F002271B69dB8A7df2F911c153E",
            "pools": {
                "0.05%": "0xE2b46c905E12Ab8E2f864e4821a4325884C1B126",  # $144K
                "0.30%": "0x0A0675689C2Ad2a3aDe86539BCbD27B6c0764e9d",  # $29K
            }
        },
        "SPCX": {
            "address": "0x4a0E65A3EcceC6dBe60AE065F2e7bb85Fae35eEa",
            "pools": {
                "0.05%": "0xc61284332117c3FB23A2A56cceFFD07F7aF60029",  # $47K
                "0.30%": "0xEb07d9587eFD1778dFb9c385Ec43EF6d5F9fE401",  # $232K
            }
        }
    }
    
    # Dynamic sizing constants - FIXED: Added dynamic sizing
    MAX_LIQUIDITY_PCT = 0.02  # 2% of pool liquidity
    MIN_TRADE_SIZE = 50 * 10**6   # $50 USDG (6 decimals)
    MAX_TRADE_SIZE = 250 * 10**6  # $250 USDG (6 decimals)
    
    # ERC20 ABI for balance checks
    ERC20_ABI = [
        {"inputs": [{"name": "_owner", "type": "address"}], "name": "balanceOf", "outputs": [{"name": "balance", "type": "uint256"}], "stateMutability": "view", "type": "function"},
        {"inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "stateMutability": "view", "type": "function"},
    ]

    def __init__(self, rpc_url: str, contract_address: str, private_key: str, fallback_rpc_url: str = None):
        # Initialize Web3 with primary RPC and fallback support
        self.w3 = self._initialize_web3(rpc_url, fallback_rpc_url)
        
        # FIXED: Initialize contract AFTER successful Web3 connection
        self.contract = self._load_contract(contract_address)

        self.private_key = private_key
        self.account = Account.from_key(private_key)
        self.address = self.account.address

    def _initialize_web3(self, primary_rpc: str, fallback_rpc: str = None) -> Web3:
        """Initialize Web3 with primary RPC and fallback to public if needed"""
        # Try primary RPC (Alchemy) first
        w3 = Web3(Web3.HTTPProvider(primary_rpc))

        if w3.is_connected():
            print(f"✅ Connected to primary RPC (Alchemy)")
            return w3

        # Fallback to public RPC if provided
        if fallback_rpc:
            print(f"⚠️  Primary RPC failed, trying fallback...")
            w3 = Web3(Web3.HTTPProvider(fallback_rpc))

            if w3.is_connected():
                print(f"✅ Connected to fallback RPC (Public)")
                return w3

        # FIXED: This raise happens AFTER we tried both, so it's correct
        raise ConnectionError("Failed to connect to both primary and fallback RPC endpoints")

    def _load_contract(self, address: str):
        """Load the contract with its ABI"""
        # Minimal ABI for the functions we need
        abi = [
            {
                "inputs": [
                    {"name": "pool", "type": "address"},
                    {"name": "tokenToBorrow", "type": "address"},
                    {"name": "amountToBorrow", "type": "uint256"},
                    {
                        "name": "route",
                        "type": "tuple[]",
                        "components": [
                            {"name": "pool", "type": "address"},
                            {"name": "tokenIn", "type": "address"},
                            {"name": "tokenOut", "type": "address"},
                            {"name": "fee", "type": "uint24"},
                            {"name": "amountIn", "type": "uint256"},
                            {"name": "minAmountOut", "type": "uint256"},
                            {"name": "sqrtPriceLimitX96", "type": "uint160"}
                        ]
                    },
                    {"name": "minProfit", "type": "uint256"},
                    {"name": "deadline", "type": "uint256"}
                ],
                "name": "executeFlashSwapArbitrage",
                "outputs": [],
                "stateMutability": "nonpayable",
                "type": "function"
            },
            {
                "inputs": [],
                "name": "getStats",
                "outputs": [
                    {"name": "trades", "type": "uint256"},
                    {"name": "failures", "type": "uint256"},
                    {"name": "totalProfit", "type": "uint256"},
                    {"name": "accumulated", "type": "uint256"}
                ],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "inputs": [],
                "name": "getTotalProfit",
                "outputs": [{"name": "", "type": "uint256"}],
                "stateMutability": "view",
                "type": "function"
            }
        ]

        return self.w3.eth.contract(
            address=self.w3.to_checksum_address(address),
            abi=abi
        )

    def get_pool_liquidity(self, pool_address: str) -> int:
        """
        Get pool liquidity for dynamic trade sizing
        
        Args:
            pool_address: Uniswap V3 pool address
            
        Returns:
            Pool liquidity in USDG (6 decimals)
        """
        # Minimal Uniswap V3 pool ABI for liquidity
        pool_abi = [
            {
                "inputs": [],
                "name": "liquidity",
                "outputs": [{"name": "", "type": "uint128"}],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "inputs": [],
                "name": "slot0",
                "outputs": [
                    {"name": "sqrtPriceX96", "type": "uint160"},
                    {"name": "tick", "type": "int24"},
                    {"name": "observationIndex", "type": "uint16"},
                    {"name": "observationCardinality", "type": "uint16"},
                    {"name": "observationCardinalityNext", "type": "uint16"},
                    {"name": "feeProtocol", "type": "uint8"},
                    {"name": "unlocked", "type": "bool"}
                ],
                "stateMutability": "view",
                "type": "function"
            }
        ]
        
        try:
            # Get ACTUAL USDG balance in pool (not L value)
            usdg = self.w3.eth.contract(
                address=self.w3.to_checksum_address(self.USDG), 
                abi=self.ERC20_ABI
            )
            balance = usdg.functions.balanceOf(
                self.w3.to_checksum_address(pool_address)
            ).call()
            return balance  # Return base units (6 decimals), calculate_trade_size expects this
        except Exception as e:
            print(f"⚠️ Could not get pool liquidity: {e}")
            return 0

    def calculate_trade_size(self, pool_liquidity: int = None) -> int:
        """
        Calculate optimal trade size: 2% of pool liquidity, clamped $50-$250
        FIXED: Added dynamic sizing logic from main.py
        
        Args:
            pool_liquidity: Pool liquidity in USDG (if None, uses POOL_3000 liquidity)
            
        Returns:
            Optimal trade size in USDG (6 decimals)
        """
        if pool_liquidity is None:
            # Get liquidity from NVDA 0.30% pool (deepest multi-fee option)
            pool_liquidity = self.get_pool_liquidity(self.TARGETS["NVDA"]["pools"]["0.30%"])
        
        if pool_liquidity == 0:
            # Fallback to default if can't get liquidity
            print(f"⚠️ Using default trade size: {self.MIN_TRADE_SIZE / 10**6:.0f} USDG")
            return self.MIN_TRADE_SIZE
        
        # Calculate 2% of pool liquidity
        optimal = int(pool_liquidity * self.MAX_LIQUIDITY_PCT)
        
        # Clamp between MIN and MAX
        trade_size = max(self.MIN_TRADE_SIZE, min(optimal, self.MAX_TRADE_SIZE))
        
        print(f"📊 Dynamic sizing:")
        print(f"  Pool liquidity: {pool_liquidity / 10**6:,.0f} USDG")
        print(f"  2% of liquidity: {optimal / 10**6:,.0f} USDG")
        print(f"  Clamped size: {trade_size / 10**6:,.0f} USDG")
        
        return trade_size

    # Uniswap V3 sqrtPriceLimitX96 constants
    MIN_SQRT_RATIO = 4295128739
    MAX_SQRT_RATIO = 1461446703485210103287273052203988822378723720527

    def determine_arb_direction(self, token_symbol: str) -> Dict:
        """
        Determine the correct arbitrage direction based on real-time prices.
        
        Returns dict with:
            borrow_pool: pool to borrow from
            borrow_token: token to borrow (USDG or token)
            route_token_in: first token in route
            route_token_out: last token in route
            direction: "buy_token" or "sell_token"
        """
        config = self.TARGETS[token_symbol]
        token_addr = config["address"]
        
        pool_fees = sorted(config["pools"].items(), key=lambda x: float(x[0].replace('%', '')))
        low_fee_label, low_fee_pool = pool_fees[0]
        high_fee_label, high_fee_pool = pool_fees[1]
        
        price_low = self.get_pool_price(low_fee_pool)
        price_high = self.get_pool_price(high_fee_pool)
        
        if price_low == 0 or price_high == 0:
            return None
        
        # price = USDG per token
        # If price_low < price_high: token is cheaper on low-fee pool
        #   → Buy token on low-fee pool, sell on high-fee pool
        #   → Borrow USDG from high-fee pool, swap USDG→token on low-fee pool
        # If price_low > price_high: token is cheaper on high-fee pool
        #   → Buy token on high-fee pool, sell on low-fee pool
        #   → Borrow token from low-fee pool, swap token→USDG on high-fee pool
        
        if price_low < price_high:
            # Token cheaper on low-fee pool
            return {
                "borrow_pool": high_fee_pool,
                "borrow_token": self.USDG,
                "sell_token": token_addr,
                "swap_pool": low_fee_pool,
                "direction": "buy_token",
                "price_borrow": price_high,
                "price_sell": price_low,
            }
        else:
            # Token cheaper on high-fee pool
            return {
                "borrow_pool": low_fee_pool,
                "borrow_token": token_addr,
                "sell_token": self.USDG,
                "swap_pool": high_fee_pool,
                "direction": "sell_token",
                "price_borrow": price_low,
                "price_sell": price_high,
            }

    def build_route(self, token_symbol: str, amount_borrowed: int, arb_info: Dict) -> List[Dict]:
        """
        Build a 1-HOP route for cross-fee arbitrage.
        
        The contract uses balanceOf() for swap amounts, not amountIn.
        sqrtPriceLimitX96 must be non-zero to avoid SPL error.
        
        Args:
            token_symbol: Token symbol (e.g., "NVDA", "GME", "SPCX")
            amount_borrowed: Amount of borrowed token (in its decimals)
            arb_info: Output from determine_arb_direction()

        Returns:
            List with one route hop
        """
        token_info = self.TARGETS[token_symbol]
        
        swap_pool = arb_info["swap_pool"]
        borrow_token = arb_info["borrow_token"]
        sell_token = arb_info["sell_token"]
        
        low_fee = int(float(sorted(token_info["pools"].items(), key=lambda x: float(x[0].replace('%', '')))[0][0].replace('%', '')) * 100)
        
        # Determine sqrtPriceLimitX96 from swap pool's token ordering
        pool_abi = [
            {"inputs": [], "name": "token0", "outputs": [{"name": "", "type": "address"}], "stateMutability": "view", "type": "function"},
        ]
        pool = self.w3.eth.contract(
            address=self.w3.to_checksum_address(swap_pool),
            abi=pool_abi
        )
        pool_token0 = pool.functions.token0().call()
        
        # If borrow_token is token0, swap token0→token1 (zeroForOne=true, MIN_SQRT_RATIO+1)
        # If borrow_token is token1, swap token1→token0 (zeroForOne=false, MAX_SQRT_RATIO)
        borrow_is_token0 = pool_token0.lower() == borrow_token.lower()
        sqrt_price_limit = self.MIN_SQRT_RATIO + 1 if borrow_is_token0 else self.MAX_SQRT_RATIO
        
        hop = {
            "pool": self.w3.to_checksum_address(swap_pool),
            "tokenIn": self.w3.to_checksum_address(borrow_token),
            "tokenOut": self.w3.to_checksum_address(sell_token),
            "fee": low_fee,
            "amountIn": amount_borrowed,
            "minAmountOut": 1,
            "sqrtPriceLimitX96": sqrt_price_limit
        }

        return [hop]

    def get_pool_price(self, pool_address: str) -> Decimal:
        """
        Get current price from Uniswap V3 pool slot0
        Returns price as USDG per token (how many USDG to buy 1 token)
        """
        try:
            pool_abi = [
                {
                    "inputs": [],
                    "name": "slot0",
                    "outputs": [
                        {"name": "sqrtPriceX96", "type": "uint160"},
                        {"name": "tick", "type": "int24"},
                        {"name": "observationIndex", "type": "uint16"},
                        {"name": "observationCardinality", "type": "uint16"},
                        {"name": "observationCardinalityNext", "type": "uint16"},
                        {"name": "feeProtocol", "type": "uint8"},
                        {"name": "unlocked", "type": "bool"}
                    ],
                    "stateMutability": "view",
                    "type": "function"
                },
                {
                    "inputs": [],
                    "name": "token0",
                    "outputs": [{"name": "", "type": "address"}],
                    "stateMutability": "view",
                    "type": "function"
                },
                {
                    "inputs": [],
                    "name": "token1",
                    "outputs": [{"name": "", "type": "address"}],
                    "stateMutability": "view",
                    "type": "function"
                }
            ]
            
            pool = self.w3.eth.contract(
                address=self.w3.to_checksum_address(pool_address),
                abi=pool_abi
            )
            
            # Get token addresses to determine which is which
            token0 = pool.functions.token0().call()
            token1 = pool.functions.token1().call()
            
            slot0 = pool.functions.slot0().call()
            sqrt_price_x96 = slot0[0]
            
            # Calculate price: (sqrtPriceX96 / 2^96)^2
            # This gives token1/token0 price
            price = (Decimal(sqrt_price_x96) / Decimal(2**96)) ** 2
            
            # NVDA has 18 decimals, USDG has 6
            # We need to adjust for decimal difference: 10^6 / 10^18 = 10^-12
            DECIMAL_ADJUSTMENT = Decimal(10**12)  # 10^(18-6)
            
            # Check if USDG is token0 or token1
            usdg_address = self.w3.to_checksum_address(self.USDG)
            if token0.lower() == usdg_address.lower():
                # USDG is token0, NVDA is token1
                # price = token1/token0 = NVDA/USDG
                # We want USDG/NVDA = 1/price * 10^12
                usdg_per_nvda = (Decimal(1) / price) * DECIMAL_ADJUSTMENT
            else:
                # NVDA is token0, USDG is token1
                # price = token1/token0 = USDG/NVDA
                # But need to adjust for decimals
                usdg_per_nvda = price * DECIMAL_ADJUSTMENT
            
            return usdg_per_nvda
            
        except Exception as e:
            print(f"⚠️ Could not get price from {pool_address}: {e}")
            return Decimal(0)
    
    def estimate_profit(self, amount_usdg: int, token: str = "NVDA") -> Decimal:
        """
        Estimate profit from cross-fee arbitrage using REAL prices from both pools
        
        Args:
            amount_usdg: Amount in USDG (6 decimals)
            token: Which token to arbitrage (NVDA, GME, SPCX)
            
        Returns:
            Estimated profit in USDG (6 decimals), can be negative (loss)
        """
        try:
            config = self.TARGETS[token]
            pool_005 = config["pools"]["0.05%"]
            pool_3000 = config["pools"]["0.30%"]
            
            # Get real prices from both pools
            price_005 = self.get_pool_price(pool_005)
            price_3000 = self.get_pool_price(pool_3000)
            
            if price_005 == 0 or price_3000 == 0:
                print(f"⚠️ Could not get prices for {token}")
                return Decimal(0)
            
            # Determine buy low / sell high
            if price_005 < price_3000:
                # Buy on 0.05%, sell on 0.30%
                buy_price = price_005
                sell_price = price_3000
                buy_fee = Decimal("0.0005")  # 0.05%
                sell_fee = Decimal("0.0030")  # 0.30%
            else:
                # Buy on 0.30%, sell on 0.05%
                buy_price = price_3000
                sell_price = price_005
                buy_fee = Decimal("0.0030")  # 0.30%
                sell_fee = Decimal("0.0005")  # 0.05%
            
            # Calculate trade
            amount = Decimal(amount_usdg) / Decimal(10**6)
            
            # Buy NVDA with USDG (pay fee)
            nvda_bought = (amount * (1 - buy_fee)) / buy_price
            
            # Sell NVDA for USDG (pay fee)
            usdg_received = nvda_bought * sell_price * (1 - sell_fee)
            
            # Profit
            gross_profit = usdg_received - amount
            
            # Subtract gas (~$0.07 at current prices)
            gas_cost = Decimal("0.07")
            net_profit = gross_profit - gas_cost
            
            # Calculate spread for reference
            spread = abs(price_005 - price_3000) / min(price_005, price_3000) * 100
            total_fees = (buy_fee + sell_fee) * 100
            
            print(f"\n📊 Real Profit Estimation for {token}:")
            print(f"  0.05% pool price: ${price_005:.6f} USDG/NVDA")
            print(f"  0.30% pool price: ${price_3000:.6f} USDG/NVDA")
            print(f"  Spread: {spread:.4f}%")
            print(f"  Total fees: {total_fees:.2f}%")
            print(f"  Trade size: ${amount:.2f} USDG")
            print(f"  Gross profit: ${gross_profit:.4f}")
            print(f"  Gas cost: ${gas_cost:.2f}")
            print(f"  Net profit: ${net_profit:.4f}")
            print(f"  Status: {'✅ PROFITABLE' if net_profit > 0 else '❌ UNPROFITABLE'}")
            
            return net_profit * Decimal(10**6)
            
        except Exception as e:
            print(f"⚠️ Error estimating profit: {e}")
            return Decimal(0)

    def _get_nonce(self) -> int:
        """Get next nonce with local tracking"""
        nonce = self.w3.eth.get_transaction_count(self.address, "pending")
        if not hasattr(self, '_nonce') or nonce > self._nonce:
            self._nonce = nonce
        else:
            self._nonce += 1
        return self._nonce

    def wait_for_receipt(self, tx_hash, max_retries: int = 5):
        """Wait with retry logic"""
        for attempt in range(max_retries):
            try:
                return self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
            except Exception as e:
                if attempt < max_retries - 1:
                    print(f"⚠️ Retry {attempt+1}/{max_retries}: {e}")
                    time.sleep(5)
                else:
                    raise

    def execute_trade(self, token_symbol: str, amount_usdg: Optional[int] = None, min_profit: int = 0) -> Optional[str]:
        """
        Execute a flash swap arbitrage trade on any token with 2+ fee-tier pools.

        Args:
            token_symbol: Token to trade (e.g., "NVDA", "GME", "SPCX")
            amount_usdg: Amount in USDG (6 decimals). If None, uses dynamic sizing.
            min_profit: Minimum profit in USDG (6 decimals)

        Returns:
            Transaction hash if successful, None otherwise
        """
        if token_symbol not in self.TARGETS:
            print(f"❌ Unknown token: {token_symbol}")
            return None

        if amount_usdg is None:
            amount_usdg = self.calculate_trade_size()
        
        if amount_usdg <= 0:
            print("❌ Amount must be > 0")
            return None

        eth_balance = self.w3.eth.get_balance(self.address)
        eth_balance_eth = eth_balance / 10**18
        print(f"  ETH balance: {eth_balance_eth:.6f} ETH")
        
        try:
            base_fee = self.w3.eth.get_block('latest').get('baseFeePerGas', self.w3.to_wei(0.05, 'gwei'))
        except:
            base_fee = self.w3.to_wei(0.05, 'gwei')
        max_gas_cost = 500000 * (base_fee * 3)
        
        if eth_balance < max_gas_cost:
            print(f"❌ Insufficient ETH for gas")
            return None
        
        print(f"  ✅ Sufficient ETH for gas")

        # Determine correct arbitrage direction based on prices
        arb_info = self.determine_arb_direction(token_symbol)
        if arb_info is None:
            print("❌ Could not determine arb direction")
            return None

        # Build route based on direction
        borrow_token = arb_info["borrow_token"]
        borrow_pool = arb_info["borrow_pool"]
        swap_pool = arb_info["swap_pool"]

        # Amount is in USDG (6 decimals) - if borrowing token, convert to token decimals
        if borrow_token.lower() == self.USDG.lower():
            borrow_amount = amount_usdg  # USDG has 6 decimals
        else:
            # Token has 18 decimals, convert from USDG amount
            price = self.get_pool_price(swap_pool)
            if price > 0:
                borrow_amount = int((Decimal(amount_usdg) / Decimal(10**6)) / price * Decimal(10**18))
            else:
                borrow_amount = amount_usdg * 10**12

        route = self.build_route(token_symbol, borrow_amount, arb_info)

        if min_profit == 0:
            min_profit = int(amount_usdg * 0.0001)  # 0.01% minimum

        deadline = int(time.time()) + 120

        direction_label = "BUY" if arb_info["direction"] == "buy_token" else "SELL"
        token_sym = token_symbol

        print(f"🚀 Executing {token_sym} trade:")
        print(f"  Direction: {direction_label} {token_sym}")
        print(f"  Borrow {borrow_amount} from {borrow_pool[:10]}...")
        print(f"  Swap on {swap_pool[:10]}...")
        print(f"  Price borrow: ${arb_info['price_borrow']:.4f}")
        print(f"  Price sell: ${arb_info['price_sell']:.4f}")

        try:
            try:
                base_fee = self.w3.eth.get_block('latest').get('baseFeePerGas', self.w3.to_wei(0.05, 'gwei'))
            except:
                base_fee = self.w3.to_wei(0.05, 'gwei')
            max_priority_fee = self.w3.to_wei(0.1, 'gwei')
            max_fee = base_fee * 2 + max_priority_fee
            
            tx = self.contract.functions.executeFlashSwapArbitrage(
                self.w3.to_checksum_address(borrow_pool),
                self.w3.to_checksum_address(borrow_token),
                borrow_amount,
                route,
                min_profit,
                deadline
            ).build_transaction({
                "from": self.address,
                "maxFeePerGas": max_fee,
                "maxPriorityFeePerGas": max_priority_fee,
                "nonce": self._get_nonce(),
                "chainId": 4663,
                "type": 2
            })

            try:
                estimated_gas = self.w3.eth.estimate_gas(tx)
                gas_limit = int(estimated_gas * 1.2)
                print(f"⛽ Estimated gas: {estimated_gas:,}")
            except Exception as e:
                print(f"⚠️ Gas estimation failed: {e}")
                gas_limit = 1000000
            
            tx["gas"] = gas_limit

            signed = self.w3.eth.account.sign_transaction(tx, self.private_key)
            tx_hash = self.w3.eth.send_raw_transaction(signed.rawTransaction)

            print(f"✅ Transaction sent: {tx_hash.hex()}")

            receipt = self.wait_for_receipt(tx_hash)

            if receipt["status"] == 1:
                gas_used = receipt.get("gasUsed", 0)
                gas_price = receipt.get("effectiveGasPrice", tx.get("gasPrice", 0))
                gas_cost_eth = (gas_used * gas_price) / 10**18
                
                print("✅ Trade executed successfully!")
                print(f"⛽ Gas used: {gas_used:,}")
                print(f"⛽ Gas cost: {gas_cost_eth:.6f} ETH")
                
                self.log_trade_result(amount_usdg, True, gas_used, gas_cost_eth)
                return tx_hash.hex()
            else:
                print("❌ Trade failed (reverted)")
                self.log_trade_result(amount_usdg, False, 0, 0)
                return None

        except Exception as e:
            print(f"❌ Error executing trade: {e}")
            self.log_trade_result(amount_usdg, False)
            return None

    def get_balance(self, token_address: str, wallet_address: str) -> int:
        """
        Get token balance for a wallet

        Args:
            token_address: Token contract address
            wallet_address: Wallet address

        Returns:
            Balance in wei
        """
        # ERC20 balanceOf ABI
        abi = [{
            "constant": True,
            "inputs": [{"name": "_owner", "type": "address"}],
            "name": "balanceOf",
            "outputs": [{"name": "balance", "type": "uint256"}],
            "type": "function"
        }]

        token = self.w3.eth.contract(
            address=self.w3.to_checksum_address(token_address),
            abi=abi
        )

        return token.functions.balanceOf(
            self.w3.to_checksum_address(wallet_address)
        ).call()

    def log_trade_result(self, amount: int, success: bool, gas_used: int = 0, gas_cost_eth: float = 0.0):
        """
        Log trade result to file

        Args:
            amount: Trade amount in USDG
            success: Whether the trade was successful
            gas_used: Gas consumed by transaction
            gas_cost_eth: Gas cost in ETH
        """
        log_file = "/var/log/robinhood-l2/trades.log"

        try:
            with open(log_file, "a") as f:
                timestamp = int(time.time())
                status = "SUCCESS" if success else "FAILED"
                f.write(f"{timestamp},{amount},{status},{gas_used},{gas_cost_eth:.6f}\n")
        except Exception as e:
            print(f"⚠️ Could not log trade: {e}")

    def get_stats(self) -> Dict[str, Any]:
        """
        Get contract statistics

        Returns:
            Dictionary of stats
        """
        stats = self.contract.functions.getStats().call()
        return {
            "trades": stats[0],
            "failures": stats[1],
            "total_profit": stats[2],
            "accumulated_profit": stats[3]
        }


def main():
    """Main entry point for bot integration"""
    import argparse

    parser = argparse.ArgumentParser(description="FlashSwap Bot Integration")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Execute the trade (default: dry run)"
    )
    parser.add_argument(
        "--amount",
        type=float,
        default=None,  # FIXED: Default to None for dynamic sizing
        help="Trade amount in USDG (default: auto-calculate from pool liquidity)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate without executing"
    )

    args = parser.parse_args()

    # Load environment
    RPC_URL = os.getenv("ROBINHOOD_RPC") or os.getenv("RPC_URL")
    RPC_URL_PUBLIC = os.getenv("RPC_URL_PUBLIC", "https://rpc.mainnet.chain.robinhood.com")
    CONTRACT_ADDRESS = os.getenv("CONTRACT_ADDRESS")
    PRIVATE_KEY = os.getenv("PRIVATE_KEY")

    if not RPC_URL:
        print("❌ ROBINHOOD_RPC or RPC_URL not set in environment")
        return

    if not CONTRACT_ADDRESS:
        print("❌ CONTRACT_ADDRESS not set in environment")
        return

    if not PRIVATE_KEY:
        print("❌ PRIVATE_KEY not set in environment")
        return

    # Initialize bot with fallback RPC support
    bot = FlashSwapBot(RPC_URL, CONTRACT_ADDRESS, PRIVATE_KEY, RPC_URL_PUBLIC)

    # Get stats before
    try:
        stats = bot.get_stats()
        print(f"📊 Contract stats:")
        print(f"  Trades: {stats['trades']}")
        print(f"  Failures: {stats['failures']}")
        print(f"  Accumulated profit: {stats['accumulated_profit'] / 10**6:.2f} USDG")
    except Exception as e:
        print(f"⚠️ Could not get contract stats: {e}")

    # FIXED: Use dynamic sizing if amount not provided
    if args.amount is None:
        print("\n📊 Using dynamic trade sizing (2% of pool liquidity, $50-$250)...")
        amount = None  # Will be calculated in execute_trade
    else:
        amount = int(args.amount * 10**6)  # Convert to 6 decimals

    if args.dry_run:
        print("\n🔍 Dry run (simulation only)")
        if amount:
            profit = bot.estimate_profit(amount)
            print(f"  Amount: {amount / 10**6:.2f} USDG")
            print(f"  Estimated profit: {profit / 10**6:.2f} USDG")
        else:
            calculated_amount = bot.calculate_trade_size()
            profit = bot.estimate_profit(calculated_amount)
            print(f"  Calculated amount: {calculated_amount / 10**6:.2f} USDG")
            print(f"  Estimated profit: {profit / 10**6:.2f} USDG")
        print("  No transaction sent")
        return

    if args.execute:
        if amount:
            print(f"\n🚀 Executing trade for {amount / 10**6:.2f} USDG")
        else:
            print(f"\n🚀 Executing trade with dynamic sizing")
        tx_hash = bot.execute_trade("NVDA", amount)
        if tx_hash:
            print(f"✅ Trade complete: {tx_hash}")
        else:
            print("❌ Trade failed")
    else:
        print("\nℹ️  Dry run mode (use --execute to actually trade)")
        if amount:
            print(f"  Would execute {amount / 10**6:.2f} USDG trade")
        else:
            calculated_amount = bot.calculate_trade_size()
            print(f"  Would execute {calculated_amount / 10**6:.2f} USDG trade (dynamic sizing)")


if __name__ == "__main__":
    main()
