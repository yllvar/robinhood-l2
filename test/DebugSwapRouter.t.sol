// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

import "forge-std/Test.sol";
import "../contracts/FlashSwapArbitrage.sol";

contract DebugSwapRouterTest is Test {
    FlashSwapArbitrage arb;
    address owner = address(this);

    address constant USDG = 0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168;
    address constant NVDA = 0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC;

    address constant NVDA_005_POOL = 0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3;
    address constant NVDA_030_POOL = 0xB944cec30Bd4175855215D767ADC81F39e5f7E2B;

    function setUp() public {
        vm.createSelectFork("https://rpc.mainnet.chain.robinhood.com");

        arb = new FlashSwapArbitrage();
        vm.prank(owner);
        arb.transferOwnership(owner);
        arb.setExecutor(owner, true);

        deal(USDG, address(arb), 10 ether);
    }

    function test_FlashSwap_NVDA() public {
        console.log("=== TEST: Flash swap borrow USDG, swap USDG->NVDA via pool.swap directly ===");

        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](1);
        route[0] = FlashSwapArbitrage.SwapHop({
            tokenIn: USDG,
            tokenOut: NVDA,
            fee: 500,
            pool: NVDA_005_POOL,
            amountIn: 1 ether,
            minAmountOut: 1,
            sqrtPriceLimitX96: 0
        });

        try arb.executeFlashSwapArbitrage(
            NVDA_030_POOL,
            USDG,
            1 ether,
            route,
            0,
            block.timestamp + 600
        ) {
            console.log("SUCCESS!");
            console.log("arb NVDA balance:", IERC20(NVDA).balanceOf(address(arb)));
        } catch (bytes memory reason) {
            console.log("FAILED - reason length:", reason.length);
            if (reason.length > 0) {
                console.logBytes(reason);
            }
            revert("Flash swap failed");
        }
    }
}
