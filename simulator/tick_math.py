from decimal import Decimal, getcontext
import math

# Set very high precision for Uniswap V3 calculations
getcontext().prec = 200


class TickMath:
    """
    Uniswap V3 tick math utilities.
    Based on https://github.com/Uniswap/v3-core/blob/main/contracts/libraries/TickMath.sol
    Uses high-precision decimal arithmetic to avoid floating-point errors.
    """
    
    # Constants from Uniswap V3 TickMath.sol
    MIN_TICK = -887272
    MAX_TICK = 887272
    Q96 = 2 ** 96
    Q128 = 2 ** 128
    
    # MIN_SQRT_RATIO and MAX_SQRT_RATIO from Uniswap V3 TickMath.sol
    # These are the actual Q64.96 bounds
    MIN_SQRT_RATIO = 4295128739
    MAX_SQRT_RATIO = 1461446703485210103287273052203988822378723970341
    
    @staticmethod
    def get_sqrt_ratio_at_tick(tick: int) -> int:
        """
        Calculate sqrt(1.0001^tick) * 2^96
        Returns the sqrtPriceX96 for a given tick
        Uses high-precision decimal arithmetic
        """
        if not (TickMath.MIN_TICK <= tick <= TickMath.MAX_TICK):
            raise ValueError(f"Tick {tick} out of range [{TickMath.MIN_TICK}, {TickMath.MAX_TICK}]")
        
        # Use natural logarithm with high precision
        # sqrt(1.0001^tick) = 1.0001^(tick/2)
        # ln(sqrt(1.0001^tick)) = (tick/2) * ln(1.0001)
        # sqrt(1.0001^tick) = exp((tick/2) * ln(1.0001))
        
        ln_1_0001 = Decimal('1.0001').ln()
        exponent = Decimal(tick) / Decimal(2) * ln_1_0001
        ratio = exponent.exp()
        
        # Multiply by 2^96
        sqrt_price_x96 = ratio * Decimal(TickMath.Q96)
        
        # Convert to integer (floor)
        return int(sqrt_price_x96)
    
    @staticmethod
    def get_tick_at_sqrt_ratio(sqrt_price_x96: int) -> int:
        """
        Calculate the tick from sqrtPriceX96
        Uses high-precision decimal arithmetic
        """
        if sqrt_price_x96 < TickMath.MIN_SQRT_RATIO or sqrt_price_x96 > TickMath.MAX_SQRT_RATIO:
            raise ValueError(f"sqrt_price_x96 out of range [{TickMath.MIN_SQRT_RATIO}, {TickMath.MAX_SQRT_RATIO}]")
        
        # Convert to decimal and divide by 2^96
        sqrt_price = Decimal(sqrt_price_x96) / Decimal(TickMath.Q96)
        
        # Calculate tick from sqrt price
        # tick = 2 * log_1.0001(sqrt_price)
        # log_1.0001(x) = ln(x) / ln(1.0001)
        ln_sqrt_price = sqrt_price.ln()
        ln_1_0001 = Decimal('1.0001').ln()
        
        tick = int(Decimal(2) * ln_sqrt_price / ln_1_0001)
        
        # Clamp to valid range
        tick = max(TickMath.MIN_TICK, min(TickMath.MAX_TICK, tick))
        
        return tick
    
    @staticmethod
    def tick_to_price(tick: int, token0_decimals: int = 18, token1_decimals: int = 18) -> Decimal:
        """
        Convert tick to price (token1/token0)
        Adjusts for token decimals
        """
        sqrt_price_x96 = TickMath.get_sqrt_ratio_at_tick(tick)
        sqrt_price = Decimal(sqrt_price_x96) / Decimal(TickMath.Q96)
        
        # price = sqrt_price^2
        price = sqrt_price ** 2
        
        # Adjust for decimals
        decimal_adjustment = Decimal(10) ** (token0_decimals - token1_decimals)
        price = price * decimal_adjustment
        
        return price
    
    @staticmethod
    def price_to_tick(price: Decimal, token0_decimals: int = 18, token1_decimals: int = 18) -> int:
        """
        Convert price (token1/token0) to tick
        Adjusts for token decimals
        """
        # Adjust for decimals
        decimal_adjustment = Decimal(10) ** (token0_decimals - token1_decimals)
        price_adjusted = price / decimal_adjustment
        
        # sqrt_price = sqrt(price)
        sqrt_price = price_adjusted.sqrt()
        
        # sqrt_price_x96 = sqrt_price * 2^96
        sqrt_price_x96 = int(sqrt_price * Decimal(TickMath.Q96))
        
        return TickMath.get_tick_at_sqrt_ratio(sqrt_price_x96)
