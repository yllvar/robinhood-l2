from decimal import Decimal, getcontext

getcontext().prec = 78


class PriceMath:
    """Price conversion for Uniswap V3 pools.

    price (human units of token1 per token0) =
        (sqrtPriceX96 / 2**96)**2 * 10**(token0_decimals - token1_decimals)
    """

    Q96 = 2**96

    @staticmethod
    def get_price_from_sqrt_price_x96(
        sqrt_price_x96: int,
        token0_decimals: int,
        token1_decimals: int,
    ) -> Decimal:
        if sqrt_price_x96 <= 0:
            return Decimal(0)
        sqrt_price = Decimal(sqrt_price_x96) / Decimal(PriceMath.Q96)
        price = sqrt_price**2
        price = price * (Decimal(10) ** (token0_decimals - token1_decimals))
        return price

    @staticmethod
    def get_sqrt_price_x96_from_price(
        price: Decimal,
        token0_decimals: int,
        token1_decimals: int,
    ) -> int:
        if price <= 0:
            raise ValueError("price must be > 0")
        adjusted = price / (Decimal(10) ** (token0_decimals - token1_decimals))
        return int(adjusted.sqrt() * Decimal(PriceMath.Q96))
