"""
Stock Token Oracle for Robinhood Chain
Uses Arcus API as primary price source (24/7 oracle prices for tokenized stocks)
Falls back to Yahoo Finance if Arcus is unavailable.
"""
import os
import time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal
from typing import Optional, Dict, Tuple, List
import requests

ET_ZONE = ZoneInfo("America/New_York")


class StockPriceOracle:
    """Fetches real-world stock prices from Arcus oracle and compares to on-chain prices"""
    
    # Arcus API endpoints (free, no auth required for reads)
    ARCUS_BASE = "https://api.arcus.xyz/v1"
    ARCUS_PRICES_URL = f"{ARCUS_BASE}/prices"
    ARCUS_MARKETS_URL = f"{ARCUS_BASE}/markets"
    
    # Map stock symbols to Arcus market IDs
    # Arcus uses format like "TSLA_USD", "NVDA_USD", etc.
    SYMBOL_TO_ARCUS = {
        "TSLA": "TSLA_USD",
        "NVDA": "NVDA_USD",
        "AAPL": "AAPL_USD",
        "META": "META_USD",
        "AMZN": "AMZN_USD",
        "GOOGL": "GOOGL_USD",
        "MSFT": "MSFT_USD",
        "COIN": "COIN_USD",
        "SOFI": "SOFI_USD",
        "PLTR": "PLTR_USD",
        "RDDT": "RDDT_USD",
        "SHOP": "SHOP_USD",
        "AMD": "AMD_USD",
        "NFLX": "NFLX_USD",
        "INTC": "INTC_USD",
        "AVGO": "AVGO_USD",
        "QCOM": "QCOM_USD",
        "MU": "MU_USD",
        "TSM": "TSM_USD",
        "ORCL": "ORCL_USD",
        "SPY": "SPY_USD",
        "QQQ": "QQQ_USD",
        "SLV": "SLV_USD",
        "GLD": "GLD_USD",
        "USO": "USO_USD",
        "BTC": "BTC_USD",
        "ETH": "ETH_USD",
        "GME": "GME_USD",
        "COST": "COST_USD",
        "DELL": "DELL_USD",
        "XOM": "XOM_USD",
        "SPCX": "SPCX_USD",
        "RKLB": "RKLB_USD",
        "ASTS": "ASTS_USD",
        "NBIS": "NBIS_USD",
        "LUNR": "LUNR_USD",
        "RDW": "RDW_USD",
        "MSTR": "MSTR_USD",
        "BABA": "BABA_USD",
        "SGOV": "SGOV_USD",
        "IWM": "IWM_USD",
        "IBIT": "IBIT_USD",
        "HOOD": "HOOD_USD",
    }
    
    def __init__(self):
        self.cache: Dict[str, Tuple[float, float]] = {}
        self.cache_ttl = 30  # Cache for 30 seconds
        self.arcus_available = True  # Track if Arcus API is reachable
        self.arcus_retry_after = 0.0  # Epoch time; don't retry Arcus before this
        self.arcus_cooldown = 60  # Seconds to wait before retrying after a failure
    
    def get_arcus_prices_batch(self, symbols: List[str]) -> Dict[str, float]:
        """
        Fetch prices for multiple symbols from Arcus API in a single request.
        Returns dict of symbol -> price.
        """
        if not self.arcus_available:
            if time.time() < self.arcus_retry_after:
                return {}
            # Cooldown has elapsed - give Arcus another try
            self.arcus_available = True

        try:
            response = requests.get(self.ARCUS_PRICES_URL, timeout=10)
            
            if response.status_code != 200:
                print(f"  ⚠️  Arcus API returned status {response.status_code}")
                self.arcus_available = False
                self.arcus_retry_after = time.time() + self.arcus_cooldown
                return {}
            
            data = response.json()
            
            # Arcus returns {"29": {"marketDisplayName": "TSLA-USD", "oraclePrice": "312.92", ...}, ...}
            # Build reverse lookup: marketDisplayName -> price
            name_to_price = {}
            for market_id, info in data.items():
                if isinstance(info, dict):
                    display_name = info.get("marketDisplayName", "")
                    oracle_price = info.get("oraclePrice", "0")
                    try:
                        price = float(oracle_price)
                        if price > 0:
                            name_to_price[display_name] = price
                    except (ValueError, TypeError):
                        continue
            
            result = {}
            for symbol in symbols:
                # Match against "-USD" suffix format (TSLA-USD, BTC-USD, etc.)
                market_name = f"{symbol}-USD"
                if market_name in name_to_price:
                    result[symbol] = name_to_price[market_name]
            
            return result
            
        except requests.exceptions.RequestException as e:
            print(f"  ⚠️  Arcus API request failed: {e}")
            self.arcus_available = False
            self.arcus_retry_after = time.time() + self.arcus_cooldown
            return {}
        except Exception as e:
            print(f"  ⚠️  Arcus API parse error: {e}")
            return {}
    
    def get_real_world_price(self, symbol: str) -> Optional[float]:
        """
        Fetch real-world stock price. Primary: Arcus API. Fallback: Yahoo Finance.
        Returns None if unavailable.
        """
        # Check cache first
        if symbol in self.cache:
            price, timestamp = self.cache[symbol]
            if time.time() - timestamp < self.cache_ttl:
                return price
        
        # Try Arcus API first
        if self.arcus_available:
            prices = self.get_arcus_prices_batch([symbol])
            if symbol in prices:
                price = prices[symbol]
                self.cache[symbol] = (price, time.time())
                return price
        
        # Fallback: Yahoo Finance (unofficial)
        try:
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
            headers = {"User-Agent": "Mozilla/5.0"}
            response = requests.get(url, headers=headers, timeout=5)
            
            if response.status_code == 200:
                data = response.json()
                price = data["chart"]["result"][0]["meta"]["regularMarketPrice"]
                if price and price > 0:
                    self.cache[symbol] = (float(price), time.time())
                    return float(price)
        except Exception:
            pass
        
        return None
    
    def is_us_market_open(self) -> bool:
        """Check if US stock market is currently open (9:30 AM - 4:00 PM ET, Mon-Fri)"""
        et_time = datetime.now(ET_ZONE)
        
        if et_time.weekday() >= 5:
            return False
        
        market_open = et_time.replace(hour=9, minute=30, second=0, microsecond=0)
        market_close = et_time.replace(hour=16, minute=0, second=0, microsecond=0)
        
        return market_open <= et_time <= market_close
    
    def get_market_status(self) -> Dict:
        """Get detailed market status information"""
        et_time = datetime.now(ET_ZONE)
        
        is_open = self.is_us_market_open()
        
        if et_time.weekday() >= 5:
            status = "WEEKEND_CLOSED"
        elif is_open:
            status = "MARKET_OPEN"
        else:
            hour = et_time.hour
            if hour < 9 or (hour == 9 and et_time.minute < 30):
                status = "PRE_MARKET"
            else:
                status = "AFTER_HOURS"
        
        return {
            "is_open": is_open,
            "status": status,
            "et_time": et_time.strftime("%Y-%m-%d %H:%M:%S ET"),
            "next_open": self._get_next_market_open(et_time)
        }
    
    def _get_next_market_open(self, current_et_time: datetime) -> str:
        """Calculate next market open time"""
        if current_et_time.weekday() >= 5:
            days_until_monday = 7 - current_et_time.weekday()
            next_day = current_et_time + timedelta(days=days_until_monday)
            next_open = next_day.replace(hour=9, minute=30, second=0, microsecond=0)
        elif current_et_time.hour < 9 or (current_et_time.hour == 9 and current_et_time.minute < 30):
            next_open = current_et_time.replace(hour=9, minute=30, second=0, microsecond=0)
        else:
            if current_et_time.weekday() == 4:
                next_day = current_et_time + timedelta(days=3)
            else:
                next_day = current_et_time + timedelta(days=1)
            next_open = next_day.replace(hour=9, minute=30, second=0, microsecond=0)
        
        return next_open.strftime("%Y-%m-%d %H:%M:%S ET")
    
    def calculate_price_deviation(
        self,
        on_chain_price: float,
        real_world_price: float
    ) -> Dict:
        """Calculate deviation between on-chain and real-world prices"""
        if real_world_price <= 0:
            return {"deviation_pct": 0, "direction": "UNKNOWN", "is_significant": False}
        
        deviation_pct = ((on_chain_price - real_world_price) / real_world_price) * 100
        
        if deviation_pct > 0:
            direction = "OVERVALUED"
        elif deviation_pct < 0:
            direction = "UNDERVALUED"
        else:
            direction = "ALIGNED"
        
        is_significant = abs(deviation_pct) > 0.5
        
        return {
            "deviation_pct": round(deviation_pct, 4),
            "direction": direction,
            "is_significant": is_significant,
            "on_chain_price": on_chain_price,
            "real_world_price": real_world_price,
            "abs_deviation": abs(deviation_pct)
        }
    
    def check_arbitrage_opportunity(
        self,
        symbol: str,
        on_chain_price: float,
        total_fees_pct: float = 0.35,
        min_profit_pct: float = 0.15
    ) -> Optional[Dict]:
        """Check if there's an arbitrage opportunity for a stock token"""
        if self.is_us_market_open():
            return None
        
        real_price = self.get_real_world_price(symbol)
        if real_price is None:
            return None
        
        deviation_info = self.calculate_price_deviation(on_chain_price, real_price)
        
        if not deviation_info["is_significant"]:
            return None
        
        potential_profit_pct = deviation_info["abs_deviation"] - total_fees_pct
        
        if potential_profit_pct < min_profit_pct:
            return None
        
        if deviation_info["direction"] == "UNDERVALUED":
            action = "BUY_ONCHAIN"
            description = f"Buy {symbol} on-chain at ${on_chain_price:.2f}, real value is ${real_price:.2f}"
        else:
            action = "SELL_ONCHAIN"
            description = f"Sell {symbol} on-chain at ${on_chain_price:.2f}, real value is ${real_price:.2f}"
        
        return {
            "symbol": symbol,
            "action": action,
            "description": description,
            "on_chain_price": on_chain_price,
            "real_world_price": real_price,
            "deviation_pct": deviation_info["deviation_pct"],
            "potential_profit_pct": round(potential_profit_pct, 4),
            "total_fees_pct": total_fees_pct,
            "market_status": self.get_market_status()["status"]
        }
