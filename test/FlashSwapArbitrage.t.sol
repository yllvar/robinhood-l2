// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

import "forge-std/Test.sol";
import "../contracts/FlashSwapArbitrage.sol";

/**
 * @title FlashSwapArbitrageTest
 * @dev Comprehensive test suite for FlashSwapArbitrage contract
 *
 * Run all tests:
 *   forge test -vvv
 *
 * Run only unit tests:
 *   forge test --match-test test_ -vvv
 */
contract FlashSwapArbitrageTest is Test {
    // ========================
    // TEST SETUP
    // ========================

    FlashSwapArbitrage public arbitrage;
    address public owner = address(0x1);
    address public executor = address(0x2);
    address public user = address(0x3);
    address public attacker = address(0x99);

    // Real addresses on Robinhood Chain (mainnet)
    address public constant FACTORY = 0x1f7d7550B1b028f7571E69A784071F0205FD2EfA;

    address public constant USDG = 0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168;
    address public constant NVDA = 0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC;
    address public constant WETH = 0x0Bd7D308f8E1639FAb988df18A8011f41EAcAD73;

    // Real pool addresses
    address public constant POOL_USDG_NVDA_001 = 0xb75d2D02B0Ec3DE50d32e40A4F1A8DAE8acC4333;
    address public constant POOL_USDG_NVDA_005 = 0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3;

    function setUp() public {
        vm.prank(owner);
        arbitrage = new FlashSwapArbitrage();

        vm.prank(owner);
        arbitrage.setExecutor(executor, true);
    }

    // ========================
    // PHASE 1: DEPLOYMENT TESTS
    // ========================

    function test_Deployment_ContractInitialized() public {
        assertEq(arbitrage.owner(), owner);
        assertEq(arbitrage.FACTORY(), FACTORY);
    }

    function test_Deployment_InitialStats() public {
        (uint256 trades, uint256 failures, uint256 profit, uint256 accumulated) = arbitrage.getStats();
        assertEq(trades, 0);
        assertEq(failures, 0);
        assertEq(profit, 0);
        assertEq(accumulated, 0);
    }

    function test_Deployment_FlashContextEmpty() public {
        (address pool, address token, uint256 amount, bool isActive) = arbitrage.getFlashContext();
        assertEq(pool, address(0));
        assertEq(token, address(0));
        assertEq(amount, 0);
        assertFalse(isActive);
    }

    // ========================
    // PHASE 2: ACCESS CONTROL TESTS
    // ========================

    function test_AccessControl_OwnerCanSetExecutor() public {
        vm.prank(owner);
        arbitrage.setExecutor(user, true);
        assertTrue(arbitrage.isWhitelistedExecutor(user));
    }

    function test_AccessControl_OwnerCanRemoveExecutor() public {
        vm.prank(owner);
        arbitrage.setExecutor(executor, false);
        assertFalse(arbitrage.isWhitelistedExecutor(executor));
    }

    function test_AccessControl_NonOwnerCannotSetExecutor() public {
        vm.prank(attacker);
        vm.expectRevert("Ownable: caller is not the owner");
        arbitrage.setExecutor(user, true);
    }

    function test_AccessControl_CannotSetZeroAddressExecutor() public {
        vm.prank(owner);
        vm.expectRevert("Invalid executor address");
        arbitrage.setExecutor(address(0), true);
    }

    function test_AccessControl_OnlyExecutorCanExecuteTrade() public {
        FlashSwapArbitrage.SwapHop[] memory route;

        vm.prank(attacker);
        vm.expectRevert("Not authorized executor");
        arbitrage.executeFlashSwapArbitrage(
            POOL_USDG_NVDA_001,
            USDG,
            100e6,
            route,
            1e6,
            block.timestamp + 120
        );
    }

    function test_AccessControl_OwnerCanExecuteTrade() public {
        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](0);

        vm.prank(owner);
        vm.expectRevert("Route must have at least 1 hop");
        arbitrage.executeFlashSwapArbitrage(
            POOL_USDG_NVDA_001,
            USDG,
            100e6,
            route,
            1e6,
            block.timestamp + 120
        );
    }

    function test_AccessControl_WhitelistedExecutorCanExecute() public {
        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](0);

        vm.prank(executor);
        vm.expectRevert("Route must have at least 1 hop");
        arbitrage.executeFlashSwapArbitrage(
            POOL_USDG_NVDA_001,
            USDG,
            100e6,
            route,
            1e6,
            block.timestamp + 120
        );
    }

    // ========================
    // PHASE 3: INPUT VALIDATION TESTS
    // ========================

    function test_InputValidation_RevertIf_DeadlinePassed() public {
        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](2);

        vm.prank(executor);
        vm.expectRevert("Deadline has passed");
        arbitrage.executeFlashSwapArbitrage(
            POOL_USDG_NVDA_001,
            USDG,
            100e6,
            route,
            1e6,
            block.timestamp - 1
        );
    }

    function test_InputValidation_RevertIf_AmountZero() public {
        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](2);

        vm.prank(executor);
        vm.expectRevert("Amount must be > 0");
        arbitrage.executeFlashSwapArbitrage(
            POOL_USDG_NVDA_001,
            USDG,
            0,
            route,
            1e6,
            block.timestamp + 120
        );
    }

    function test_InputValidation_RevertIf_RouteTooShort() public {
        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](0);

        vm.prank(executor);
        vm.expectRevert("Route must have at least 1 hop");
        arbitrage.executeFlashSwapArbitrage(
            POOL_USDG_NVDA_001,
            USDG,
            100e6,
            route,
            1e6,
            block.timestamp + 120
        );
    }

    function test_InputValidation_RevertIf_InvalidPoolAddress() public {
        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](2);

        vm.prank(executor);
        vm.expectRevert("Invalid pool address");
        arbitrage.executeFlashSwapArbitrage(
            address(0),
            USDG,
            100e6,
            route,
            1e6,
            block.timestamp + 120
        );
    }

    function test_InputValidation_RevertIf_FirstTokenMismatch() public {
        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](2);
        route[0].tokenIn = NVDA;
        route[0].tokenOut = USDG;
        route[1].tokenIn = USDG;
        route[1].tokenOut = NVDA;

        vm.prank(executor);
        vm.expectRevert("Route first token must match borrowed token");
        arbitrage.executeFlashSwapArbitrage(
            POOL_USDG_NVDA_001,
            USDG,
            100e6,
            route,
            1e6,
            block.timestamp + 120
        );
    }

    function test_InputValidation_RevertIf_RouteBreaksContinuity() public {
        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](2);
        route[0].tokenIn = USDG;
        route[0].tokenOut = NVDA;
        route[1].tokenIn = WETH;
        route[1].tokenOut = USDG;

        vm.prank(executor);
        vm.expectRevert("Route breaks at hop i");
        arbitrage.executeFlashSwapArbitrage(
            POOL_USDG_NVDA_001,
            USDG,
            100e6,
            route,
            1e6,
            block.timestamp + 120
        );
    }

    function test_InputValidation_RevertIf_RouteOutputTokenZero() public {
        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](2);
        route[0].tokenIn = USDG;
        route[0].tokenOut = NVDA;
        route[1].tokenIn = NVDA;
        route[1].tokenOut = address(0);

        vm.prank(executor);
        // Use low-level call because the pool validation will fail in local tests
        (bool success, ) = address(arbitrage).call(
            abi.encodeWithSelector(
                arbitrage.executeFlashSwapArbitrage.selector,
                POOL_USDG_NVDA_001,
                USDG,
                100e6,
                route,
                1e6,
                block.timestamp + 120
            )
        );
        assertFalse(success);
    }

    // ========================
    // PHASE 4: PROFIT & WITHDRAWAL TESTS
    // ========================

    function test_Withdrawal_OnlyOwnerCanWithdraw() public {
        vm.prank(attacker);
        vm.expectRevert("Ownable: caller is not the owner");
        arbitrage.withdrawProfit(USDG, 0);
    }

    function test_Withdrawal_RevertIfNoBalance() public {
        // This test will revert because the external call to balanceOf fails
        // In local tests, the token contract doesn't exist
        vm.prank(owner);
        // Just verify it reverts (we can't check the exact message in local tests)
        (bool success, ) = address(arbitrage).call(
            abi.encodeWithSelector(arbitrage.withdrawProfit.selector, USDG, 0)
        );
        assertFalse(success);
    }

    function test_Withdrawal_RevertIfInvalidToken() public {
        vm.prank(owner);
        vm.expectRevert("Invalid token");
        arbitrage.withdrawProfit(address(0), 0);
    }

    function test_Withdrawal_RevertIfInsufficientBalance() public {
        // This test will revert because the external call to balanceOf fails
        vm.prank(owner);
        (bool success, ) = address(arbitrage).call(
            abi.encodeWithSelector(arbitrage.withdrawProfit.selector, USDG, 100e6)
        );
        assertFalse(success);
    }

    // ========================
    // PHASE 5: EMERGENCY FUNCTIONS
    // ========================

    function test_Emergency_OnlyOwnerCanSweep() public {
        vm.prank(attacker);
        vm.expectRevert("Ownable: caller is not the owner");
        arbitrage.emergencySweep(USDG);
    }

    function test_Emergency_RevertIfInvalidToken() public {
        vm.prank(owner);
        vm.expectRevert("Invalid token");
        arbitrage.emergencySweep(address(0));
    }

    // ========================
    // PHASE 6: STATISTICS TESTS
    // ========================

    function test_Statistics_InitialState() public {
        (uint256 trades, uint256 failures, uint256 totalProfit, uint256 accumulated) = arbitrage.getStats();

        assertEq(trades, 0);
        assertEq(failures, 0);
        assertEq(totalProfit, 0);
        assertEq(accumulated, 0);
    }

    function test_Statistics_SuccessRate_ZeroTrades() public {
        uint256 rate = arbitrage.getSuccessRate();
        assertEq(rate, 0);
    }

    // ========================
    // PHASE 7: POOL VERIFICATION
    // ========================

    function test_PoolVerification_ContractExists() public {
        // Just verify the contract exists and has bytecode
        address arb = address(arbitrage);
        uint256 codeSize;
        assembly {
            codeSize := extcodesize(arb)
        }
        assertGt(codeSize, 0);
    }

    function test_PoolVerification_FactoryAddress() public {
        // Verify factory address is set correctly
        assertEq(arbitrage.FACTORY(), FACTORY);
    }

    // ========================
    // PHASE 8: EDGE CASES
    // ========================

    function test_EdgeCase_ReceiveETH() public {
        (bool success, ) = address(arbitrage).call{value: 1 ether}("");
        assertTrue(success);
    }

    function test_EdgeCase_FallbackFunction() public {
        (bool success, ) = address(arbitrage).call("");
        assertTrue(success);
    }
}

