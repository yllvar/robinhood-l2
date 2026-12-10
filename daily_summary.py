#!/usr/bin/env python3
"""Standalone daily summary report for Robinhood L2 arbitrage bot"""

import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path

DEVIATION_LOG_FILE = Path("deviation_log.csv")

def generate_summary():
    """Generate daily summary report"""
    if not DEVIATION_LOG_FILE.exists():
        return "No deviation data available yet."
    
    df = pd.read_csv(DEVIATION_LOG_FILE)
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    
    # Filter to last 24 hours
    now = pd.Timestamp.now()
    last_24h = df[df['timestamp'] > now - timedelta(hours=24)]
    
    if last_24h.empty:
        # Try last 7 days if no 24h data
        last_7d = df[df['timestamp'] > now - timedelta(days=7)]
        if last_7d.empty:
            return "No data in last 24 hours or 7 days."
        last_24h = last_7d
        time_range = "7 days"
    else:
        time_range = "24 hours"
    
    # Summary stats
    total_readings = len(last_24h)
    unique_symbols = last_24h['symbol'].nunique()
    unique_pools = last_24h['pool_address'].nunique()
    
    # Deviation stats (filter out -100% which are dead pools with on_chain_price = 0)
    valid_mask = last_24h['deviation_pct'] > -99
    valid_dev = last_24h.loc[valid_mask, 'deviation_pct']
    abs_dev = valid_dev.abs()
    max_dev = abs_dev.max()
    avg_dev = abs_dev.mean()
    median_dev = abs_dev.median()
    
    # Opportunities (deviation > 0.3% after fees)
    opp_mask = abs_dev > 0.3
    opp_count = opp_mask.sum()
    
    # Format liquidity in readable form
    def format_liquidity(val):
        if val >= 1e18:
            return f"${val/1e18:.1f}T"
        elif val >= 1e15:
            return f"${val/1e15:.1f}B"
        elif val >= 1e12:
            return f"${val/1e12:.1f}M"
        elif val >= 1e9:
            return f"${val/1e9:.1f}K"
        else:
            return f"${val:.0f}"
    
    # Top deviations by symbol (excluding dead pools)
    valid_df = last_24h[last_24h['deviation_pct'] > -99]
    symbol_stats = valid_df.groupby('symbol').agg({
        'deviation_pct': ['mean', 'max', 'count'],
        'liquidity': 'mean'
    }).round(4)
    symbol_stats.columns = ['avg_dev', 'max_dev', 'readings', 'avg_liquidity']
    symbol_stats = symbol_stats.sort_values('max_dev', key=abs, ascending=False)
    
    # Build report
    report = []
    report.append("="*60)
    report.append("📊 DAILY ARBITRAGE SUMMARY")
    report.append("="*60)
    report.append(f"📅 {now.strftime('%Y-%m-%d %H:%M UTC')}")
    report.append(f"📈 Last {time_range}: {total_readings} readings | {unique_symbols} tokens | {unique_pools} pools")
    report.append("")
    report.append("DEVIATION STATS:")
    report.append(f"  Max: {max_dev:.2f}% | Avg: {avg_dev:.2f}% | Median: {median_dev:.2f}%")
    report.append(f"  Opportunities (>{0.3}%): {opp_count}")
    report.append("")
    report.append("TOP TOKENS BY MAX DEVIATION:")
    for sym, row in symbol_stats.head(10).iterrows():
        liq = format_liquidity(row['avg_liquidity'])
        report.append(f"  {sym}: max={row['max_dev']:.2f}% avg={row['avg_dev']:.2f}% ({int(row['readings'])} readings, liq={liq})")
    
    # Market status breakdown
    market_status = last_24h['market_status'].value_counts()
    report.append("")
    report.append("MARKET STATUS:")
    for status, count in market_status.items():
        report.append(f"  {status}: {count} readings")
    
    # Liquidity changes
    report.append("")
    report.append("LIQUIDITY CHANGES (top 5 by absolute change):")
    for sym in symbol_stats.head(5).index:
        sym_data = last_24h[last_24h['symbol'] == sym]
        if len(sym_data) > 1:
            first_liq = sym_data.iloc[0]['liquidity']
            last_liq = sym_data.iloc[-1]['liquidity']
            change = ((last_liq - first_liq) / first_liq) * 100 if first_liq > 0 else 0
            report.append(f"  {sym}: {change:+.1f}% ({format_liquidity(first_liq)} → {format_liquidity(last_liq)})")
    
    report.append("")
    report.append("="*60)
    
    return "\n".join(report)

if __name__ == "__main__":
    print(generate_summary())
