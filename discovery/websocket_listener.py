import asyncio
import json
from typing import Callable, Optional
from web3 import Web3
from web3.contract import Contract
from .pool_cache import PoolCache


class WebSocketListener:
    """
    Listens to blockchain events for real-time pool updates.
    Uses polling with eth_getLogs (compatible with RPCs that don't support eth_newFilter).
    """
    
    # Swap event signature: keccak256("Swap(address,address,int256,int256,uint160,uint128,int24)")
    SWAP_TOPIC = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
    
    def __init__(self, w3: Web3, pool_cache: PoolCache, poll_interval: float = 2.0):
        self.w3 = w3
        self.pool_cache = pool_cache
        self.is_running = False
        self.callbacks: list[Callable] = []
        self.poll_interval = poll_interval  # Seconds between polls
        self.last_block = None  # Last processed block number
        
        # Event signatures for Uniswap V3 pools
        self.pool_event_abi = [
            {
                "anonymous": False,
                "inputs": [
                    {"indexed": True, "name": "sender", "type": "address"},
                    {"indexed": True, "name": "recipient", "type": "address"},
                    {"indexed": False, "name": "amount0", "type": "int256"},
                    {"indexed": False, "name": "amount1", "type": "int256"},
                    {"indexed": True, "name": "sqrtPriceX96", "type": "uint160"},
                    {"indexed": True, "name": "liquidity", "type": "uint128"},
                    {"indexed": False, "name": "tick", "type": "int24"}
                ],
                "name": "Swap",
                "type": "event"
            },
            {
                "anonymous": False,
                "inputs": [
                    {"indexed": True, "name": "sender", "type": "address"},
                    {"indexed": True, "name": "owner", "type": "address"},
                    {"indexed": True, "name": "tickLower", "type": "int24"},
                    {"indexed": True, "name": "tickUpper", "type": "int24"},
                    {"indexed": False, "name": "amount", "type": "uint128"},
                    {"indexed": False, "name": "amount0", "type": "uint256"},
                    {"indexed": False, "name": "amount1", "type": "uint256"}
                ],
                "name": "Mint",
                "type": "event"
            },
            {
                "anonymous": False,
                "inputs": [
                    {"indexed": True, "name": "owner", "type": "address"},
                    {"indexed": True, "name": "tickLower", "type": "int24"},
                    {"indexed": True, "name": "tickUpper", "type": "int24"},
                    {"indexed": False, "name": "amount", "type": "uint128"},
                    {"indexed": False, "name": "amount0", "type": "uint256"},
                    {"indexed": False, "name": "amount1", "type": "uint256"}
                ],
                "name": "Burn",
                "type": "event"
            }
        ]
    
    def add_callback(self, callback: Callable):
        """Add callback function to be called on pool updates"""
        self.callbacks.append(callback)
    
    def _get_current_block(self) -> int:
        """Get current block number"""
        return self.w3.eth.block_number
    
    async def _poll_pool_events(self, pool_address: str):
        """
        Poll for events on a specific pool using eth_getLogs.
        This is compatible with RPCs that don't support eth_newFilter.
        """
        pool_address = Web3.to_checksum_address(pool_address)
        
        # Initialize last_block if not set
        if self.last_block is None:
            self.last_block = self._get_current_block()
            print(f"Starting from block {self.last_block}")
        
        print(f"Polling pool: {pool_address}")
        
        while self.is_running:
            try:
                current_block = self._get_current_block()
                
                if current_block <= self.last_block:
                    # No new blocks
                    await asyncio.sleep(self.poll_interval)
                    continue
                
                # Get logs for Swap events on this pool
                # Swap event topic
                swap_topic_bytes = bytes.fromhex(self.SWAP_TOPIC[2:])  # Remove '0x' prefix
                filter_params = {
                    'fromBlock': self.last_block + 1,
                    'toBlock': current_block,
                    'address': pool_address,
                    'topics': [swap_topic_bytes]
                }
                logs = self.w3.eth.get_logs(filter_params)
                
                # Process each swap event
                for log in logs:
                    await self._process_swap_log(pool_address, log)
                
                # Update last_block
                self.last_block = current_block
                
                # Wait before next poll
                await asyncio.sleep(self.poll_interval)
                
            except Exception as e:
                print(f"Error polling pool {pool_address}: {e}")
                await asyncio.sleep(5)
    
    async def _process_swap_log(self, pool_address: str, log):
        """Process a raw swap log entry"""
        try:
            # Decode the log data
            # Swap event: sender, recipient, amount0, amount1, sqrtPriceX96, liquidity, tick
            # Topics: [event_signature, sender (indexed), recipient (indexed), sqrtPriceX96 (indexed), liquidity (indexed)]
            
            if len(log['topics']) < 5:
                return  # Invalid log format
            
            # Extract indexed parameters from topics
            sender = '0x' + log['topics'][1].hex()[-40:]
            recipient = '0x' + log['topics'][2].hex()[-40:]
            
            # sqrtPriceX96 is uint160, stored in topics[3]
            sqrt_price_x96 = int(log['topics'][3].hex(), 16)
            
            # liquidity is uint128, stored in topics[4]
            liquidity = int(log['topics'][4].hex(), 16)
            
            # Decode non-indexed parameters from data
            data = log['data'].hex() if isinstance(log['data'], bytes) else log['data']
            if data.startswith('0x'):
                data = data[2:]
            
            # data contains: amount0 (int256) + amount1 (int256) + tick (int24)
            # Each is 32 bytes (64 hex chars)
            if len(data) >= 192:  # 3 * 64 hex chars
                amount0 = int(data[0:64], 16)
                if amount0 >= 2**255:
                    amount0 -= 2**256  # Convert to signed
                
                amount1 = int(data[64:128], 16)
                if amount1 >= 2**255:
                    amount1 -= 2**256  # Convert to signed
                
                tick = int(data[128:192], 16)
                if tick >= 2**23:
                    tick -= 2**24  # Convert to signed (int24)
            else:
                return  # Insufficient data
            
            # Update pool cache
            self.pool_cache.update_pool_state(pool_address, liquidity, sqrt_price_x96, tick)
            
            # Create event object for callbacks
            event = {
                'args': {
                    'sender': sender,
                    'recipient': recipient,
                    'amount0': amount0,
                    'amount1': amount1,
                    'sqrtPriceX96': sqrt_price_x96,
                    'liquidity': liquidity,
                    'tick': tick
                },
                'address': pool_address,
                'blockNumber': log['blockNumber'],
                'transactionHash': log['transactionHash'].hex() if isinstance(log['transactionHash'], bytes) else log['transactionHash']
            }
            
            # Notify callbacks
            for callback in self.callbacks:
                await callback('swap', pool_address, event)
            
            # Calculate price for logging
            q96 = 2**96
            price = (sqrt_price_x96 / q96) ** 2
            
            print(f"Swap on {pool_address[:10]}... | tick={tick} | liq={liquidity} | price={price:.6e}")
            
        except Exception as e:
            print(f"Error processing swap log: {e}")
    
    async def listen_to_pool(self, pool_address: str):
        """Listen to events for a specific pool (polling-based)"""
        await self._poll_pool_events(pool_address)
    
    async def listen_to_all_pools(self):
        """Listen to all pools in cache"""
        pools = self.pool_cache.get_all_pools()
        
        if not pools:
            print("No pools to listen to")
            return
        
        print(f"Starting to listen to {len(pools)} pools...")
        
        # Create tasks for all pools
        tasks = [self.listen_to_pool(pool.address) for pool in pools]
        await asyncio.gather(*tasks)
    
    def start(self):
        """Start the websocket listener"""
        self.is_running = True
        asyncio.run(self.listen_to_all_pools())
    
    def stop(self):
        """Stop the websocket listener"""
        self.is_running = False