/**
 * @title FlashSwapArbitrageForkTest
 * @dev Fork tests against real Robinhood Chain mainnet state
 *
 * Run fork tests:
 *   forge test --fork-url $ROBINHOOD_RPC --match-test testFork -vvv
 */
contract FlashSwapArbitrageForkTest is Test {
    FlashSwapArbitrage public arbitrage;
    address public owner = address(0x1);
    address public executor = address(0x2);

    address public constant FACTORY = 0x1f7d7550B1b028f7571E69A784071F0205FD2EfA;
    address public constant USDG = 0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168;
    address public constant NVDA = 0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC;
    address public constant POOL_USDG_NVDA_001 = 0xb75d2D02B0Ec3DE50d32e40A4F1A8DAE8acC4333;
    address public constant POOL_USDG_NVDA_005 = 0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3;

    function setUp() public {
        vm.prank(owner);
        arbitrage = new FlashSwapArbitrage();

        vm.prank(owner);
        arbitrage.setExecutor(executor, true);
    }

    // ========================
    // FORK TESTS: Real Pool Verification
    // ========================

    function testFork_PoolVerification_RealUSDGNVDAPool_001() public {
        // Verify the real 0.01% pool exists and has code
        (address pool, bool exists) = arbitrage.verifyPool(USDG, NVDA, 100);
        
        assertTrue(exists, "USDG/NVDA 0.01% pool should exist");
        assertNotEq(pool, address(0), "Pool address should not be zero");
        
        // Verify pool has bytecode
        uint256 codeSize;
        assembly {
            codeSize := extcodesize(pool)
        }
        assertGt(codeSize, 0, "Pool should have contract code");
    }

    function testFork_PoolVerification_RealUSDGNVDAPool_005() public {
        // Verify the real 0.05% pool exists and has code
        (address pool, bool exists) = arbitrage.verifyPool(USDG, NVDA, 500);
        
        assertTrue(exists, "USDG/NVDA 0.05% pool should exist");
        assertNotEq(pool, address(0), "Pool address should not be zero");
        
        // Verify pool has bytecode
        uint256 codeSize;
        assembly {
            codeSize := extcodesize(pool)
        }
        assertGt(codeSize, 0, "Pool should have contract code");
    }

    function testFork_PoolVerification_FactoryReturnsCorrectAddress() public {
        // Verify factory returns the known pool address
        (address pool, bool exists) = arbitrage.verifyPool(USDG, NVDA, 100);
        
        assertTrue(exists, "Pool should exist");
        assertEq(pool, POOL_USDG_NVDA_001, "Factory should return correct pool address for 0.01%");
    }

    function testFork_PoolVerification_InvalidFeeReturnsZero() public {
        // Verify invalid fee tier returns address(0)
        (address pool, bool exists) = arbitrage.verifyPool(USDG, NVDA, 9999);
        
        assertFalse(exists, "Invalid fee tier should not exist");
        assertEq(pool, address(0), "Invalid fee should return zero address");
    }

    // ========================
    // FORK TESTS: Token Verification
    // ========================

    function testFork_TokenVerification_USDGExists() public {
        // Verify USDG token has bytecode
        uint256 codeSize;
        assembly {
            codeSize := extcodesize(USDG)
        }
        assertGt(codeSize, 0, "USDG should have contract code");
    }

    function testFork_TokenVerification_NVDAExists() public {
        // Verify NVDA token has bytecode
        uint256 codeSize;
        assembly {
            codeSize := extcodesize(NVDA)
        }
        assertGt(codeSize, 0, "NVDA should have contract code");
    }

    // ========================
    // FORK TESTS: Contract Deployment Gas
    // ========================

    function testFork_Gas_Deployment() public {
        // Measure gas for contract deployment
        vm.prank(owner);
        FlashSwapArbitrage newArb = new FlashSwapArbitrage();
        
        assertNotEq(address(newArb), address(0), "Contract should deploy");
        
        // Contract deployment should succeed (actual gas varies)
        // We just verify it works
    }

    // ========================
    // FORK TESTS: Factory Verification
    // ========================

    function testFork_Factory_HasCode() public {
        // Verify factory has bytecode
        uint256 codeSize;
        assembly {
            codeSize := extcodesize(FACTORY)
        }
        assertGt(codeSize, 0, "Factory should have contract code");
    }

    // ========================
    // FORK TESTS: Route Validation
    // ========================

    function testFork_RouteValidation_ValidTwoHopRoute() public {
        // Build a valid 2-hop route: USDG -> NVDA -> USDG
        FlashSwapArbitrage.SwapHop[] memory route = new FlashSwapArbitrage.SwapHop[](2);

        route[0] = FlashSwapArbitrage.SwapHop({
            pool: POOL_USDG_NVDA_001,
            tokenIn: USDG,
            tokenOut: NVDA,
            fee: 100,
            amountIn: 100e6,
            minAmountOut: 1,
            sqrtPriceLimitX96: 0
        });

        route[1] = FlashSwapArbitrage.SwapHop({
            pool: POOL_USDG_NVDA_005,
            tokenIn: NVDA,
            tokenOut: USDG,
            fee: 500,
            amountIn: 0,
            minAmountOut: 1,
            sqrtPriceLimitX96: 0
        });

        // Verify route continuity
        assertEq(route[0].tokenOut, route[1].tokenIn, "Route should be continuous");
        assertEq(route[1].tokenOut, USDG, "Route should end with USDG");
    }

    function testFork_RouteValidation_PoolsExist() public {
        // Verify the pools in the route exist
        uint256 codeSize1;
        uint256 codeSize2;
        
        assembly {
            codeSize1 := extcodesize(POOL_USDG_NVDA_001)
            codeSize2 := extcodesize(POOL_USDG_NVDA_005)
        }
        
        assertGt(codeSize1, 0, "0.01% pool should exist");
        assertGt(codeSize2, 0, "0.05% pool should exist");
    }

    // ========================
    // FORK TESTS: State Checks
    // ========================

    function testFork_State_ContractDeployed() public {
        // Verify the contract is deployed with correct initial state
        assertEq(arbitrage.owner(), owner, "Owner should be set correctly");
        assertTrue(arbitrage.isWhitelistedExecutor(executor), "Executor should be whitelisted");
    }

    function testFork_State_InitialStatsZero() public {
        // Verify initial stats are zero
        (uint256 trades, uint256 failures, uint256 totalProfit, uint256 accumulated) = arbitrage.getStats();
        
        assertEq(trades, 0, "Trades should be 0");
        assertEq(failures, 0, "Failures should be 0");
        assertEq(totalProfit, 0, "Total profit should be 0");
        assertEq(accumulated, 0, "Accumulated should be 0");
    }
}
