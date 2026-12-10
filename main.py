import os
import asyncio
import requests
import csv
from web3 import Web3
from dotenv import load_dotenv
from decimal import Decimal
from datetime import datetime
from pathlib import Path

from discovery import PoolCache, FactoryScanner, WebSocketListener
from graph import GraphBuilder, GraphSearch, RouteEnumerator
from simulator import SwapSimulator
from arbitrage import CycleDetector, ProfitCalculator, GasEstimator, FeeEstimator, OpportunityRanker
from execution import TransactionBuilder, Signer, Executor
from alerts import TelegramAlert, DiscordAlert
from oracles import StockPriceOracle

load_dotenv()

# ===== CONFIGURATION =====
DEBUG_MODE = False  # Disable verbose debug output for production
DISABLE_GAS_SLIPPAGE = False  # Enable gas/slippage protection
MIN_PROFIT = 500  # Minimum profit in USDG (smallest unit) - ~$0.0005
MAX_HOPS = 4  # Maximum number of hops in a route
MIN_LIQUIDITY = 1e15  # Minimum liquidity to consider a pool
INITIAL_TRADE_AMOUNT = 125 * 1e6  # 125 USDG (6 decimals) - optimal for current liquidity
SCAN_INTERVAL = 60  # Seconds between full rescans (fallback)

# ===== SLIPPAGE GUARD =====
MAX_SLIPPAGE_PCT = 0.5  # Abort if slippage exceeds 0.5%
MIN_PROFIT_AFTER_FEES = 0.15  # Minimum 0.15% profit after all fees (covers gas at $125)

# ===== DYNAMIC POSITION SIZING =====
MAX_LIQUIDITY_PCT = 0.02  # Use max 2% of pool liquidity per trade
MIN_TRADE_SIZE = 50 * 1e6  # Minimum $50 USDG
MAX_TRADE_SIZE = 250 * 1e6  # Maximum $250 USDG (sweet spot for profitability)

# ===== DEVIATION LOGGING =====
DEVIATION_LOG_FILE = Path("deviation_log.csv")

# ===== ROBINHOOD MAINNET (Chain 4663) =====
USDG = Web3.to_checksum_address("0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168")
WETH = Web3.to_checksum_address("0x0Bd7D308f8E1639FAb988df18A8011f41EAcAD73")
V3_FACTORY = Web3.to_checksum_address("0x1f7d7550B1b028f7571E69A784071F0205FD2EfA")
SWAP_ROUTER = Web3.to_checksum_address("0xE592427A0AEce92De3Edee1F18E0157C05861564")

# All discovered Robinhood stock tokens on Chain 4663
ROBINHOOD_STOCK_TOKENS = {
    # High-priority (high volatility/volume)
    "NVDA": "0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC",  # NVIDIA
    "AAPL": "0xaF3D76f1834A1d425780943C99Ea8A608f8a93f9",  # Apple
    "META": "0xc0D6457C16Cc70d6790Dd43521C899C87ce02f35",  # Meta
    "TSLA": "0x322F0929c4625eD5bAd873c95208D54E1c003b2d",  # Tesla
    "AMZN": "0x12f190a9F9d7D37a250758b26824B97CE941bF54",  # Amazon
    "GOOGL": "0x2e0847E8910a9732eB3fb1bb4b70a580ADAD4FE3",  # Alphabet
    "MSFT": "0xe93237C50D904957Cf27E7B1133b510C669c2e74",  # Microsoft
    
    # High-priority (high volatility)
    "COIN": "0x6330D8C3178a418788dF01a47479c0ce7CCF450b",  # Coinbase
    "SOFI": "0x98E75885157C80992A8D41b696D8c9C6Fb30A926",  # SoFi
    "PLTR": "0x894E1EC2D74FFE5AEF8Dc8A9e84686acCB964F2A",  # Palantir
    "RDDT": "0x05b37Fb53A299a1b874A619e1c4C404D52C36F4C",  # Reddit
    "SHOP": "0xF53F66751B1Eff985311b693531E3290F600c410",  # Shopify
    
    # Mid-priority (solid volume)
    "AMD": "0x86923f96303D656E4aa86D9d42D1e57ad2023fdC",  # AMD
    "NFLX": "0xE0444EF8BF4eD74f74FD73686e2ddF4C1c5591E8",  # Netflix
    "INTC": "0xc72b96e0E48ecd4DC75E1e45396e26300BC39681",  # Intel
    "AVGO": "0x156E175DD063a8cE274C50654eF40e0032b3fbcF",  # Broadcom
    "QCOM": "0x0f17206447090e464C277571124dD2688E48AEA9",  # Qualcomm
    "MU": "0xfF080c8ce2E5feadaCa0Da81314Ae59D232d4afD",  # Micron
    "TSM": "0x58FfE4a942d3885bAa22D7520691F611EF09e7AA",  # TSMC
    "ORCL": "0xb0992820E760d836549ba69BC7598b4af75dEE03",  # Oracle
    
    # ETFs
    "SPY": "0x117cc2133c37B721F49dE2A7a74833232B3B4C0C",  # S&P 500
    "QQQ": "0xD5f3879160bc7c32ebb4dC785F8a4F505888de68",  # Nasdaq
    "SLV": "0x411eFb0E7f985935DAec3D4C3ebaEa0d0AD7D89f",  # Silver
    "USO": "0xa30FA36Db767ad9eD3f7a60fC79526fB4d56D344",  # Oil
    "SGOV": "0x92FD66527192E3e61d4DDd13322Aa222DE86F9B5",  # Treasury
    
    # Meme/High-risk
    "GME": "0x1b0E319c6A659F002271B69dB8A7df2F911c153E",  # GameStop
    
    # Other notable
    "BABA": "0xad25Ac6C84D497db898fa1E8387bf6Af3532a1c4",  # Alibaba
    "LLY": "0x8005d266423c7ea827372c9c864491e5786600ea",  # Eli Lilly
    "COST": "0x4EA005168D7F09a7A0Ba9D1DEf21a479950E44C2",  # Costco
    "DELL": "0x941AE714EC6D8130c7B75d67160Ca08f1e7d11Dd",  # Dell
    "XOM": "0xf9B46d3D1B22199D4D1025a9cEDB540A33F1a2d5",  # Exxon
    "BE": "0x822CC93fFD030293E9842c30BBD678F530701867",  # Bloom Energy
    "SPCX": "0x4a0E65A3EcceC6dBe60AE065F2e7bb85Fae35eEa",  # SpaceX
    "CRWV": "0x5f10A1C971B69e47e059e1dC91901B59b3fB49C3",  # CoreWeave
    "RKLB": "0x3b14C39E89D60D627b42a1A4CA45b5bb45Fc12e2",  # Rocket Lab
    "ASTS": "0x1AF6446f07eb1d97c546AFC8c9544cBDF3AD5137",  # AST SpaceMobile
    "NBIS": "0x9D9c6684F596F66a64C030B93A886D51Fd4D7931",  # Nebius
    "LUNR": "0xa5D4968421bA94814Be3B136b15cf422101aC1a3",  # Intuitive Machines
    "RDW": "0x92Ef19E82bD8fF36661DE838D5eaE7e5CEF0EfFE",  # Redwire
    "MSTR": "0xec262a75e413fAfD0dF80480274532C79D42da09",  # Strategy
    "USAR": "0xd917B029C761D264c6A312BBbcDA868658eF86a6",  # USA Rare Earth
    "CRCL": "0xdF0992E440dD0be65BD8439b609d6D4366bf1CB5",  # Circle
}

