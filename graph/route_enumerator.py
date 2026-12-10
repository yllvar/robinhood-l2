from dataclasses import dataclass
from typing import List
from .graph_builder import Edge


@dataclass
class Route:
    """Represents a complete trading route"""
    edges: List[Edge]
    tokens: List[str]
    
    @property
    def start_token(self) -> str:
        return self.tokens[0] if self.tokens else None
    
    @property
    def end_token(self) -> str:
        return self.tokens[-1] if self.tokens else None
    
    @property
    def hop_count(self) -> int:
        return len(self.edges)
    
    @property
    def is_cycle(self) -> bool:
        """Check if route is a cycle (starts and ends at same token)"""
        return self.start_token == self.end_token if self.tokens else False
    
    def get_total_fee(self) -> int:
        """Get total fee across all hops (sum of individual fees)"""
        return sum(edge.fee for edge in self.edges)
    
    def get_pools(self) -> List:
        """Get all pools in the route"""
        return [edge.pool for edge in self.edges]


class RouteEnumerator:
    """Enumerates and manages trading routes"""
    
    def __init__(self):
        self.routes: List[Route] = []
    
    def add_route_from_edges(self, edges: List[Edge]) -> Route:
        """Create a Route from a list of edges"""
        if not edges:
            return None
        
        tokens = [edges[0].token_in]
        for edge in edges:
            tokens.append(edge.token_out)
        
        route = Route(edges=edges, tokens=tokens)
        self.routes.append(route)
        return route
    
    def enumerate_routes_from_paths(self, paths: List[List[Edge]]) -> List[Route]:
        """Convert list of paths to Route objects"""
        routes = []
        for path in paths:
            route = self.add_route_from_edges(path)
            if route:
                routes.append(route)
        return routes
    
    def filter_cycles(self, routes: List[Route]) -> List[Route]:
        """Filter routes to only include cycles"""
        return [route for route in routes if route.is_cycle]
    
    def filter_by_max_hops(self, routes: List[Route], max_hops: int) -> List[Route]:
        """Filter routes by maximum hop count"""
        return [route for route in routes if route.hop_count <= max_hops]
    
    def filter_by_min_liquidity(self, routes: List[Route], min_liquidity: int) -> List[Route]:
        """Filter routes by minimum liquidity across all pools"""
        filtered = []
        for route in routes:
            if all(edge.pool.liquidity >= min_liquidity for edge in route.edges):
                filtered.append(route)
        return filtered
    
    def sort_by_liquidity(self, routes: List[Route], descending: bool = True) -> List[Route]:
        """Sort routes by total liquidity"""
        def get_total_liquidity(route: Route) -> int:
            return sum(edge.pool.liquidity for edge in route.edges)
        
        return sorted(routes, key=get_total_liquidity, reverse=descending)
    
    def sort_by_hop_count(self, routes: List[Route], ascending: bool = True) -> List[Route]:
        """Sort routes by hop count"""
        return sorted(routes, key=lambda r: r.hop_count, reverse=not ascending)
    
    def has_duplicate_pools(self, route: Route) -> bool:
        """Check if route uses the same pool more than once"""
        pool_addresses = [edge.pool.address.lower() for edge in route.edges]
        return len(pool_addresses) != len(set(pool_addresses))
    
    def filter_unique_pools(self, routes: List[Route]) -> List[Route]:
        """Filter routes to only those that don't reuse pools"""
        return [route for route in routes if not self.has_duplicate_pools(route)]
