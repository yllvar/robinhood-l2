from typing import List
from graph.route_enumerator import Route


class FeeEstimator:
    """Estimates trading fees for arbitrage routes"""
    
    def __init__(self):
        pass
    
    def estimate_total_fees(self, route: Route, amount: int) -> int:
        """
        Estimate total fees for a route
        This is a simplified calculation - actual fees depend on swap amounts
        """
        total_fee = 0
        
        for edge in route.edges:
            # Fee is in basis points (e.g., 3000 = 0.3%)
            fee_fraction = edge.fee / 1_000_000
            fee = amount * fee_fraction
            total_fee += fee
        
        return total_fee
    
    def estimate_fee_per_hop(self, route: Route, amount: int) -> List[int]:
        """
        Estimate fees for each hop in the route
        Returns list of fees for each hop
        """
        fees = []
        
        for edge in route.edges:
            fee_fraction = edge.fee / 1_000_000
            fee = amount * fee_fraction
            fees.append(fee)
        
        return fees
    
    def get_average_fee(self, route: Route) -> float:
        """Get average fee percentage across all hops"""
        if not route.edges:
            return 0.0
        
        total_fee = sum(edge.fee for edge in route.edges)
        avg_fee = total_fee / len(route.edges)
        
        return avg_fee / 10000  # Convert to percentage