# Legacy list for backward compatibility
STOCK_SYMBOLS = list(ROBINHOOD_STOCK_TOKENS.keys())


class ArbitrageEngine:
    """Event-driven arbitrage engine"""
    
    def __init__(self, execute_enabled: bool = False):
        # Initialize Web3 with fallback RPC support
        self.w3 = self._initialize_web3()
        self.execute_enabled = execute_enabled
        
        print(f"Connected: {self.w3.is_connected()}")
        print(f"Chain ID: {self.w3.eth.chain_id}")
        
        # Initialize components
        self.pool_cache = PoolCache()
        self.factory_scanner = FactoryScanner(self.w3, V3_FACTORY, self.pool_cache)
        self.graph_builder = GraphBuilder(self.pool_cache)
        self.graph_search = None  # Will be set after graph is built
        self.route_enumerator = RouteEnumerator()
        self.swap_simulator = SwapSimulator()
        self.cycle_detector = CycleDetector(self.swap_simulator)
        self.gas_estimator = GasEstimator(self.w3)
        self.fee_estimator = FeeEstimator()
        self.profit_calculator = ProfitCalculator(self.gas_estimator, self.fee_estimator)
        self.opportunity_ranker = OpportunityRanker()
        
        # Stock oracle for off-market arbitrage
        self.stock_oracle = StockPriceOracle()
        
        # Execution components (optional)
        self.signer = Signer(self.w3)
        self.transaction_builder = TransactionBuilder(self.w3, SWAP_ROUTER)
        self.executor = Executor(self.w3, self.signer, self.transaction_builder)
        
        # Alert components
        self.telegram_alert = TelegramAlert(
            bot_token=os.getenv('TELEGRAM_BOT_TOKEN'),
            chat_id=os.getenv('TELEGRAM_CHAT_ID')
        )
        self.discord_alert = DiscordAlert(
            webhook_url=os.getenv('DISCORD_WEBHOOK_URL')
        )
        
        # Known tokens
        self.known_tokens = [USDG, WETH]
        self.stock_tokens = {}
        
        # WebSocket listener
        self.ws_listener = WebSocketListener(self.w3, self.pool_cache)
        self.ws_listener.add_callback(self._on_pool_update)
    
    def _initialize_web3(self) -> Web3:
        """Initialize Web3 with primary RPC and fallback to public if needed"""
        # Try primary RPC (Alchemy) first
        primary_rpc = os.getenv('RPC_URL')
        fallback_rpc = os.getenv('RPC_URL_PUBLIC', 'https://rpc.mainnet.chain.robinhood.com')
        
        w3 = Web3(Web3.HTTPProvider(primary_rpc))
        
        if w3.is_connected():
            print(f"✅ Connected to primary RPC (Alchemy)")
            return w3
        
        # Fallback to public RPC
        print(f"⚠️  Primary RPC failed, trying fallback...")
        w3 = Web3(Web3.HTTPProvider(fallback_rpc))
        
        if w3.is_connected():
            print(f"✅ Connected to fallback RPC (Public)")
            return w3
        
        raise ConnectionError("Failed to connect to both primary and fallback RPC endpoints")
    
    def calculate_optimal_trade_size(self, pool_liquidity: int, token_decimals: int = 18) -> int:
        """
        Calculate optimal trade size based on pool liquidity.
        Uses MAX_LIQUIDITY_PCT of pool liquidity, clamped between MIN and MAX trade sizes.
        
        Args:
            pool_liquidity: Pool liquidity in raw units
            token_decimals: Decimals of the token being traded
            
        Returns:
            Optimal trade size in raw units
        """
        # Convert liquidity to USDG equivalent (assuming 1:1 for simplicity)
        # liquidity is in token0 units, we need to estimate USDG value
        liquidity_usdg = pool_liquidity / (10 ** (token_decimals - 6))  # Convert to USDG (6 decimals)
        
        # Calculate 2% of liquidity
        optimal_size_usdg = liquidity_usdg * MAX_LIQUIDITY_PCT
        
        # Clamp between min and max
        optimal_size_usdg = max(MIN_TRADE_SIZE / 1e6, min(optimal_size_usdg, MAX_TRADE_SIZE / 1e6))
        
        # Convert back to raw units
        optimal_size_raw = int(optimal_size_usdg * 1e6)
        
        return optimal_size_raw
    
    def get_pool_for_stock_token(self, symbol: str):
        """Find the best pool for a stock token (highest liquidity with USDG)"""
        pools = self.pool_cache.get_all_pools()
        usdg_address = USDG.lower()
        token_addr = self.stock_tokens.get(symbol, "").lower()
        
        best_pool = None
        best_liquidity = 0
        
        for pool in pools:
            if (pool.token0.lower() == token_addr or pool.token1.lower() == token_addr):
                if (pool.token0.lower() == usdg_address or pool.token1.lower() == usdg_address):
                    if pool.liquidity > best_liquidity:
                        best_liquidity = pool.liquidity
                        best_pool = pool
        
        return best_pool
    
    def discover_stock_tokens(self):
        """Load stock token addresses from hardcoded registry"""
        print("\n=== Discovering Stock Tokens ===")
        
        # Load from hardcoded registry (faster, no API calls needed)
        for symbol, address in ROBINHOOD_STOCK_TOKENS.items():
            try:
                addr = Web3.to_checksum_address(address)
                self.stock_tokens[symbol] = addr
                self.known_tokens.append(addr)
                print(f"  ✓ {symbol}: {addr}")
            except Exception as e:
                print(f"  ✗ {symbol}: {str(e)[:80]}")
        
        print(f"\n  Total: {len(self.stock_tokens)} stock tokens loaded")
        return self.stock_tokens
    
    def initial_discovery(self):
        """Perform initial pool discovery - optimized for stock tokens"""
        print("\n=== Stage 1: Pool Discovery ===")
        
        # Use optimized discovery: only check pairs with USDG or WETH
        quote_tokens = [USDG, WETH]
        stock_token_list = list(self.stock_tokens.values())
        
        print(f"  Checking {len(stock_token_list)} stock tokens against {len(quote_tokens)} quote tokens...")
        pool_count = self.factory_scanner.discover_pools_with_quote_tokens(
            stock_token_list + [USDG, WETH],  # Include all tokens
            quote_tokens  # But only pair with these
        )
        print(f"Discovered {pool_count} pools")
        
        # Print discovered pools
        pools = self.pool_cache.get_all_pools()
        for pool in pools:
            print(f"  {pool.token0[:6]}.../{pool.token1[:6]}... (fee: {pool.fee/10000:.2f}%, liq: {pool.liquidity:,})")
    
    def build_token_graph(self):
        """Build token graph from discovered pools"""
        print("\n=== Stage 2: Building Token Graph ===")
        
        graph = self.graph_builder.build_graph(debug=DEBUG_MODE)
        self.graph_search = GraphSearch(graph)
        
        print(f"Graph built with {len(graph)} tokens")
        
        # Print graph structure
        for token, edges in list(graph.items())[:5]:  # Show first 5 tokens
            print(f"  {token[:6]}...: {len(edges)} edges")
    
    def find_arbitrage_opportunities(self, start_token: str = USDG):
        """Find arbitrage opportunities for a given start token"""
        print(f"\n=== Stage 3-9: Finding Arbitrage Opportunities ===")
        print(f"Start token: {start_token[:6]}...")
        
        # Find cycles
        cycles = self.graph_search.find_cycles(
            start_token=start_token,
            max_hops=MAX_HOPS,
            min_liquidity=MIN_LIQUIDITY
        )
        
        print(f"Found {len(cycles)} potential cycles")
        
        # Convert to routes
        routes = self.route_enumerator.enumerate_routes_from_paths(cycles)
        print(f"Converted to {len(routes)} routes")
        
        # Filter out routes that reuse the same pool (can't be profitable)
        routes_unique_pools = self.route_enumerator.filter_unique_pools(routes)
        print(f"Filtered to {len(routes_unique_pools)} routes with unique pools")
        
        if DEBUG_MODE:
            duplicate_count = len(routes) - len(routes_unique_pools)
            if duplicate_count > 0:
                print(f"⚠️  Removed {duplicate_count} routes that reuse the same pool")
        
        # Simulate cycles with dynamic sizing per route
        simulations = []
        for route in routes_unique_pools:
            if not route.is_cycle:
                continue
            
            # Find the bottleneck pool (lowest liquidity)
            min_liq = min(e.pool.liquidity for e in route.edges)
            
            # Calculate optimal trade size for this route
            # Use 2% of the bottleneck pool's liquidity, clamped to [MIN, MAX]
            optimal_usdg = min_liq * MAX_LIQUIDITY_PCT / 1e6  # Convert to USDG
            optimal_usdg = max(MIN_TRADE_SIZE / 1e6, min(optimal_usdg, MAX_TRADE_SIZE / 1e6))
            optimal_raw = int(optimal_usdg * 1e6)
            
            if DEBUG_MODE:
                print(f"  Route: {' → '.join([t[:6] for t in route.tokens])}")
                print(f"    Bottleneck liquidity: {min_liq:,}")
                print(f"    Optimal size: ${optimal_usdg:.0f} USDG")
            
            try:
                sim = self.cycle_detector.simulate_cycle(route, optimal_raw, start_token, debug=DEBUG_MODE)
                if sim.success:
                    simulations.append(sim)
                elif DEBUG_MODE:
                    print(f"    ⚠️ Simulation failed: {getattr(sim, 'error', 'unknown')}")
            except ValueError as e:
                if DEBUG_MODE:
                    print(f"    ⚠️ Simulation error: {e}")
            except Exception as e:
                if DEBUG_MODE:
                    print(f"    ⚠️ Unexpected error: {e}")
        
        print(f"Found {len(simulations)} profitable simulations")
        
        # Calculate opportunities
        opportunities = []
        for sim in simulations:
            opp = self.profit_calculator.calculate_opportunity(
                sim,
                include_gas=not DISABLE_GAS_SLIPPAGE,
                include_slippage=not DISABLE_GAS_SLIPPAGE
            )
            opportunities.append(opp)
        
        print(f"Calculated {len(opportunities)} opportunities")
        
        # Apply slippage guard - filter out opportunities with excessive slippage
        safe_opportunities = []
        for opp in opportunities:
            # Calculate slippage percentage
            if opp.initial_amount > 0:
                slippage_pct = Decimal(opp.slippage_cost) / Decimal(opp.initial_amount) * 100
            else:
                slippage_pct = Decimal(0)
            
            # Check if slippage exceeds threshold
            if slippage_pct > MAX_SLIPPAGE_PCT:
                if DEBUG_MODE:
                    print(f"  Rejected: slippage {slippage_pct:.2f}% > {MAX_SLIPPAGE_PCT}%")
                continue
            
            # Check if profit after fees meets minimum threshold
            if opp.initial_amount > 0:
                profit_pct = Decimal(opp.net_profit) / Decimal(opp.initial_amount) * 100
            else:
                profit_pct = Decimal(0)
            
            if profit_pct < MIN_PROFIT_AFTER_FEES:
                if DEBUG_MODE:
                    print(f"  Rejected: profit {profit_pct:.2f}% < {MIN_PROFIT_AFTER_FEES}%")
                continue
            
            safe_opportunities.append(opp)
        
        print(f"After slippage guard: {len(safe_opportunities)} opportunities")
        
        # Filter by minimum profit
        profitable_opportunities = self.profit_calculator.filter_profitable_opportunities(
            safe_opportunities,
            min_profit=MIN_PROFIT,
            min_roi=Decimal('0.001'),  # 0.1% minimum ROI
            min_confidence=0.5
        )
        
        print(f"Filtered to {len(profitable_opportunities)} profitable opportunities")
        
        # Rank opportunities
        ranked = self.opportunity_ranker.rank_composite(profitable_opportunities)
        
        return ranked
    
    def display_opportunities(self, opportunities):
        """Display top opportunities"""
        if not opportunities:
            print("\nNo profitable opportunities found")
            return
        
        print(f"\n=== Top {min(5, len(opportunities))} Opportunities ===")
        
        for i, opp in enumerate(opportunities[:5], 1):
            print(f"\n#{i}")
            print(f"  Route: {' → '.join([t[:6] for t in opp.route.tokens])}")
            print(f"  Hops: {opp.route.hop_count}")
            print(f"  Gross Profit: {opp.gross_profit:,.0f}")
            print(f"  Net Profit: {opp.net_profit:,.0f}")
            print(f"  ROI: {opp.roi:.4%}")
            print(f"  Confidence: {opp.confidence:.2%}")
            print(f"  Gas Cost: {opp.gas_cost:,.0f}")
            print(f"  Total Fees: {opp.total_fees:,.0f}")
    
    def check_stock_token_arbitrage(self):
        """
        Check for stock token arbitrage opportunities.
        Compares on-chain tokenized stock prices to real-world market prices.
        Only finds opportunities when US market is closed.
        """
        print("\n" + "="*70)
        print("   Stock Token Arbitrage Check")
        print("="*70)
        
        # Get market status
        market_status = self.stock_oracle.get_market_status()
        print(f"\nMarket Status: {market_status['status']}")
        print(f"Current ET Time: {market_status['et_time']}")
        print(f"Next Market Open: {market_status['next_open']}")
        
        if market_status['is_open']:
            print("\n⚠️  US market is OPEN - prices are efficient, skipping stock token arb check")
            print("   (Arbitrage opportunities are most likely during off-market hours)")
            return []
        
        print("\n🔍 Market is CLOSED - checking for price deviations...")
        
        opportunities = []
        
        # Get on-chain prices for stock tokens
        pools = self.pool_cache.get_all_pools()
        
        # USDG address (the stablecoin used for stock token pairs)
        usdg_address = "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168".lower()
        
        for symbol, token_addr in self.stock_tokens.items():
            # Find pools containing this stock token AND USDG
            for pool in pools:
                if (pool.token0.lower() == token_addr.lower() or 
                    pool.token1.lower() == token_addr.lower()):
                    
                    # Skip pools that don't contain USDG (e.g., WETH/TSLA pools)
                    if (pool.token0.lower() != usdg_address and 
                        pool.token1.lower() != usdg_address):
                        continue
                    
                    if pool.liquidity == 0:
                        continue
                    
                    # Get on-chain price (token per USDG)
                    try:
                        # Determine which token is the stock token
                        if pool.token0.lower() == token_addr.lower():
                            stock_token = pool.token0
                            usdg_token = pool.token1
                            stock_decimals = 18  # Most stock tokens have 18 decimals
                            usdg_decimals = 6
                        else:
                            stock_token = pool.token1
                            usdg_token = pool.token0
                            stock_decimals = 6
                            usdg_decimals = 18
                        
                        # Calculate price from sqrtPriceX96
                        sqrt_price = Decimal(pool.sqrtPriceX96)
                        q96 = Decimal(2**96)
                        
                        # Price = (sqrtPrice / Q96)^2
                        # This gives price of token0 in terms of token1 (raw units)
                        price_ratio = (sqrt_price / q96) ** 2
                        
                        # Convert to USDG per stock token
                        if pool.token0.lower() == token_addr.lower():
                            # stock is token0, USDG is token1
                            # price = price_ratio * 10^(stock_dec - usdg_dec)
                            on_chain_price = float(price_ratio * Decimal(10 ** (pool.token0_decimals - pool.token1_decimals)))
                        else:
                            # stock is token1, USDG is token0
                            # price = (1/price_ratio) * 10^(stock_dec - usdg_dec)
                            on_chain_price = float((Decimal(1) / price_ratio) * Decimal(10 ** (pool.token1_decimals - pool.token0_decimals)))
                        
                        # Filter out dead/uninitialized pools (price too low to be real)
                        if on_chain_price < 0.01:
                            continue
                        
                        # Check for arbitrage opportunity
                        arb_opp = self.stock_oracle.check_arbitrage_opportunity(
                            symbol=symbol,
                            on_chain_price=on_chain_price,
                            total_fees_pct=0.35,  # 0.05% + 0.3% from your pools
                            min_profit_pct=0.15   # 0.15% minimum profit
                        )
                        
                        if arb_opp:
                            arb_opp['pool'] = pool.address
                            arb_opp['pool_fee'] = pool.fee
                            arb_opp['pool_liquidity'] = pool.liquidity
                            
                            # Calculate optimal trade size based on pool liquidity
                            optimal_size = self.calculate_optimal_trade_size(
                                pool.liquidity, 
                                pool.token0_decimals if pool.token0.lower() == token_addr.lower() else pool.token1_decimals
                            )
                            arb_opp['optimal_trade_size'] = optimal_size
                            arb_opp['optimal_trade_size_usd'] = optimal_size / 1e6  # Convert to USDG
                            
                            opportunities.append(arb_opp)
                            print(f"\n  ✅ {symbol}: Found opportunity!")
                            print(f"     On-chain: ${on_chain_price:.2f}")
                            print(f"     Real: ${arb_opp['real_world_price']:.2f}")
                            print(f"     Deviation: {arb_opp['deviation_pct']:+.2f}%")
                            print(f"     Action: {arb_opp['action']}")
                            print(f"     Potential Profit: {arb_opp['potential_profit_pct']:.2f}%")
                            print(f"     Optimal Trade Size: ${arb_opp['optimal_trade_size_usd']:,.0f}")
                        else:
                            print(f"  ❌ {symbol}: No opportunity (on-chain: ${on_chain_price:.2f})")
                            
                    except Exception as e:
                        print(f"  ⚠️  {symbol}: Error calculating price - {str(e)[:50]}")
        
        if not opportunities:
            print("\n📊 No stock token arbitrage opportunities found")
            print("   This is expected when:")
            print("   - Market is open (prices are efficient)")
            print("   - On-chain prices align with real-world prices")
            print("   - Price deviation is too small to cover fees")
        
        # Log all deviations for analysis
        self._log_deviations(pools, usdg_address)
        
        return opportunities
    
    def _log_deviations(self, pools, usdg_address):
        """Log stock token deviations to CSV for analysis"""
        try:
            # Check if file exists, create with headers if not
            file_exists = DEVIATION_LOG_FILE.exists()
            
            with open(DEVIATION_LOG_FILE, 'a', newline='') as f:
                writer = csv.writer(f)
                
                # Write header if file is new
                if not file_exists:
                    writer.writerow([
                        'timestamp', 'et_time', 'market_status', 'symbol', 
                        'on_chain_price', 'real_price', 'deviation_pct', 
                        'pool_address', 'pool_fee', 'liquidity'
                    ])
                
                # Get market status for logging
                market_status = self.stock_oracle.get_market_status()
                
                # Log each stock token's deviation
                for symbol, token_addr in self.stock_tokens.items():
                    for pool in pools:
                        if (pool.token0.lower() == token_addr.lower() or 
                            pool.token1.lower() == token_addr.lower()):
                            
                            if (pool.token0.lower() != usdg_address and 
                                pool.token1.lower() != usdg_address):
                                continue
                            
                            if pool.liquidity == 0:
                                continue
                            
                            # Skip uninitialized pools (sqrtPriceX96 = 0)
                            if pool.sqrtPriceX96 == 0:
                                continue
                            
                            try:
                                # Calculate on-chain price
                                sqrt_price = Decimal(pool.sqrtPriceX96)
                                q96 = Decimal(2**96)
                                price_ratio = (sqrt_price / q96) ** 2
                                
                                if pool.token0.lower() == token_addr.lower():
                                    on_chain_price = float(price_ratio * Decimal(10 ** (pool.token0_decimals - pool.token1_decimals)))
                                else:
                                    on_chain_price = float((Decimal(1) / price_ratio) * Decimal(10 ** (pool.token1_decimals - pool.token0_decimals)))
                                
                                # Skip dead/uninitialized pools (price too low to be real)
                                if on_chain_price < 0.01:
                                    continue
                                
                                # Get real price
                                real_price = self.stock_oracle.get_real_world_price(symbol)
                                if real_price is None:
                                    continue
                                
                                deviation = ((on_chain_price - real_price) / real_price) * 100
                                
                                writer.writerow([
                                    datetime.now().isoformat(),
                                    market_status['et_time'],
                                    market_status['status'],
                                    symbol,
                                    f"{on_chain_price:.2f}",
                                    f"{real_price:.2f}",
                                    f"{deviation:.4f}",
                                    pool.address,
                                    pool.fee,
                                    pool.liquidity
                                ])
                            except Exception:
                                pass
            
            if DEBUG_MODE:
                print(f"  📝 Deviation data logged to {DEVIATION_LOG_FILE}")
                
        except Exception as e:
            if DEBUG_MODE:
                print(f"  ⚠️  Logging error: {e}")
    
    def generate_daily_summary(self):
        """Generate daily summary report from deviation log"""
        try:
            if not DEVIATION_LOG_FILE.exists():
                return "No deviation data available yet."
            
            import pandas as pd
            from datetime import timedelta
            
            df = pd.read_csv(DEVIATION_LOG_FILE)
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            
            # Filter to last 24 hours
            now = pd.Timestamp.now()
            last_24h = df[df['timestamp'] > now - timedelta(hours=24)]
            
            if last_24h.empty:
                return "No data in last 24 hours."
            
            # Summary stats
            total_readings = len(last_24h)
            unique_symbols = last_24h['symbol'].nunique()
            unique_pools = last_24h['pool_address'].nunique()
            
            # Deviation stats
            abs_dev = last_24h['deviation_pct'].abs()
            max_dev = abs_dev.max()
            avg_dev = abs_dev.mean()
            median_dev = abs_dev.median()
            
            # Opportunities (deviation > 0.3% after fees)
            opportunities = last_24h[abs_dev > 0.3]
            opp_count = len(opportunities)
            
            # Top deviations by symbol
            symbol_stats = last_24h.groupby('symbol').agg({
                'deviation_pct': ['mean', 'max', 'count'],
                'liquidity': 'mean'
            }).round(4)
            symbol_stats.columns = ['avg_dev', 'max_dev', 'readings', 'avg_liquidity']
            symbol_stats = symbol_stats.sort_values('max_dev', key=abs, ascending=False)
            
            # Build report
            report = []
            report.append("📊 **Daily Arbitrage Summary**")
            report.append(f"📅 {now.strftime('%Y-%m-%d %H:%M UTC')}")
            report.append(f"📈 {total_readings} readings | {unique_symbols} tokens | {unique_pools} pools")
            report.append("")
            report.append("**Deviation Stats:**")
            report.append(f"  Max: {max_dev:.2f}% | Avg: {avg_dev:.2f}% | Median: {median_dev:.2f}%")
            report.append(f"  Opportunities (>{0.3}%): {opp_count}")
            report.append("")
            report.append("**Top Tokens by Max Deviation:**")
            for sym, row in symbol_stats.head(10).iterrows():
                report.append(f"  {sym}: max={row['max_dev']:.2f}% avg={row['avg_dev']:.2f}% ({int(row['readings'])} readings)")
            
            # Market status breakdown
            market_status = last_24h['market_status'].value_counts()
            report.append("")
            report.append("**Market Status:**")
            for status, count in market_status.items():
                report.append(f"  {status}: {count} readings")
            
            return "\n".join(report)
            
        except ImportError:
            return "pandas not installed - run: pip install pandas"
        except Exception as e:
            return f"Error generating summary: {e}"
    
    async def _on_pool_update(self, event_type: str, pool_address: str, event):
        """Callback for pool updates from WebSocket"""
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Pool update: {event_type} on {pool_address[:10]}...")
        
        # Rebuild graph (could be optimized to only rebuild affected routes)
        self.graph_builder.build_graph()
        self.graph_search = GraphSearch(self.graph_builder.get_graph())
        
        # Check for new opportunities
        opportunities = self.find_arbitrage_opportunities(USDG)
        
        if opportunities:
            self.display_opportunities(opportunities)
            
            # Alert on top opportunity
            top_opp = opportunities[0]
            if top_opp.net_profit > MIN_PROFIT:
                self.telegram_alert.send_opportunity_alert(top_opp)
                self.discord_alert.send_opportunity_alert(top_opp)
                
                # Execute only if enabled
                if self.execute_enabled:
                    success = self._execute_opportunity(top_opp)
                    if success:
                        print(f"✅ Trade executed successfully!")
    
    def _execute_opportunity(self, opportunity):
        """Execute an arbitrage opportunity with full safety checks"""
        route = opportunity.route
        amount_in = opportunity.initial_amount
        signer_address = self.signer.get_address()
        private_key = os.getenv('PRIVATE_KEY')

        if not private_key:
            print(f"  ❌ No PRIVATE_KEY configured")
            return False

        print(f"\n{'='*60}")
        print(f"EXECUTING ARBITRAGE")
        print(f"{'='*60}")
        print(f"  Route: {' → '.join([t[:10] for t in route.tokens])}")
        print(f"  Amount: ${amount_in/1e6:.2f} USDG")
        print(f"  Expected profit: ${opportunity.net_profit/1e6:.4f}")
        print(f"  ROI: {opportunity.roi:.4%}")

        # Step 1: Check balance
        balance = self.transaction_builder.get_balance(USDG, signer_address)
        if balance < amount_in:
            print(f"  ❌ Insufficient balance: ${balance/1e6:.2f} < ${amount_in/1e6:.2f}")
            return False
        print(f"  ✓ Balance: ${balance/1e6:.2f}")

        # Step 2: Ensure allowance for router
        if not self.transaction_builder.ensure_allowance(USDG, amount_in, private_key):
            print(f"  ❌ Failed to set allowance")
            return False
        print(f"  ✓ Allowance OK")

        # Step 3: Build and send transaction
        try:
            tx_hash = self.executor.execute_route(
                route=route,
                amount_in=amount_in,
                slippage_bps=50  # 0.5% max slippage
            )
            print(f"  📝 Transaction sent: {tx_hash}")

            # Step 4: Wait for confirmation
            receipt = self.executor.wait_for_confirmation(tx_hash, timeout=120)

            if receipt['status'] == 1:
                print(f"  ✅ Confirmed in block {receipt['blockNumber']}")
                print(f"  Gas used: {receipt['gasUsed']:,}")

                # Calculate actual profit from balance change
                new_balance = self.transaction_builder.get_balance(USDG, signer_address)
                actual_profit = new_balance - balance
                print(f"  Actual profit: ${actual_profit/1e6:.6f}")
                return True
            else:
                print(f"  ❌ Transaction reverted")
                return False

        except Exception as e:
            print(f"  ❌ Execution failed: {e}")
            return False
    
    def run_event_driven(self):
        """Run the event-driven engine with polling-based event detection"""
        print("\n=== Starting Event-Driven Engine (Polling Mode) ===")
        print(f"Using eth_getLogs polling (compatible with Robinhood Chain RPC)")
        print(f"Poll interval: {self.ws_listener.poll_interval}s")
        print("Listening for pool events...")
        
        # Start WebSocket listener (now uses polling)
        self.ws_listener.start()
    
    def run_polling(self):
        """Run the engine with polling (fallback)"""
        print(f"\n=== Starting Polling Mode (every {SCAN_INTERVAL}s) ===")
        
        import time
        
        cycle_count = 0
        while True:
            try:
                cycle_count += 1
                
                # Refresh pool liquidity data via lightweight Multicall (skip full rediscovery)
                print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Cycle {cycle_count}: Refreshing pool data...")
                self._refresh_pool_liquidity()
                
                # Rebuild graph
                self.graph_builder.build_graph()
                self.graph_search = GraphSearch(self.graph_builder.get_graph())
                
                # Find opportunities
                opportunities = self.find_arbitrage_opportunities(USDG)
                self.display_opportunities(opportunities)
                
                # Wait
                time.sleep(SCAN_INTERVAL)
                
            except KeyboardInterrupt:
                print("\nStopping...")
                break
            except Exception as e:
                print(f"Error: {e}")
                time.sleep(SCAN_INTERVAL)
    
    def _refresh_pool_liquidity(self):
        """Lightweight refresh: update liquidity/slot0 for cached pools via Multicall3"""
        pools = self.pool_cache.get_all_pools()
        if not pools:
            print("  No cached pools - running full discovery...")
            self.factory_scanner.discover_all_pools(self.known_tokens)
            return
        
        multicall3_addr = Web3.to_checksum_address("0xcA11bde05977b3631167028862bE2a173976CA11")
        multicall_abi = [{
            "inputs": [{"components": [
                {"name": "target", "type": "address"},
                {"name": "allowFailure", "type": "bool"},
                {"name": "callData", "type": "bytes"}
            ], "name": "calls", "type": "tuple[]"}],
            "name": "aggregate3",
            "outputs": [{"components": [
                {"name": "success", "type": "bool"},
                {"name": "returnData", "type": "bytes"}
            ], "name": "returnData", "type": "tuple[]"}],
            "stateMutability": "payable",
            "type": "function"
        }]
        multicall = self.w3.eth.contract(address=multicall3_addr, abi=multicall_abi)
        
        liquidity_sel = Web3.keccak(text="liquidity()")[:4]
        slot0_sel = Web3.keccak(text="slot0()")[:4]
        
        def make_call(target, selector):
            return (Web3.to_checksum_address(target), True, selector)
        
        BATCH = 200
        updated = 0
        
        for i in range(0, len(pools), BATCH):
            batch = pools[i:i+BATCH]
            calls = []
            pool_idx = []
            for j, pool in enumerate(batch):
                calls.append(make_call(pool.address, liquidity_sel))
                calls.append(make_call(pool.address, slot0_sel))
                pool_idx.extend([j, j])
            
            try:
                results = multicall.functions.aggregate3(calls).call()
                
                for k in range(0, len(results), 2):
                    pool = batch[pool_idx[k]]
                    liq_success, liq_data = results[k]
                    slot_success, slot_data = results[k+1]
                    
                    if liq_success and len(liq_data) >= 32:
                        pool.liquidity = int.from_bytes(liq_data[-32:], "big")
                    if slot_success and len(slot_data) >= 64:
                        pool.sqrtPriceX96 = int.from_bytes(slot_data[0:32], "big")
                        pool.tick = int.from_bytes(slot_data[32:64], "big", signed=True)
                    
                    self.pool_cache.add_pool(pool)
                    updated += 1
                
                # Log one pool's price to verify refresh is working
                if i == 0 and batch:
                    p = batch[0]
                    print(f"  [refresh] {p.address[:10]}... sqrtPriceX96={p.sqrtPriceX96}")
                    
            except Exception as e:
                print(f"  ⚠️ Multicall batch failed: {e}")
        
        print(f"  ✅ Refreshed {updated} pools")


