from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, TYPE_CHECKING
from .cycle_detector import CycleSimulation
from .gas_estimator import GasEstimator
from .fee_estimator import FeeEstimator

if TYPE_CHECKING:
    from graph.route_enumerator import Route


@dataclass
class Opportunity:
    """Represents a complete arbitrage opportunity"""
    route: 'Route'
    gross_profit: int
    net_profit: int
    gas_cost: int
    total_fees: int
    slippage_cost: int
    roi: Decimal
    execution_price: Decimal
    confidence: float
    initial_amount: int
    final_amount: int
    
    @property
    def is_profitable(self) -> bool:
        return self.net_profit > 0
    
    def __str__(self) -> str:
        return (
            f"Opportunity(route_hops={self.route.hop_count}, "
            f"gross_profit={self.gross_profit}, "
            f"net_profit={self.net_profit}, "
            f"roi={self.roi:.4%})"
        )


class ProfitCalculator:
    """Calculates complete profit metrics for arbitrage opportunities"""
    
    def __init__(self, gas_estimator: GasEstimator, fee_estimator: FeeEstimator):
        self.gas_estimator = gas_estimator
        self.fee_estimator = fee_estimator
    
    def calculate_opportunity(
        self,
        simulation: CycleSimulation,
        gas_price_gwei: Optional[int] = None,
        token_price_usd: Optional[Decimal] = None,
        include_gas: bool = True,
        include_slippage: bool = True
    ) -> Opportunity:
        """
        Calculate complete opportunity metrics from a cycle simulation
        """
        route = simulation.route
        initial_amount = simulation.initial_amount
        final_amount = simulation.final_amount
        
        # Calculate gross profit (already includes all swap fees in the simulation)
        gross_profit = final_amount - initial_amount
        
        # Estimate gas cost (optional for debugging)
        if include_gas:
            gas_estimate = self.gas_estimator.estimate_gas_for_route(route)
            # Gas cost comes back in wei; convert to USDG raw (6 decimals)
            # Robinhood Chain: ~0.064 gwei, ETH ~$3500, USDG ~$1
            current_gas_price_gwei = 0.0641
            eth_price_usd = 3500
            gas_cost_wei = gas_estimate * current_gas_price_gwei * 1_000_000_000
            gas_cost_usd = float(gas_cost_wei) / 1e18 * eth_price_usd
            gas_cost = int(gas_cost_usd * 1e6)  # Convert to USDG raw
        else:
            gas_cost = 0
        
        # Calculate net profit (fees already embedded in gross_profit)
        net_profit = gross_profit - gas_cost
        
        # Calculate ROI
        if initial_amount > 0:
            roi = Decimal(net_profit) / Decimal(initial_amount)
        else:
            roi = Decimal(0)
        
        # Calculate execution price
        if initial_amount > 0:
            execution_price = Decimal(final_amount) / Decimal(initial_amount)
        else:
            execution_price = Decimal(1)
        
        # Calculate confidence based on liquidity and price impact
        total_liquidity = sum(edge.pool.liquidity for edge in route.edges)
        avg_price_impact = Decimal(0)
        if simulation.swap_results:
            # Use average price impact from swap results
            impacts = [result.price_impact for result in simulation.swap_results]
            avg_price_impact = Decimal(sum(impacts) / len(impacts))
        liq_fraction = Decimal(min(1.0, total_liquidity / (initial_amount * 100)))
        price_impact_factor = Decimal(1) - avg_price_impact
        confidence = float(liq_fraction * price_impact_factor)
        confidence = max(0.0, min(1.0, confidence))
        
        return Opportunity(
            route=route,
            gross_profit=gross_profit,
            net_profit=net_profit,
            gas_cost=gas_cost,
            total_fees=0,  # Fees embedded in gross_profit
            slippage_cost=0,  # Slippage embedded in gross_profit
            roi=roi,
            execution_price=execution_price,
            confidence=confidence,
            initial_amount=initial_amount,
            final_amount=final_amount
        )
    
    def filter_profitable_opportunities(
        self,
        opportunities: list[Opportunity],
        min_profit: int = 0,
        min_roi: Decimal = Decimal(0),
        min_confidence: float = 0.0
    ) -> list[Opportunity]:
        """Filter opportunities by minimum criteria"""
        filtered = []
        
        for opp in opportunities:
            if opp.net_profit >= min_profit and opp.roi >= min_roi and opp.confidence >= min_confidence:
                filtered.append(opp)
        
        return filtered
