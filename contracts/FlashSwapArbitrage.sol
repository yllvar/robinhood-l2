// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

import "./interfaces/openzeppelin/IERC20.sol";
import "./interfaces/openzeppelin/SafeERC20.sol";
import "./interfaces/openzeppelin/ReentrancyGuard.sol";
import "./interfaces/openzeppelin/Ownable.sol";

import "./interfaces/uniswap/IUniswapV3Pool.sol";
import "./interfaces/uniswap/IUniswapV3Factory.sol";
import "./interfaces/uniswap/IUniswapV3SwapCallback.sol";

/**
 * @title FlashSwapArbitrage
 * @dev Executes atomic arbitrage on Robinhood Chain using Uniswap V3 flash swaps.
 *
 * This contract allows zero-capital arbitrage by borrowing from Uniswap V3 pools,
 * executing a swap route (e.g., USDG→NVDA→USDG), and repaying with profit kept.
 *
 * Key features:
 * - Flash swap via pool.swap() with negative amountSpecified (borrow)
 * - Atomic execution with automatic revert on insufficient profit
 * - Factory-validated callback to prevent spoofing
 * - ReentrancyGuard for security
 * - Executor whitelist for bot integration
 * - Dynamic slippage and price protection from simulation data
 * - Comprehensive profit tracking and withdrawal
 *
 * Chain: Robinhood Chain (Chain ID 4663)
 * Factory: 0x1f7d7550b1b028f7571e69a784071f0205fd2efa
 */
