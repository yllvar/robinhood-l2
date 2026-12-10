from dataclasses import dataclass
from typing import Optional
from datetime import datetime
import threading


@dataclass
class Pool:
    """Represents a Uniswap V3 pool with all relevant metadata"""
    address: str
    token0: str
    token1: str
    fee: int
    tick_spacing: int
    liquidity: int
    sqrtPriceX96: int
    tick: int
    token0_decimals: int = 18
    token1_decimals: int = 18
    last_updated: datetime = None
    
    def __post_init__(self):
        if self.last_updated is None:
            self.last_updated = datetime.utcnow()
    
    def update_state(self, liquidity: int, sqrtPriceX96: int, tick: int):
        """Update pool state from blockchain events"""
        self.liquidity = liquidity
        self.sqrtPriceX96 = sqrtPriceX96
        self.tick = tick
        self.last_updated = datetime.utcnow()
    
    def get_token_pair(self) -> tuple[str, str]:
        """Return ordered token pair"""
        return (self.token0, self.token1)
    
    def contains_token(self, token_address: str) -> bool:
        """Check if pool contains a specific token"""
        return token_address.lower() in (self.token0.lower(), self.token1.lower())
    
    def get_other_token(self, token_address: str) -> Optional[str]:
        """Get the other token in the pair"""
        if token_address.lower() == self.token0.lower():
            return self.token1
        elif token_address.lower() == self.token1.lower():
            return self.token0
        return None


class PoolCache:
    """Thread-safe cache for pool metadata and state"""
    
    def __init__(self):
        self._pools: dict[str, Pool] = {}
        self._lock = threading.RLock()
    
    def add_pool(self, pool: Pool):
        """Add or update a pool in the cache"""
        with self._lock:
            self._pools[pool.address.lower()] = pool
    
    def get_pool(self, address: str) -> Optional[Pool]:
        """Get a pool by address"""
        with self._lock:
            return self._pools.get(address.lower())
    
    def get_pools_by_token(self, token_address: str) -> list[Pool]:
        """Get all pools containing a specific token"""
        with self._lock:
            return [
                pool for pool in self._pools.values()
                if pool.contains_token(token_address)
            ]
    
    def get_all_pools(self) -> list[Pool]:
        """Get all cached pools"""
        with self._lock:
            return list(self._pools.values())
    
    def update_pool_state(self, address: str, liquidity: int, sqrtPriceX96: int, tick: int):
        """Update pool state from blockchain events"""
        with self._lock:
            pool = self._pools.get(address.lower())
            if pool:
                pool.update_state(liquidity, sqrtPriceX96, tick)
    
    def remove_pool(self, address: str):
        """Remove a pool from cache"""
        with self._lock:
            self._pools.pop(address.lower(), None)
    
    def clear(self):
        """Clear all pools from cache"""
        with self._lock:
            self._pools.clear()
    
    def __len__(self) -> int:
        with self._lock:
            return len(self._pools)
