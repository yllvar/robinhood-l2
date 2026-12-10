"""
Deviation Analysis Script
Analyzes logged stock token deviations to find peak profit windows.
Run: python analyze_deviations.py
"""

import pandas as pd
from pathlib import Path
from datetime import datetime

LOG_FILE = Path("deviation_log.csv")

def analyze_deviations():
    """Analyze deviation patterns to find peak arbitrage windows"""
    
    if not LOG_FILE.exists():
        print(f"❌ No deviation log found at {LOG_FILE}")
        print("   Run main.py first to collect deviation data.")
        return
    
    df = pd.read_csv(LOG_FILE)
    
    if len(df) < 5:
        print(f"⚠️  Only {len(df)} data points. Need more data for meaningful analysis.")
        print("   Run the bot for a few hours to collect more data.")
        return
    
    print("="*70)
    print("   Stock Token Deviation Analysis")
    print("="*70)
    print(f"\nTotal data points: {len(df)}")
    print(f"Time range: {df['timestamp'].min()} to {df['timestamp'].max()}")
    print(f"Market statuses: {df['market_status'].unique()}")
    
    # Convert timestamp
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df['hour'] = df['timestamp'].dt.hour
    df['day'] = df['timestamp'].dt.day_name()
    df['et_hour'] = df['et_time'].str.extract(r'(\d{2}):').astype(int)
    
    # Focus on each stock token
    for symbol in ['TSLA', 'AMZN', 'NFLX']:
        symbol_df = df[df['symbol'] == symbol]
        
        if len(symbol_df) == 0:
            continue
        
        print(f"\n{'='*70}")
        print(f"   {symbol} Analysis ({len(symbol_df)} data points)")
        print(f"{'='*70}")
        
        # Overall stats
        avg_dev = symbol_df['deviation_pct'].mean()
        min_dev = symbol_df['deviation_pct'].min()
        max_dev = symbol_df['deviation_pct'].max()
        
        print(f"\n📊 Overall Statistics:")
        print(f"   Average deviation: {avg_dev:+.4f}%")
        print(f"   Most negative:     {min_dev:+.4f}% (best buy signal)")
        print(f"   Most positive:     {max_dev:+.4f}% (best sell signal)")
        
        # Find best opportunities (most negative = on-chain cheap)
        best_buys = symbol_df.nsmallest(5, 'deviation_pct')
        
        print(f"\n🎯 Top 5 Buy Opportunities (on-chain undervalued):")
        print(f"   {'Timestamp':<25} {'ET Time':<20} {'Deviation':<12} {'On-Chain':<12} {'Real':<12}")
        print(f"   {'-'*80}")
        
        for _, row in best_buys.iterrows():
            print(f"   {str(row['timestamp']):<25} {row['et_time']:<20} {row['deviation_pct']:+.4f}%    ${row['on_chain_price']:<11} ${row['real_price']:<11}")
        
        # Peak hours analysis (by ET hour)
        if len(symbol_df) >= 10:
            print(f"\n⏰ Deviation by ET Hour (average):")
            hourly = symbol_df.groupby('et_hour')['deviation_pct'].agg(['mean', 'min', 'count'])
            hourly = hourly[hourly['count'] >= 2]  # Need at least 2 data points
            
            if len(hourly) > 0:
                print(f"   {'Hour (ET)':<12} {'Avg Deviation':<15} {'Min Deviation':<15} {'Samples':<10}")
                print(f"   {'-'*50}")
                
                for hour, row in hourly.sort_values('mean').iterrows():
                    marker = " ← BEST" if row['mean'] == hourly['mean'].min() else ""
                    print(f"   {hour:02d}:00        {row['mean']:+.4f}%       {row['min']:+.4f}%       {int(row['count']):<10}{marker}")
        
        # Day of week analysis
        if len(symbol_df) >= 10:
            print(f"\n📅 Deviation by Day of Week:")
            daily = symbol_df.groupby('day')['deviation_pct'].agg(['mean', 'min', 'count'])
            daily = daily[daily['count'] >= 2]
            
            if len(daily) > 0:
                print(f"   {'Day':<12} {'Avg Deviation':<15} {'Min Deviation':<15} {'Samples':<10}")
                print(f"   {'-'*50}")
                
                for day, row in daily.sort_values('mean').iterrows():
                    marker = " ← BEST" if row['mean'] == daily['mean'].min() else ""
                    print(f"   {day:<12} {row['mean']:+.4f}%       {row['min']:+.4f}%       {int(row['count']):<10}{marker}")
        
        # Market status analysis
        print(f"\n📈 Deviation by Market Status:")
        status_df = symbol_df.groupby('market_status')['deviation_pct'].agg(['mean', 'min', 'count'])
        
        for status, row in status_df.iterrows():
            marker = " ← OPPORTUNITY" if status != 'MARKET_OPEN' else ""
            print(f"   {status:<20} Avg: {row['mean']:+.4f}%  Min: {row['min']:+.4f}%  Samples: {int(row['count'])}{marker}")
    
    # Summary recommendations
    print(f"\n{'='*70}")
    print(f"   📋 Summary & Recommendations")
    print(f"{'='*70}")
    
    tsla_df = df[df['symbol'] == 'TSLA']
    if len(tsla_df) >= 5:
        # Find the best hour
        if len(tsla_df) >= 10:
            hourly_tsla = tsla_df.groupby('et_hour')['deviation_pct'].mean()
            best_hour = hourly_tsla.idxmin()
            best_dev = hourly_tsla.min()
            
            print(f"\n🎯 TSLA Peak Opportunity Window:")
            print(f"   Best hour: {best_hour:02d}:00 ET")
            print(f"   Average deviation at that hour: {best_dev:+.4f}%")
            
            if best_dev < -0.005:  # More than 0.5%
                print(f"   ✅ VIABLE: Deviation > 0.5% - consider executing during this window")
            else:
                print(f"   ⚠️  THIN: Deviation < 0.5% - wait for larger deviations or reduce trade size")
    
    print(f"\n💡 Next Steps:")
    print(f"   1. Run the bot for 24-48 hours to collect more data")
    print(f"   2. Re-run this script to identify patterns")
    print(f"   3. Focus on hours with avg deviation > 0.5%")
    print(f"   4. Test with $500-$1000 before scaling up")


if __name__ == "__main__":
    analyze_deviations()
