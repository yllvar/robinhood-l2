from typing import List, Optional
from dataclasses import dataclass
from graph.route_enumerator import Route
from graph.graph_builder import Edge
from simulator.swap_simulator import SwapSimulator, SwapResult


@dataclass
class CycleSimulation:
    """Result of simulating a complete arbitrage cycle"""
    route: Route
    initial_amount: int
    final_amount: int
    swap_results: List[SwapResult]
    success: bool
    error: Optional[str] = None


class CycleDetector:
    """Detects and simulates arbitrage cycles"""
    
    def __init__(self, swap_simulator: SwapSimulator):
        self.swap_simulator = swap_simulator
    
    def simulate_cycle(
        self,
        route: Route,
        initial_amount: int,
        start_token: str,
        debug: bool = False
    ) -> CycleSimulation:
        """
        Simulate a complete arbitrage cycle
        Returns the result of executing the route
        """
        if not route.is_cycle:
            return CycleSimulation(
                route=route,
                initial_amount=initial_amount,
                final_amount=0,
                swap_results=[],
                success=False,
                error="Route is not a cycle"
            )
        
        current_amount = initial_amount
        current_token = start_token.lower()
        swap_results = []
        
        if debug:
            print(f"\n{'='*70}")
            print(f"Cycle Route: {' → '.join([t[:6] for t in route.tokens])}")
            print(f"{'='*70}")
            print(f"Initial Amount: {initial_amount}")
        
        for i, edge in enumerate(route.edges):
            # Determine swap direction
            token_in = current_token
            zero_for_one = token_in.lower() == edge.pool.token0.lower()
            
            # Simulate swap
            result = self.swap_simulator.simulate_swap(
                pool=edge.pool,
                amount_in=current_amount,
                token_in=token_in,
                zero_for_one=zero_for_one,
                debug=debug
            )
            
            if debug:
                print(f"\nHop {i+1}:")
                print(f"  Pool: {edge.pool.address[:10]}... ({edge.pool.token0[:6]}/{edge.pool.token1[:6]})")
                print(f"  Fee: {edge.pool.fee/10000:.2f}%")
                print(f"  Liquidity: {edge.pool.liquidity:,}")
                print(f"  Input: {current_amount} {token_in[:6]}")
                print(f"  Output: {result.amount_out} {edge.token_out[:6]}")
                print(f"  Fee Paid: {result.fee_paid}")
                print(f"  Price Impact: {result.price_impact:.6%}")
                print(f"  Crossed Ticks: {result.crossed_ticks}")
            
            swap_results.append(result)
            
            if not result.success:
                if debug:
                    print(f"\n❌ Swap failed at hop {i+1}: {result.error}")
                return CycleSimulation(
                    route=route,
                    initial_amount=initial_amount,
                    final_amount=current_amount,
                    swap_results=swap_results,
                    success=False,
                    error=f"Swap failed at hop {i+1}: {result.error}"
                )
            
            # Update amount and token
            current_amount = result.amount_out
            current_token = edge.token_out.lower()
        
        if debug:
            gross_profit = current_amount - initial_amount
            print(f"\n{'='*70}")
            print(f"Final Amount: {current_amount}")
            print(f"Gross Profit: {gross_profit:+,.0f}")
            print(f"{'='*70}")
        
        # Verify we returned to start token
        if current_token != start_token.lower():
            return CycleSimulation(
                route=route,
                initial_amount=initial_amount,
                final_amount=current_amount,
                swap_results=swap_results,
                success=False,
                error=f"Did not return to start token. Expected {start_token}, got {current_token}"
            )
        
        return CycleSimulation(
            route=route,
            initial_amount=initial_amount,
            final_amount=current_amount,
            swap_results=swap_results,
            success=True
        )
    
    def find_profitable_cycles(
        self,
        routes: List[Route],
        initial_amount: int,
        start_token: str,
        min_profit: int = 0,
        debug: bool = False
    ) -> List[CycleSimulation]:
        """
        Find all profitable cycles from a list of routes
        Returns list of successful cycle simulations with profit >= min_profit
        """
        profitable_cycles = []
        
        for i, route in enumerate(routes):
            if not route.is_cycle:
                continue
            
            if debug:
                print(f"\n{'='*70}")
                print(f"Cycle #{i+1}")
                print(f"{'='*70}")
            
            simulation = self.simulate_cycle(route, initial_amount, start_token, debug=debug)
            
            if simulation.success:
                profit = simulation.final_amount - simulation.initial_amount
                if debug:
                    print(f"✓ Cycle successful. Profit: {profit:+,.0f}")
                if profit >= min_profit:
                    profitable_cycles.append(simulation)
            else:
                if debug:
                    print(f"✗ Cycle failed: {simulation.error}")
        
        # Sort by profit descending
        profitable_cycles.sort(key=lambda x: x.final_amount - x.initial_amount, reverse=True)
        
        return profitable_cycles