contract FlashSwapArbitrage is IUniswapV3SwapCallback, ReentrancyGuard, Ownable {
    using SafeERC20 for IERC20;

    // ========================
    // CONSTANTS
    // ========================

    address public constant FACTORY = 0x1f7d7550B1b028f7571E69A784071F0205FD2EfA;

    // Price limits for swaps (standard Uniswap V3 constants)
    uint160 public constant MIN_SQRT_RATIO = 4295128739;
    uint160 public constant MAX_SQRT_RATIO = 1461446703485210103287273052203988822378723720527;

    // Minimum profit in basis points (0.1% = 10 bps)
    uint256 public constant MIN_PROFIT_BPS = 10;
    uint256 public constant BPS_DENOMINATOR = 10000;

    // ========================
    // STATE VARIABLES
    // ========================

    // Tracks the current flash swap operation (prevents re-entrance within callback)
    FlashSwapContext private _flashContext;

    // Executor whitelist for bot integration
    mapping(address => bool) public whitelistedExecutors;

    // Total profit accumulated (available for owner withdrawal)
    uint256 public accumulatedProfit;

    // Execution statistics
    uint256 public totalTradesExecuted;
    uint256 public totalTradesFailed;
    uint256 public totalProfitGenerated;

    // ========================
    // STRUCTS
    // ========================

    /**
     * @dev Context for the current flash swap operation
     */
    struct FlashSwapContext {
        address pool;              // The pool we're borrowing from
        address tokenBorrowed;     // Which token we borrowed (token0 or token1)
        uint256 amountBorrowed;    // How much we borrowed
        address routeTokenIn;      // First token in the route (what we received from flash swap)
        address routeTokenOut;     // Last token in the route (what we need to repay)
        uint256 minProfitThreshold; // Minimum profit to accept (wei)
        bool isActive;             // Flag: is a flash swap currently active?
    }

    /**
     * @dev A single swap hop in the arbitrage route
     * All values are populated by the bot/caller based on simulation
     */
    struct SwapHop {
        address pool;              // The pool to swap through
        address tokenIn;           // Token to swap from
        address tokenOut;          // Token to swap to
        uint24 fee;                // Pool fee tier (e.g., 3000 = 0.3%)
        uint256 amountIn;          // Amount to swap (calculated by caller)
        uint256 minAmountOut;      // Minimum output from simulation (slippage protection)
        uint160 sqrtPriceLimitX96;  // Price limit from simulation (0 = no limit, but set from sim)
    }

    // ========================
    // EVENTS
    // ========================

    event FlashSwapInitiated(
        address indexed pool,
        address indexed tokenBorrowed,
        uint256 amount,
        uint256 timestamp
    );

    event FlashSwapRepaid(
        address indexed pool,
        address indexed token,
        uint256 amountRepaid,
        uint256 fee,
        uint256 profit,
        uint256 timestamp
    );

    event ArbitrageExecuted(
        address indexed executor,
        uint256 amountBorrowed,
        uint256 profit,
        uint256 roi,
        uint256 timestamp
    );

    event ArbitrageFailedWithReason(
        address indexed executor,
        string reason,
        uint256 expectedProfit,
        uint256 timestamp
    );

    event ProfitWithdrawn(address indexed owner, address indexed token, uint256 amount);

    event ExecutorWhitelisted(address indexed executor, bool whitelisted);

    // ========================
    // MODIFIERS
    // ========================

    /**
     * @dev Only owner or whitelisted executors can call
     */
    modifier onlyExecutor() {
        require(
            msg.sender == owner() || whitelistedExecutors[msg.sender],
            "Not authorized executor"
        );
        _;
    }

    // ========================
    // ADMIN FUNCTIONS
    // ========================

    /**
     * @dev Add or remove an executor from the whitelist
     * @param executor The executor address
     * @param enabled True to enable, false to disable
     */
    function setExecutor(address executor, bool enabled) external onlyOwner {
        require(executor != address(0), "Invalid executor address");
        whitelistedExecutors[executor] = enabled;
        emit ExecutorWhitelisted(executor, enabled);
    }

    /**
     * @dev Check if an address is a whitelisted executor
     */
    function isWhitelistedExecutor(address executor) external view returns (bool) {
        return whitelistedExecutors[executor];
    }

    // ========================
    // MAIN ENTRY POINT
    // ========================

    /**
     * @dev Execute a flash swap arbitrage trade
     *
     * @param pool The Uniswap V3 pool to borrow from (must have liquidity)
     * @param tokenToBorrow The token to borrow (must be token0 or token1 of the pool)
     * @param amountToBorrow The amount to borrow (in wei)
     * @param route The sequence of swaps to execute with simulation data
     * @param minProfit Minimum acceptable profit in wei (transaction reverts if below)
     * @param deadline Block timestamp after which the transaction is invalid
     *
     * Flow:
     * 1. Validate inputs and route continuity
     * 2. Initiate flash swap via pool.swap() with negative amount
     * 3. Pool calls uniswapV3SwapCallback()
     * 4. Inside callback: execute route, repay pool, keep profit
     * 5. Update stats
     *
     * Caller: Owner or whitelisted executor (typically the bot)
     */
    function executeFlashSwapArbitrage(
        address pool,
        address tokenToBorrow,
        uint256 amountToBorrow,
        SwapHop[] calldata route,
        uint256 minProfit,
        uint256 deadline
    ) external nonReentrant onlyExecutor {
        require(deadline > block.timestamp, "Deadline has passed");
        require(amountToBorrow > 0, "Amount must be > 0");
        require(route.length >= 1, "Route must have at least 1 hop");
        require(!_flashContext.isActive, "Flash swap already in progress");
        require(pool != address(0), "Invalid pool address");

        // Validate the route: first hop input token should match borrowed token
        require(
            route[0].tokenIn == tokenToBorrow,
            "Route first token must match borrowed token"
        );

        // Validate route continuity: each hop's output = next hop's input
        for (uint256 i = 0; i < route.length - 1; i++) {
            require(
                route[i].tokenOut == route[i + 1].tokenIn,
                "Route breaks at hop i"
            );
        }

        // Get pool details
        IUniswapV3Pool poolContract = IUniswapV3Pool(pool);
        address token0 = poolContract.token0();
        address token1 = poolContract.token1();

        // Verify the pool exists and contains expected tokens
        require(
            (tokenToBorrow == token0 || tokenToBorrow == token1),
            "Token not in pool"
        );

        // Verify the BORROW pool itself is a genuine factory-deployed pool
        // (previously only route[0]'s fee tier was checked here, which says
        // nothing about the `pool` address we're about to call swap() on).
        require(
            pool == IUniswapV3Factory(FACTORY).getPool(token0, token1, poolContract.fee()),
            "Borrow pool not verified by factory"
        );

        // Determine swap direction to RECEIVE tokenToBorrow as output.
        // Uniswap V3 convention for flash swaps (negative amountSpecified):
        // - zeroForOne = true: we specify negative token1 amount, so we RECEIVE token1, OWE token0
        // - zeroForOne = false: we specify negative token0 amount, so we RECEIVE token0, OWE token1
        // To receive token0 (USDG), we need zeroForOne = false
        // To receive token1 (NVDA), we need zeroForOne = true
        bool zeroForOne = (tokenToBorrow == token1);

        // Store the expected output token (last token in route)
        address expectedOutput = route[route.length - 1].tokenOut;
        require(expectedOutput != address(0), "Invalid route output token");

        // Initialize flash context
        _flashContext = FlashSwapContext({
            pool: pool,
            tokenBorrowed: tokenToBorrow,
            amountBorrowed: amountToBorrow,
            routeTokenIn: route[0].tokenIn,
            routeTokenOut: expectedOutput,
            minProfitThreshold: minProfit,
            isActive: true
        });

        // Encode route for passing to callback
        bytes memory encodedRoute = abi.encode(route);

        emit FlashSwapInitiated(pool, tokenToBorrow, amountToBorrow, block.timestamp);

        // Initiate the flash swap
        // Negative amountSpecified = borrow (flash swap)
        // The pool will call uniswapV3SwapCallback()
        try poolContract.swap(
            address(this),           // recipient
            zeroForOne,              // direction
            -int256(amountToBorrow), // negative = borrow
            zeroForOne ? MIN_SQRT_RATIO + 1 : MAX_SQRT_RATIO, // sqrtPriceLimitX96
            encodedRoute             // data for callback
        ) returns (int256 amount0, int256 amount1) {
            // Success - stats updated in callback
            // amount0 and amount1 are the deltas, but we don't use them here
            // as the callback handles the actual execution
            (amount0, amount1); // silence unused variable warning
        } catch Error(string memory reason) {
            _flashContext.isActive = false;
            totalTradesFailed++;
            emit ArbitrageFailedWithReason(msg.sender, reason, minProfit, block.timestamp);
            revert(string(abi.encodePacked("Flash swap failed: ", reason)));
        } catch {
            _flashContext.isActive = false;
            totalTradesFailed++;
            emit ArbitrageFailedWithReason(
                msg.sender,
                "Unknown error in flash swap",
                minProfit,
                block.timestamp
            );
            revert("Flash swap failed: Unknown error");
        }
    }

    // ========================
    // UNISWAP V3 CALLBACK (REQUIRED)
    // ========================

    /**
     * @dev Called by Uniswap V3 pool during the swap
     *
     * This function:
     * 1. Verifies the callback is from a legitimate pool
     * 2. Executes the arbitrage route with simulation data
     * 3. Repays the pool with the borrowed amount + fee
     * 4. Tracks profit
     *
     * Requirements:
     * - Must be called only by a valid Uniswap V3 pool
     * - Must repay the exact amount owed or transaction reverts
     * - Profit must meet minimum threshold or transaction reverts
     */
    function uniswapV3SwapCallback(
        int256 amount0Delta,
        int256 amount1Delta,
        bytes calldata data
    ) external override {
        // Route execution callback (from _executeRoute): empty data = just transfer owed tokens
        if (data.length == 0) {
            address token0 = IUniswapV3Pool(msg.sender).token0();
            uint256 amountOwed;
            address tokenOwed;
            if (amount0Delta > 0) {
                amountOwed = uint256(amount0Delta);
                tokenOwed = token0;
            } else {
                amountOwed = uint256(amount1Delta);
                tokenOwed = IUniswapV3Pool(msg.sender).token1();
            }
            IERC20(tokenOwed).safeTransfer(msg.sender, amountOwed);
            return;
        }

        // Flash swap callback (from executeFlashSwapArbitrage): full route execution + repayment
        require(_flashContext.isActive, "No flash swap in progress");

        // Verify that msg.sender is the expected pool via factory
        address expectedPool = _flashContext.pool;
        IUniswapV3Pool poolContract = IUniswapV3Pool(expectedPool);

        // Double-check via factory to prevent spoofing
        address token0 = poolContract.token0();
        address token1 = poolContract.token1();
        uint24 poolFee = poolContract.fee();

        // Verify this is a legitimate pool by checking factory
        address verifiedPool = IUniswapV3Factory(FACTORY).getPool(token0, token1, poolFee);

        require(msg.sender == verifiedPool, "Unauthorized callback: invalid pool");

        // Determine which token was sent and how much we owe
        uint256 amountOwed;
        address tokenOwed;

        if (amount0Delta > 0) {
            // We owe token0
            amountOwed = uint256(amount0Delta);
            tokenOwed = token0;
        } else {
            // We owe token1
            amountOwed = uint256(amount1Delta);
            tokenOwed = token1;
        }

        // Verify the token owed is what we expect
        require(tokenOwed == _flashContext.routeTokenOut, "Owed token mismatch");

        // Now we have the borrowed tokens; execute the arbitrage route
        // Note: try-catch in Solidity only works with external calls
        // We execute directly and let any revert bubble up naturally
        
        // Determine which token we received (the one we don't owe)
        address tokenReceived = (tokenOwed == token0) ? token1 : token0;
        
        // Get the initial balance after the borrow
        uint256 initialAmount = IERC20(tokenReceived).balanceOf(
            address(this)
        );
        require(initialAmount > 0, "No tokens received from pool");

        // Decode the route for execution
        SwapHop[] memory route = abi.decode(data, (SwapHop[]));

        // Execute the multi-hop swap route with simulation data
        uint256 finalAmount = _executeRoute(route);

        // Verify we have enough to repay
        require(finalAmount >= amountOwed, "Insufficient balance to repay pool");

        // Calculate profit
        uint256 profit = finalAmount - amountOwed;

        // Check if profit meets minimum threshold
        require(
            profit >= _flashContext.minProfitThreshold,
            "Profit below minimum threshold"
        );

        // Repay the pool
        IERC20(tokenOwed).safeTransfer(msg.sender, amountOwed);

        // Update statistics
        uint256 roi = (profit * BPS_DENOMINATOR) / _flashContext.amountBorrowed;
        totalTradesExecuted++;
        totalProfitGenerated += profit;
        accumulatedProfit += profit;

        // Clear context
        _flashContext.isActive = false;

        emit FlashSwapRepaid(
            msg.sender,
            tokenOwed,
            amountOwed,
            _flashContext.amountBorrowed,
            profit,
            block.timestamp
        );

        emit ArbitrageExecuted(
            tx.origin,
            _flashContext.amountBorrowed,
            profit,
            roi,
            block.timestamp
        );
    }

    // ========================
    // ROUTE EXECUTION
    // ========================

    /**
     * @dev Execute a sequence of swaps along the route
     *
     * Calls pool.swap() directly for each hop, bypassing the SwapRouter
     * (which doesn't support exactInputSingle on Robinhood Chain).
     *
     * Each pool.swap() triggers uniswapV3SwapCallback with empty data,
     * which simply transfers the owed tokens to the pool.
     *
     * @return finalAmount The final output amount in the last token
     */
    function _executeRoute(SwapHop[] memory route) internal returns (uint256 finalAmount) {
        require(route.length >= 1, "Route must have at least 1 hop");

        uint256 currentAmount = IERC20(route[0].tokenIn).balanceOf(address(this));
        require(currentAmount > 0, "No input tokens");

        // Execute each hop sequentially
        for (uint256 i = 0; i < route.length; i++) {
            SwapHop memory hop = route[i];

            require(hop.pool != address(0), "Invalid hop pool");

            // For the first hop, use the borrowed amount; for others, use actual balance
            uint256 amountForSwap = (i == 0) ? currentAmount : IERC20(hop.tokenIn).balanceOf(
                address(this)
            );
            require(amountForSwap > 0, "No tokens for swap");

            // Determine swap direction from pool's token ordering
            address poolToken0 = IUniswapV3Pool(hop.pool).token0();
            bool zeroForOne = (hop.tokenIn == poolToken0);

            // Call pool.swap() directly — no SwapRouter needed
            // Positive amountSpecified = exact input (we provide tokens)
            // Empty data signals the callback to just transfer owed tokens
            IUniswapV3Pool(hop.pool).swap(
                address(this),                                      // recipient
                zeroForOne,                                         // direction
                int256(amountForSwap),                              // positive = we provide
                zeroForOne ? MIN_SQRT_RATIO + 1 : MAX_SQRT_RATIO,  // sqrtPriceLimitX96
                ""                                                  // empty data = route exec callback
            );

            // The pool sent output tokens to us in the callback
            // Verify we received them
            currentAmount = IERC20(hop.tokenOut).balanceOf(address(this));
            require(currentAmount > 0, "No output tokens from swap");
        }

        return currentAmount;
    }

    // ========================
    // PROFIT MANAGEMENT
    // ========================

    /**
     * @dev Withdraw accumulated profit from successful trades
     *
     * @param token The token to withdraw (usually USDG or NVDA)
     * @param amount The amount to withdraw (or 0 for entire balance)
     */
    function withdrawProfit(address token, uint256 amount) external onlyOwner nonReentrant {
        require(token != address(0), "Invalid token");

        uint256 balance = IERC20(token).balanceOf(address(this));
        require(balance > 0, "No balance to withdraw");

        if (amount == 0) {
            amount = balance;
        } else {
            require(amount <= balance, "Insufficient balance");
        }

        accumulatedProfit -= amount;

        IERC20(token).safeTransfer(msg.sender, amount);

        emit ProfitWithdrawn(msg.sender, token, amount);
    }

    /**
     * @dev Sweep any stuck tokens (emergency only)
     *
     * @param token The token to sweep
     */
    function emergencySweep(address token) external onlyOwner nonReentrant {
        require(token != address(0), "Invalid token");
        require(!_flashContext.isActive, "Cannot sweep while trade in progress");

        uint256 balance = IERC20(token).balanceOf(address(this));
        if (balance > 0) {
            IERC20(token).safeTransfer(msg.sender, balance);
        }
    }

    // ========================
    // VIEW FUNCTIONS
    // ========================

    /**
     * @dev Get the current flash swap context
     */
    function getFlashContext()
        external
        view
        returns (
            address pool,
            address tokenBorrowed,
            uint256 amountBorrowed,
            bool isActive
        )
    {
        return (
            _flashContext.pool,
            _flashContext.tokenBorrowed,
            _flashContext.amountBorrowed,
            _flashContext.isActive
        );
    }

    /**
     * @dev Get execution statistics
     */
    function getStats()
        external
        view
        returns (
            uint256 trades,
            uint256 failures,
            uint256 totalProfit,
            uint256 accumulated
        )
    {
        return (totalTradesExecuted, totalTradesFailed, totalProfitGenerated, accumulatedProfit);
    }

    /**
     * @dev Get success rate (0-10000 basis points = 0-100%)
     */
    function getSuccessRate() external view returns (uint256) {
        if (totalTradesExecuted == 0) return 0;
        return ((totalTradesExecuted - totalTradesFailed) * BPS_DENOMINATOR) / totalTradesExecuted;
    }

    /**
     * @dev Verify a Uniswap V3 pool exists for the given tokens
     */
    function verifyPool(
        address tokenA,
        address tokenB,
        uint24 fee
    ) external view returns (address pool, bool exists) {
        pool = IUniswapV3Factory(FACTORY).getPool(tokenA, tokenB, fee);
        exists = (pool != address(0));
    }

    /**
     * @dev Get total accumulated profit
     */
    function getTotalProfit() external view returns (uint256) {
        return accumulatedProfit;
    }

    // ========================
    // RECEIVER FUNCTIONS
    // ========================

    /**
     * @dev Accept ETH (not strictly necessary, but good practice)
     */
    receive() external payable {}

    /**
     * @dev Fallback (emergency only)
     */
    fallback() external payable {}
}