def main():
    """Main entry point"""
    import sys
    
    auto_mode = '--auto' in sys.argv
    execute_mode = '--execute' in sys.argv
    
    print("="*70)
    print("   🚀 Event-Driven Arbitrage Engine for Robinhood Mainnet")
    if execute_mode:
        print("   ⚠️  EXECUTION MODE ENABLED - Will submit real transactions")
    print("="*70)
    
    engine = ArbitrageEngine(execute_enabled=execute_mode)
    
    # Discover stock tokens
    engine.discover_stock_tokens()
    
    # Initial pool discovery
    engine.initial_discovery()
    
    # Build token graph
    engine.build_token_graph()
    
    # Initial opportunity scan
    opportunities = engine.find_arbitrage_opportunities(USDG)
    engine.display_opportunities(opportunities)
    
    # Check stock token arbitrage (off-market opportunities)
    # This depends on Arcus's off-chain price feed; it's an auxiliary signal,
    # not the core USDG/NVDA pool-vs-pool arb loop, so a failure here
    # (e.g. Arcus unreachable) must not crash the whole engine.
    try:
        stock_arb_opportunities = engine.check_stock_token_arbitrage()
    except Exception as e:
        print(f"⚠️  Stock token arbitrage check failed (continuing without it): {e}")
        stock_arb_opportunities = []
    
    if stock_arb_opportunities:
        print(f"\n📈 Found {len(stock_arb_opportunities)} stock token arbitrage opportunities!")
        for opp in stock_arb_opportunities:
            print(f"\n  {opp['symbol']}: {opp['description']}")
            print(f"    Potential Profit: {opp['potential_profit_pct']:.2f}%")
            print(f"    Pool: {opp['pool'][:10]}... (fee: {opp['pool_fee']/10000:.2f}%)")
    
    if auto_mode:
        print("\n[Auto mode] Starting polling loop...")
        engine.run_polling()
    else:
        # Choose mode
        print("\n" + "="*70)
        print("Select mode:")
        print("  1. Event-driven (WebSocket) - Recommended")
        print("  2. Polling mode (fallback)")
        print("  3. Daily Summary Report")
        print("  4. Exit")
        print("="*70)
        
        choice = input("\nEnter choice (1-4): ").strip()
        
        if choice == '1':
            engine.run_event_driven()
        elif choice == '2':
            engine.run_polling()
        elif choice == '3':
            print("\n📊 Generating daily summary...\n")
            summary = engine.generate_daily_summary()
            print(summary)
            
            # Save to file
            summary_file = Path("daily_summary.txt")
            with open(summary_file, 'w') as f:
                f.write(summary)
            print(f"\n✅ Summary saved to {summary_file}")
        else:
            print("Exiting...")


if __name__ == "__main__":
    main()
