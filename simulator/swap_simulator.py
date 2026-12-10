from dataclasses import dataclass
from decimal import Decimal, getcontext
from typing import Optional
from .tick_math import TickMath
from .price_math import PriceMath

getcontext().prec = 78


@dataclass
class SwapResult:
    """Result of a simulated swap"""
    amount_out: int
    fee_paid: int
    price_impact: Decimal
    crossed_ticks: int
    final_tick: int
    final_sqrt_price_x96: int
    success: bool
    error: Optional[str] = None


class SwapSimulator:
    """
    Simulates Uniswap V3 swaps with accurate math
    Based on https://github.com/Uniswap/v3-core/blob/main/contracts/libraries/SwapMath.sol
    """
    
    def __init__(self):
        pass
    
    def simulate_swap(
        self,
        pool,
        amount_in: int,
        token_in: str,
        zero_for_one: Optional[bool] = None,
        debug: bool = False
    ) -> SwapResult:
        """
        Simulate a swap in a pool
        amount_in: amount of tokens to swap (in smallest unit)
        token_in: address of token being swapped in
        zero_for_one: if True, swapping token0 for token1; if False, token1 for token0
                     If None, auto-detect based on token_in
        """
        if debug:
            print(f"\n{'='*70}")
            print(f"SwapSimulator.simulate_swap() DEBUG")
            print(f"{'='*70}")
            print(f"Pool address: {pool.address}")
            print(f"Token0: {pool.token0}")
            print(f"Token1: {pool.token1}")
            print(f"Fee: {pool.fee} ({pool.fee/10000:.2f}%)")
            print(f"Liquidity: {pool.liquidity:,}")
            print(f"sqrtPriceX96: {pool.sqrtPriceX96}")
            print(f"Tick: {pool.tick}")
            print(f"Token0 decimals: {pool.token0_decimals}")
            print(f"Token1 decimals: {pool.token1_decimals}")
            print(f"Amount in: {amount_in}")
            print(f"Token in: {token_in}")
        
        try:
            if pool.liquidity == 0:
                if debug:
                    print(f"❌ Pool has no liquidity")
                return SwapResult(
                    amount_out=0,
                    fee_paid=0,
                    price_impact=Decimal(0),
                    crossed_ticks=0,
                    final_tick=pool.tick,
                    final_sqrt_price_x96=pool.sqrtPriceX96,
                    success=False,
                    error="Pool has no liquidity"
                )
            
            # Auto-determine swap direction
            if zero_for_one is None:
                zero_for_one = token_in.lower() == pool.token0.lower()
            
            if debug:
                print(f"Zero for one: {zero_for_one}")
            
            sqrt_price_current_x96 = pool.sqrtPriceX96
            liquidity = pool.liquidity
            fee = pool.fee
            
            if debug:
                print(f"sqrt_price_current_x96: {sqrt_price_current_x96}")
                print(f"liquidity: {liquidity}")
                print(f"fee: {fee}")
                print(f"TickMath.MIN_TICK: {TickMath.MIN_TICK}")
                print(f"TickMath.MAX_TICK: {TickMath.MAX_TICK}")
                print(f"TickMath.Q96: {TickMath.Q96}")
                print(f"TickMath.MIN_SQRT_RATIO: {TickMath.MIN_SQRT_RATIO}")
                print(f"TickMath.MAX_SQRT_RATIO: {TickMath.MAX_SQRT_RATIO}")
                print(f"Valid sqrtPriceX96 range: [{TickMath.MIN_SQRT_RATIO}, {TickMath.MAX_SQRT_RATIO}]")
            
            # Calculate fee amount
            fee_amount = (amount_in * fee) // 1_000_000
            amount_after_fee = amount_in - fee_amount
            
            if debug:
                print(f"Fee amount: {fee_amount}")
                print(f"Amount after fee: {amount_after_fee}")
            
            # Simulate the swap using simplified V3 math
            # For accurate simulation, we'd need to track tick crossings
            # This is a simplified version that assumes single tick
            
            if zero_for_one:
                # Swapping token0 for token1
                if debug:
                    print(f"Swapping token0 for token1")
                next_sqrt_price = self._get_next_sqrt_price(
                    sqrt_price_current_x96,
                    amount_after_fee,
                    liquidity,
                    zero_for_one=True
                )
                if debug:
                    print(f"Next sqrt price: {next_sqrt_price}")
                amount_out = self._get_amount1(
                    sqrt_ratio_a_x96=sqrt_price_current_x96,
                    sqrt_ratio_b_x96=next_sqrt_price,
                    liquidity=liquidity
                )
                final_sqrt_price_x96 = next_sqrt_price
            else:
                # Swapping token1 for token0
                if debug:
                    print(f"Swapping token1 for token0")
                next_sqrt_price = self._get_next_sqrt_price(
                    sqrt_price_current_x96,
                    amount_after_fee,
                    liquidity,
                    zero_for_one=False
                )
                if debug:
                    print(f"Next sqrt price: {next_sqrt_price}")
                amount_out = self._get_amount0(
                    sqrt_ratio_a_x96=next_sqrt_price,
                    sqrt_ratio_b_x96=sqrt_price_current_x96,
                    liquidity=liquidity
                )
                final_sqrt_price_x96 = next_sqrt_price
            
            if debug:
                print(f"Amount out: {amount_out}")
            
            # Calculate final tick
            if debug:
                print(f"Calculating final tick from sqrt_price_x96: {final_sqrt_price_x96}")
            final_tick = TickMath.get_tick_at_sqrt_ratio(final_sqrt_price_x96)
            
            if debug:
                print(f"Final tick: {final_tick}")
            
            # Calculate price impact
            price_before = PriceMath.get_price_from_sqrt_price_x96(
                sqrt_price_current_x96,
                pool.token0_decimals,
                pool.token1_decimals
            )
            price_after = PriceMath.get_price_from_sqrt_price_x96(
                final_sqrt_price_x96,
                pool.token0_decimals,
                pool.token1_decimals
            )
            
            if debug:
                print(f"Price before: {price_before}")
                print(f"Price after: {price_after}")
            
            if price_before > 0:
                price_impact = abs(price_after - price_before) / price_before
            else:
                price_impact = Decimal(0)
            
            # Count crossed ticks (simplified - assumes single tick)
            crossed_ticks = abs(final_tick - pool.tick)
            
            if debug:
                print(f"Crossed ticks: {crossed_ticks}")
                print(f"Price impact: {price_impact:.6%}")
                print(f"✓ Swap successful")
            
            return SwapResult(
                amount_out=amount_out,
                fee_paid=fee_amount,
                price_impact=price_impact,
                crossed_ticks=crossed_ticks,
                final_tick=final_tick,
                final_sqrt_price_x96=final_sqrt_price_x96,
                success=True
            )
            
        except Exception as e:
            if debug:
                print(f"❌ Exception in simulate_swap: {e}")
                import traceback
                traceback.print_exc()
            raise  # Re-raise instead of swallowing
    
    def _get_next_sqrt_price(
        self,
        sqrt_price_x96: int,
        amount_in: int,
        liquidity: int,
        zero_for_one: bool
    ) -> int:
        """
        Calculate the next sqrt price after a swap.
        Matches Uniswap V3 SqrtPriceMath.getNextSqrtPriceFromInput.
        
        zeroForOne: getNextSqrtPriceFromAmount0RoundingUp
            numerator1 = liquidity << 96 (= L * Q96)
            result = FullMath.mulDiv(numerator1, sqrtP, numerator1 / sqrtP + amount)
                   = sqrtP * L / (L + amount)
        zeroForOne=false: getNextSqrtPriceFromAmount1RoundingDown
            quotient = amount * Q96 / liquidity
            result = sqrtP + quotient
        """
        if liquidity == 0:
            return sqrt_price_x96
        
        q96 = Decimal(2 ** 96)
        sqrt_price = Decimal(sqrt_price_x96)
        liq = Decimal(liquidity)
        amount = Decimal(amount_in)
        
        if zero_for_one:
            # getNextSqrtPriceFromAmount0RoundingUp
            # numerator1 = L * Q96, product = amount * sqrtP
            # result = (numerator1 * sqrtP) / (numerator1 + product)
            numerator1 = liq * q96
            product = amount * sqrt_price
            denominator = numerator1 + product
            return int(numerator1 * sqrt_price / denominator)
        else:
            # getNextSqrtPriceFromAmount1RoundingDown
            # sqrtP_next = sqrtP + amount * Q96 / L
            quotient = amount * q96 / liq
            return int(sqrt_price + quotient)
    
    def _get_amount0(
        self,
        sqrt_ratio_a_x96: int,
        sqrt_ratio_b_x96: int,
        liquidity: int
    ) -> int:
        """
        Calculate amount0 for a given liquidity and price range.
        Matches Uniswap V3 SqrtPriceMath.getAmount0Delta.
        Formula: L * (sqrtB - sqrtA) / (sqrtA * sqrtB) where sqrt values are Q96-scaled.
        The Q96 factors cancel: (sqrtB_x96 - sqrtA_x96) / sqrtA_x96 * sqrtB_x96 gives raw amount.
        """
        if liquidity == 0:
            return 0
        
        if sqrt_ratio_a_x96 > sqrt_ratio_b_x96:
            sqrt_ratio_a_x96, sqrt_ratio_b_x96 = sqrt_ratio_b_x96, sqrt_ratio_a_x96
        
        q96 = Decimal(2 ** 96)
        sqrt_a = Decimal(sqrt_ratio_a_x96)
        sqrt_b = Decimal(sqrt_ratio_b_x96)
        liq = Decimal(liquidity)
        
        amount0 = liq * (sqrt_b - sqrt_a) / (sqrt_a * sqrt_b) * q96
        return int(amount0)
    
    def _get_amount1(
        self,
        sqrt_ratio_a_x96: int,
        sqrt_ratio_b_x96: int,
        liquidity: int
    ) -> int:
        """
        Calculate amount1 for a given liquidity and price range.
        Matches Uniswap V3 SqrtPriceMath.getAmount1Delta.
        Formula: L * |sqrtB - sqrtA| / Q96 where sqrt values are Q96-scaled.
        Uses absolute difference to handle both price increase and decrease.
        """
        if liquidity == 0:
            return 0
        
        q96 = Decimal(2 ** 96)
        sqrt_a = Decimal(sqrt_ratio_a_x96)
        sqrt_b = Decimal(sqrt_ratio_b_x96)
        liq = Decimal(liquidity)
        
        amount1 = liq * abs(sqrt_b - sqrt_a) / q96
        return int(amount1)
