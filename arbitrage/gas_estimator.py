from decimal import Decimal
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from graph.route_enumerator import Route


class GasEstimator:
    """Estimates gas costs for arbitrage transactions"""
    
    # Gas costs in units (approximate values)
    GAS_COSTS = {
        'swap_base': 100000,  # Base gas for a swap
        'swap_per_hop': 50000,  # Additional gas per hop
        'flashloan': 150000,  # Gas for flashloan (if using)
        'approval': 50000,  # Gas for token approval (if needed)
        'overhead': 50000,  # Transaction overhead
    }
    
    def __init__(self, w3=None):
        self.w3 = w3
    
    def estimate_gas_for_route(self, route: 'Route') -> int:
        """
        Estimate gas cost for executing a route
        Returns gas in units
        """
        hop_count = route.hop_count
        
        gas = (
            self.GAS_COSTS['swap_base'] +
            (hop_count * self.GAS_COSTS['swap_per_hop']) +
            self.GAS_COSTS['overhead']
        )
        
        return gas
    
    def estimate_gas_cost(
        self,
        gas_units: int,
        gas_price_gwei: Optional[int] = None,
        token_price_usd: Optional[Decimal] = None
    ) -> int:
        """
        Estimate gas cost in token units
        If gas_price_gwei is provided, calculates actual cost
        Otherwise returns estimated cost in wei
        """
        if gas_price_gwei is None:
            # Return gas in wei (assuming 1 gwei as default)
            return gas_units * 1_000_000_000
        
        # Convert gwei to wei
        gas_price_wei = gas_price_gwei * 1_000_000_000
        
        # Calculate cost in wei
        cost_wei = gas_units * gas_price_wei
        
        # If token price is provided, convert to token units
        if token_price_usd is not None and token_price_usd > 0:
            # This is a simplified conversion
            # In practice, you'd need the ETH/USD price and token decimals
            eth_price_usd = Decimal(2000)  # Placeholder ETH price
            cost_usd = Decimal(cost_wei) / Decimal(1e18) * eth_price_usd
            cost_token = cost_usd / token_price_usd
            return int(cost_token)
        
        return cost_wei
    
    async def get_current_gas_price(self) -> int:
        """Get current gas price from network"""
        if self.w3 is None:
            return 20  # Default to 20 gwei
        
        try:
            gas_price = self.w3.eth.gas_price
            return gas_price // 1_000_000_000  # Convert to gwei
        except Exception:
            return 20  # Fallback to 20 gwei
