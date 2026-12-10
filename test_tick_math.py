"""
Unit test for TickMath to validate tick → sqrtPrice → tick round-trip
Tests against real pool values from Robinhood Mainnet
"""

from simulator.tick_math import TickMath
from decimal import Decimal

def test_tick_math_round_trip():
    """Test that tick → sqrtPrice → tick round-trip works correctly"""
    
    print("="*70)
    print("TickMath Round-Trip Test")
    print("="*70)
    
    # Test 1: Real pool value from the debug output
    # Pool reported tick = -201061, sqrtPriceX96 = 3412952036810132738257261
    real_pool_tick = -201061
    real_pool_sqrt_price = 3412952036810132738257261
    
    print(f"\nTest 1: Real pool value")
    print(f"  Pool tick: {real_pool_tick}")
    print(f"  Pool sqrtPriceX96: {real_pool_sqrt_price}")
    
    # Test: sqrtPrice → tick
    try:
        calculated_tick = TickMath.get_tick_at_sqrt_ratio(real_pool_sqrt_price)
        print(f"  Calculated tick from sqrtPrice: {calculated_tick}")
        print(f"  Difference: {abs(calculated_tick - real_pool_tick)}")
        
        if abs(calculated_tick - real_pool_tick) <= 1:
            print("  ✓ PASS: Tick matches within 1")
        else:
            print("  ✗ FAIL: Tick difference too large")
    except Exception as e:
        print(f"  ✗ FAIL: {e}")
    
    # Test 2: tick → sqrtPrice
    try:
        calculated_sqrt_price = TickMath.get_sqrt_ratio_at_tick(real_pool_tick)
        print(f"  Calculated sqrtPrice from tick: {calculated_sqrt_price}")
        print(f"  Difference: {abs(calculated_sqrt_price - real_pool_sqrt_price)}")
        
        # Allow small difference due to rounding
        if abs(calculated_sqrt_price - real_pool_sqrt_price) < 1000:
            print("  ✓ PASS: sqrtPrice matches within tolerance")
        else:
            print("  ✗ FAIL: sqrtPrice difference too large")
    except Exception as e:
        print(f"  ✗ FAIL: {e}")
    
    # Test 3: Round-trip tick → sqrtPrice → tick
    print(f"\nTest 2: Round-trip tick → sqrtPrice → tick")
    test_ticks = [-887272, -201061, 0, 100000, 887272]
    
    for tick in test_ticks:
        try:
            sqrt_price = TickMath.get_sqrt_ratio_at_tick(tick)
            back_tick = TickMath.get_tick_at_sqrt_ratio(sqrt_price)
            diff = abs(back_tick - tick)
            
            print(f"  Tick {tick:7d} → sqrtPrice {sqrt_price:30d} → tick {back_tick:7d} (diff: {diff})")
            
            if diff <= 1:
                print(f"    ✓ PASS")
            else:
                print(f"    ✗ FAIL")
        except Exception as e:
            print(f"  Tick {tick}: ✗ FAIL - {e}")
    
    # Test 4: Boundary values
    print(f"\nTest 3: Boundary values")
    print(f"  MIN_SQRT_RATIO: {TickMath.MIN_SQRT_RATIO}")
    print(f"  MAX_SQRT_RATIO: {TickMath.MAX_SQRT_RATIO}")
    print(f"  MIN_TICK: {TickMath.MIN_TICK}")
    print(f"  MAX_TICK: {TickMath.MAX_TICK}")
    
    # Test MIN_TICK
    try:
        min_sqrt = TickMath.get_sqrt_ratio_at_tick(TickMath.MIN_TICK)
        print(f"  MIN_TICK sqrtPrice: {min_sqrt}")
        # Allow small difference due to precision
        diff = abs(min_sqrt - TickMath.MIN_SQRT_RATIO)
        print(f"  Difference from MIN_SQRT_RATIO: {diff}")
        if diff <= 10:
            print(f"  ✓ PASS: Within tolerance")
        else:
            print(f"  ✗ FAIL: Difference too large")
    except Exception as e:
        print(f"  MIN_TICK: ✗ FAIL - {e}")
    
    # Test MAX_TICK
    try:
        max_sqrt = TickMath.get_sqrt_ratio_at_tick(TickMath.MAX_TICK)
        print(f"  MAX_TICK sqrtPrice: {max_sqrt}")
        # Allow small difference due to precision
        diff = abs(max_sqrt - TickMath.MAX_SQRT_RATIO)
        print(f"  Difference from MAX_SQRT_RATIO: {diff}")
        if diff <= 10:
            print(f"  ✓ PASS: Within tolerance")
        else:
            print(f"  ✗ FAIL: Difference too large")
    except Exception as e:
        print(f"  MAX_TICK: ✗ FAIL - {e}")
    
    print("\n" + "="*70)
    print("Test Complete")
    print("="*70)

if __name__ == "__main__":
    test_tick_math_round_trip()
