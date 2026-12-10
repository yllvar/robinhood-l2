from typing import List, Dict, Set, Optional
from .graph_builder import Edge


class GraphSearch:
    """Search algorithms for finding paths in the token graph"""
    
    def __init__(self, graph: Dict[str, List[Edge]]):
        self.graph = graph
    
    def find_paths(
        self,
        start_token: str,
        end_token: str,
        max_hops: int = 4,
        min_liquidity: int = 0
    ) -> List[List[Edge]]:
        """
        Find all paths from start_token to end_token up to max_hops
        Returns list of paths, where each path is a list of edges
        """
        start_token = start_token.lower()
        end_token = end_token.lower()
        
        if start_token not in self.graph:
            return []
        
        paths = []
        visited_tokens: Set[str] = set()
        
        self._dfs(
            current_token=start_token,
            end_token=end_token,
            current_path=[],
            visited_tokens=visited_tokens,
            max_hops=max_hops,
            min_liquidity=min_liquidity,
            paths=paths
        )
        
        return paths
    
    def _dfs(
        self,
        current_token: str,
        end_token: str,
        current_path: List[Edge],
        visited_tokens: Set[str],
        max_hops: int,
        min_liquidity: int,
        paths: List[List[Edge]]
    ):
        """Depth-first search for paths"""
        if len(current_path) > max_hops:
            return
        
        if current_token == end_token and current_path:
            paths.append(current_path.copy())
            return
        
        for edge in self.graph.get(current_token, []):
            # Skip if liquidity too low
            if edge.pool.liquidity < min_liquidity:
                continue
            
            # Skip if already visited
            if edge.token_out.lower() in visited_tokens:
                continue
            
            # Add to path and continue
            current_path.append(edge)
            visited_tokens.add(edge.token_out.lower())
            
            self._dfs(
                current_token=edge.token_out.lower(),
                end_token=end_token,
                current_path=current_path,
                visited_tokens=visited_tokens,
                max_hops=max_hops,
                min_liquidity=min_liquidity,
                paths=paths
            )
            
            # Backtrack
            current_path.pop()
            visited_tokens.remove(edge.token_out.lower())
    
    def find_cycles(
        self,
        start_token: str,
        max_hops: int = 4,
        min_liquidity: int = 0
    ) -> List[List[Edge]]:
        """
        Find all cycles starting and ending at start_token
        Returns list of cycles, where each cycle is a list of edges
        
        Key improvement: Track both visited tokens AND visited pools.
        This allows routes that use different pools for the same token pair
        (cross-pool arbitrage) while preventing reuse of the same pool.
        """
        start_token = start_token.lower()
        
        if start_token not in self.graph:
            return []
        
        cycles = []
        visited_tokens: Set[str] = {start_token}
        visited_pools: Set[str] = set()  # Track pool addresses separately
        
        self._dfs_cycle(
            current_token=start_token,
            start_token=start_token,
            current_path=[],
            visited_tokens=visited_tokens,
            visited_pools=visited_pools,
            max_hops=max_hops,
            min_liquidity=min_liquidity,
            cycles=cycles
        )
        
        return cycles
    
    def _dfs_cycle(
        self,
        current_token: str,
        start_token: str,
        current_path: List[Edge],
        visited_tokens: Set[str],
        visited_pools: Set[str],
        max_hops: int,
        min_liquidity: int,
        cycles: List[List[Edge]]
    ):
        """
        Depth-first search for cycles.
        
        Key improvement: Track both visited tokens AND visited pools.
        This allows routes that use different pools for the same token pair
        (cross-pool arbitrage) while preventing reuse of the same pool.
        """
        if len(current_path) > max_hops:
            return
        
        if current_token == start_token and current_path:
            cycles.append(current_path.copy())
            return
        
        for edge in self.graph.get(current_token, []):
            # Skip if liquidity too low
            if edge.pool.liquidity < min_liquidity:
                continue
            
            pool_addr = edge.pool.address.lower()
            
            # Skip if already used this exact pool (prevents pool reuse)
            if pool_addr in visited_pools:
                continue
            
            # Allow returning to start_token, but skip other visited tokens
            # This enables cross-pool arbitrage through different pools
            if edge.token_out.lower() in visited_tokens and edge.token_out.lower() != start_token:
                continue
            
            # Add to path and continue
            current_path.append(edge)
            visited_tokens.add(edge.token_out.lower())
            visited_pools.add(pool_addr)
            
            self._dfs_cycle(
                current_token=edge.token_out.lower(),
                start_token=start_token,
                current_path=current_path,
                visited_tokens=visited_tokens,
                visited_pools=visited_pools,
                max_hops=max_hops,
                min_liquidity=min_liquidity,
                cycles=cycles
            )
            
            # Backtrack
            current_path.pop()
            visited_tokens.remove(edge.token_out.lower())
            visited_pools.remove(pool_addr)
