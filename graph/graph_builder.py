from dataclasses import dataclass
from typing import Dict, List
from discovery.pool_cache import Pool, PoolCache


@dataclass
class Edge:
    """Represents a trading edge between two tokens via a pool"""
    pool: Pool
    token_in: str
    token_out: str
    fee: int
    
    @property
    def fee_fraction(self) -> float:
        """Fee as a decimal (e.g., 0.003 for 0.3%)"""
        return self.fee / 1_000_000


class GraphBuilder:
    """Builds a directed weighted graph from pool cache"""
    
    def __init__(self, pool_cache: PoolCache):
        self.pool_cache = pool_cache
        self.graph: Dict[str, List[Edge]] = {}
    
    def build_graph(self, debug: bool = False) -> Dict[str, List[Edge]]:
        """
        Build graph from pool cache.
        Returns: {token_address: [Edge, ...]}
        """
        self.graph.clear()
        
        pools = self.pool_cache.get_all_pools()
        
        if debug:
            print(f"\n=== Graph Builder Debug ===")
            print(f"Total pools in cache: {len(pools)}")
        
        skipped_count = 0
        for pool in pools:
            if pool.liquidity == 0:
                skipped_count += 1
                if debug:
                    print(f"  Skipped {pool.token0[:6]}/{pool.token1[:6]} (liquidity=0)")
                continue  # Skip empty pools
            
            # Create bidirectional edges
            # token0 -> token1
            edge_0_to_1 = Edge(
                pool=pool,
                token_in=pool.token0,
                token_out=pool.token1,
                fee=pool.fee
            )
            
            # token1 -> token0
            edge_1_to_0 = Edge(
                pool=pool,
                token_in=pool.token1,
                token_out=pool.token0,
                fee=pool.fee
            )
            
            # Add to graph
            self._add_edge(pool.token0, edge_0_to_1)
            self._add_edge(pool.token1, edge_1_to_0)
        
        if debug:
            print(f"Skipped {skipped_count} pools with zero liquidity")
            print(f"Added {len(pools) - skipped_count} pools to graph")
            print(f"Graph has {len(self.graph)} unique tokens")
        
        return self.graph
    
    def _add_edge(self, token: str, edge: Edge):
        """Add edge to graph for a token"""
        token = token.lower()
        if token not in self.graph:
            self.graph[token] = []
        self.graph[token].append(edge)
    
    def get_edges(self, token: str) -> List[Edge]:
        """Get all outgoing edges from a token"""
        return self.graph.get(token.lower(), [])
    
    def get_all_tokens(self) -> List[str]:
        """Get all unique tokens in the graph"""
        return list(self.graph.keys())
    
    def get_graph(self) -> Dict[str, List[Edge]]:
        """Get the complete graph"""
        return self.graph
    
    def print_graph(self):
        """Print graph structure for debugging"""
        print("\n=== Token Graph ===")
        for token, edges in self.graph.items():
            print(f"\n{token}:")
            for edge in edges:
                print(f"  → {edge.token_out} (fee: {edge.fee/10000:.2f}%, pool: {edge.pool.address[:10]}...)")
