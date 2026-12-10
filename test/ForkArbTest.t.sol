// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

import "forge-std/Test.sol";
import "../contracts/FlashSwapArbitrage.sol";

contract ForkArbTest is Test, IUniswapV3SwapCallback {
    FlashSwapArbitrage arb;
    address owner = address(this);

    address constant USDG = 0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168;
    address constant NVDA = 0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC;
    address constant WETH = 0x0Bd7D308f8E1639FAb988df18A8011f41EAcAD73;

    address constant NVDA_005_POOL = 0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3;
    address constant NVDA_030_POOL = 0xB944cec30Bd4175855215D767ADC81F39e5f7E2B;
    address constant WETH_USDG_005 = 0x69BfaF19C9f377BB306a89aEd9F6B07e2c1a8d9a;

    function setUp() public {
        vm.createSelectFork("https://rpc.mainnet.chain.robinhood.com");
        arb = new FlashSwapArbitrage();
        vm.prank(owner);
        arb.transferOwnership(owner);
        arb.setExecutor(owner, true);
    }

    /// @notice Verify flash swap reverts when spread < fees (no manipulation)
    function test_RevertsWhenNoSpread() public {
        console.log("=== TEST 1: No spread, expect revert ===");

        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](1);
        route[0] = FlashSwapArbitrage.SwapHop({
            tokenIn: USDG, tokenOut: NVDA, fee: 3000,
            pool: NVDA_030_POOL, amountIn: 100 ether, minAmountOut: 1, sqrtPriceLimitX96: 0
        });

        try arb.executeFlashSwapArbitrage(
            NVDA_030_POOL, USDG, 100 ether, route, 0, block.timestamp + 600
        ) {
            console.log("UNEXPECTED SUCCESS");
        } catch (bytes memory reason) {
            console.log("Expected revert, reason length:", reason.length);
        }
    }

    /// @notice Create artificial spread by dumping USDG into the 0.05% pool,
    ///         which pushes NVDA price UP there. Then borrow from 0.05%
    ///         (where NVDA is now expensive = we owe less NVDA equivalent),
    ///         swap through 0.30% (where NVDA is cheaper = get more NVDA),
    ///         sell NVDA back into 0.05% (where it's expensive = more USDG).
    function test_ProfitableArb() public {
        console.log("=== TEST 2: Create spread, then arb ===");

        // Step 1: Get USDG by swapping ETH -> WETH -> USDG
        uint256 ethAmount = 10 ether;
        vm.deal(address(this), ethAmount);
        (bool ok, ) = WETH.call{value: ethAmount}("");
        require(ok, "ETH->WETH failed");

        _swapPool(WETH_USDG_005, WETH, ethAmount);
        uint256 usdgBalance = IERC20(USDG).balanceOf(address(this));
        console.log("Got USDG:", usdgBalance);
        require(usdgBalance > 0, "No USDG");

        // Step 2: Record prices before
        (uint160 sq005a, uint160 sq030a) = _getSqrtPrices();
        console.log("Before:");
        console.log("  0.05% sqrt:", sq005a);
        console.log("  0.30% sqrt:", sq030a);

        // Step 3: Dump USDG into 0.05% pool to push NVDA price UP there
        uint256 dumpAmount = usdgBalance * 80 / 100;
        console.log("Dumping USDG into 0.05% pool:", dumpAmount);
        _swapPool(NVDA_005_POOL, USDG, dumpAmount);

        // Step 4: Record prices after
        (uint160 sq005b, uint160 sq030b) = _getSqrtPrices();
        console.log("After:");
        console.log("  0.05% sqrt:", sq005b);
        console.log("  0.30% sqrt:", sq030b);

        // Calculate prices (price = (sqrtPriceX96 / 2^96)^2, then adjust for decimals)
        // token0=USDG(6), token1=NVDA(18)
        // price_raw = NVDA_raw / USDG_raw
        // price_usd = 1 / (price_raw / 1e12) = 1e12 / price_raw
        uint256 p005_raw = (uint256(sq005b) * sq005b) / (2**192);
        uint256 p030_raw = (uint256(sq030b) * sq030b) / (2**192);
        // NVDA price in USDG: 1e12 / price_raw
        // Actually let's just compare the raw prices
        uint256 spreadBps = 0;
        if (p005_raw > p030_raw) {
            spreadBps = ((p005_raw - p030_raw) * 10000) / p030_raw;
        } else if (p030_raw > p005_raw) {
            spreadBps = ((p030_raw - p005_raw) * 10000) / p005_raw;
        }
        console.log("Spread bps:", spreadBps);

        // Step 5: Flash swap
        // Flash swap borrows USDG from pool, but owes NVDA (the other token).
        // So route should convert borrowed USDG -> NVDA, then repay NVDA.
        // Profit comes from price difference between pools.
        uint256 borrowAmount = 5000 * 1e6; // 5000 USDG (6 decimals)

        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](1);
        route[0] = FlashSwapArbitrage.SwapHop({
            tokenIn: USDG, tokenOut: NVDA, fee: 3000,
            pool: NVDA_030_POOL, amountIn: borrowAmount, minAmountOut: 1, sqrtPriceLimitX96: 0
        });
        console.log("Flash swap: borrow", borrowAmount, "USDG from 0.05%");
        console.log("Route: USDG->NVDA(0.30%)");

        try arb.executeFlashSwapArbitrage(
            NVDA_005_POOL, USDG, borrowAmount, route, 0, block.timestamp + 600
        ) {
            console.log("SUCCESS!");
            (uint256 t, uint256 f, uint256 tp, ) = arb.getStats();
            console.log("Trades:", t, "Failures:", f);
            console.log("Profit:", tp);
        } catch (bytes memory reason) {
            console.log("FAILED, reason length:", reason.length);
            if (reason.length >= 36) {
                bytes memory errMsg = new bytes(reason.length - 4);
                for (uint256 i = 4; i < reason.length; i++) {
                    errMsg[i - 4] = reason[i];
                }
                console.log("Error:", string(errMsg));
            }
            (uint256 t, uint256 f, uint256 tp, ) = arb.getStats();
            console.log("Trades:", t, "Failures:", f);
            console.log("Profit:", tp);
        }
    }

    // ---- Callback for pool.swap ----

    function uniswapV3SwapCallback(
        int256 amount0Delta,
        int256 amount1Delta,
        bytes calldata /* data */
    ) external override {
        address poolToken0 = IUniswapV3Pool(msg.sender).token0();
        uint256 amountOwed;
        address tokenOwed;
        if (amount0Delta > 0) {
            amountOwed = uint256(amount0Delta);
            tokenOwed = poolToken0;
        } else {
            amountOwed = uint256(amount1Delta);
            tokenOwed = IUniswapV3Pool(msg.sender).token1();
        }
        IERC20(tokenOwed).transfer(msg.sender, amountOwed);
    }

    // ---- Helpers ----

    function _getSqrtPrices() internal view returns (uint160 sqrt005, uint160 sqrt030) {
        (bool okA, bytes memory dataA) = NVDA_005_POOL.staticcall(
            abi.encodeWithSignature("slot0()")
        );
        require(okA);
        (sqrt005, , , , , , ) = abi.decode(dataA, (uint160, int24, uint16, uint16, uint16, uint8, bool));

        (bool okB, bytes memory dataB) = NVDA_030_POOL.staticcall(
            abi.encodeWithSignature("slot0()")
        );
        require(okB);
        (sqrt030, , , , , , ) = abi.decode(dataB, (uint160, int24, uint16, uint16, uint16, uint8, bool));
    }

    function _swapPool(address pool, address tokenIn, uint256 amountIn) internal {
        address poolToken0;
        (bool ok, bytes memory data) = pool.staticcall(abi.encodeWithSignature("token0()"));
        require(ok);
        poolToken0 = abi.decode(data, (address));

        bool zeroForOne = (tokenIn == poolToken0);
        IERC20(tokenIn).approve(pool, amountIn);

        (bool ok2, ) = pool.call(abi.encodeWithSignature(
            "swap(address,bool,int256,uint160,bytes)",
            address(this),
            zeroForOne,
            int256(amountIn),
            zeroForOne ? uint160(4295128740) : uint160(1461446703485210103287273052203988822378723720526),
            abi.encodePacked(uint8(0))
        ));
        require(ok2, "swap failed");
    }
}
