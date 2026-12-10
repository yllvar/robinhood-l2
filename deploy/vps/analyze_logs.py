#!/usr/bin/env python3
"""
Robinhood L2 Arbitrage Bot - Log Analyzer
Generates comprehensive report from 24-hour monitoring data.

Usage:
    python analyze_logs.py /var/log/robinhood-l2/bot.log
    python analyze_logs.py bot_20250726_1600.log --output report.html
"""

import re
import json
import argparse
from datetime import datetime, timedelta
from collections import defaultdict
from pathlib import Path
from typing import List, Dict, Any


class Opportunity:
    """Represents a detected arbitrage opportunity"""
    def __init__(self, timestamp: datetime, route: str, hops: int, 
                 gross_profit: int, net_profit: int, roi: float, 
                 gas_cost: int, confidence: float):
        self.timestamp = timestamp
        self.route = route
        self.hops = hops
        self.gross_profit = gross_profit
        self.net_profit = net_profit
        self.roi = roi
        self.gas_cost = gas_cost
        self.confidence = confidence
        
    @property
    def profit_usd(self) -> float:
        return self.net_profit / 1_000_000
    
    @property
    def gas_usd(self) -> float:
        return self.gas_cost / 1_000_000


class LogAnalyzer:
    """Analyzes bot logs to extract metrics and patterns"""
    
    def __init__(self, log_file: Path):
        self.log_file = log_file
        self.opportunities: List[Opportunity] = []
        self.cycles: List[Dict] = []
        self.errors: List[Dict] = []
        self.start_time: datetime = None
        self.end_time: datetime = None
        self.total_cycles = 0
        self.pool_refreshes = 0
        
    def parse(self) -> 'LogAnalyzer':
        """Parse the log file and extract all data"""
        print(f"📂 Parsing {self.log_file}...")
        
        with open(self.log_file, 'r') as f:
            raw_content = f.read()
            raw_lines = raw_content.split('\n')
        
        print(f"   Total lines: {len(raw_lines)}")
        
        # Strip journald/systemd prefixes from lines
        # Format: "Jul 26 03:28:36 robinhood-l2 python[3868]: "
        cleaned_lines = []
        for line in raw_lines:
            # Match timestamp + hostname + process prefix and strip it
            cleaned = re.sub(r'^[A-Za-z]{3}\s+\d+\s+\d+:\d+:\d+\s+\S+\s+\S+:\s*', '', line)
            cleaned_lines.append(cleaned)
        
        content = '\n'.join(cleaned_lines)
        lines = cleaned_lines
        
        # Extract opportunities
        opp_pattern = re.compile(
            r'ROI:\s+([\d.]+)%.*?'  # ROI
            r'Net Profit:\s+(\d+).*?'  # Net profit
            r'Gross Profit:\s+(\d+).*?'  # Gross profit
            r'Gas Cost:\s+(\d+).*?'  # Gas cost
            r'Confidence:\s+([\d.]+)%',  # Confidence
            re.DOTALL
        )
        
        # Find all opportunity blocks (=== Top N Opportunities ===)
        opp_blocks = re.split(r'={3,}\s*Top \d+ Opportunities\s*={3,}', content)
        
        for block in opp_blocks[1:]:  # Skip first (before any opportunities)
            lines_in_block = block.split('\n')
            
            for i, line in enumerate(lines_in_block):
                if 'Route:' in line and '→' in line:
                    # Extract route info
                    route_match = re.search(r'Route:\s+(\S+)', line)
                    if route_match:
                        route = route_match.group(1)
                        hops = route.count('→') + 1
                        
                        # Look for metrics in next few lines
                        metrics_text = '\n'.join(lines_in_block[i:i+10])
                        
                        roi_match = re.search(r'ROI:\s+([\d.]+)%', metrics_text)
                        net_match = re.search(r'Net Profit:\s+([\d,]+)', metrics_text)
                        gross_match = re.search(r'Gross Profit:\s+([\d,]+)', metrics_text)
                        gas_match = re.search(r'Gas Cost:\s+([\d,]+)', metrics_text)
                        conf_match = re.search(r'Confidence:\s+([\d.]+)%', metrics_text)
                        
                        if roi_match and net_match:
                            # Strip commas from numbers (e.g., "789,847" -> "789847")
                            gross_val = gross_match.group(1).replace(',', '') if gross_match else '0'
                            net_val = net_match.group(1).replace(',', '')
                            gas_val = gas_match.group(1).replace(',', '') if gas_match else '0'
                            
                            opp = Opportunity(
                                timestamp=None,  # Would need timestamp from log line
                                route=route,
                                hops=hops,
                                gross_profit=int(gross_val),
                                net_profit=int(net_val),
                                roi=float(roi_match.group(1)),
                                gas_cost=int(gas_val),
                                confidence=float(conf_match.group(1)) if conf_match else 0
                            )
                            self.opportunities.append(opp)
        
        # Count cycles
        self.total_cycles = len(re.findall(r'Cycle \d+:', content))
        self.pool_refreshes = len(re.findall(r'Refreshing pool data', content))
        
        # Extract errors
        error_pattern = re.compile(r'(Error|ERROR|Exception|Traceback).*', re.IGNORECASE)
        for i, line in enumerate(lines):
            if error_pattern.search(line):
                self.errors.append({
                    'line': i + 1,
                    'message': line.strip()[:200]
                })
        
        print(f"   ✅ Found {len(self.opportunities)} opportunities")
        print(f"   ✅ Found {self.total_cycles} cycles")
        print(f"   ⚠️  Found {len(self.errors)} errors")
        
        return self
    
    def analyze(self) -> Dict[str, Any]:
        """Generate comprehensive analysis"""
        if not self.opportunities:
            return {"error": "No opportunities found in log"}
        
        # Basic stats
        rois = [opp.roi for opp in self.opportunities]
        profits = [opp.profit_usd for opp in self.opportunities]
        
        # Time-based analysis
        hourly_distribution = defaultdict(int)
        for opp in self.opportunities:
            if opp.timestamp:
                hour = opp.timestamp.hour
                hourly_distribution[hour] += 1
        
        # Route analysis
        route_stats = defaultdict(lambda: {'count': 0, 'avg_roi': [], 'total_profit': 0})
        for opp in self.opportunities:
            route_stats[opp.route]['count'] += 1
            route_stats[opp.route]['avg_roi'].append(opp.roi)
            route_stats[opp.route]['total_profit'] += opp.profit_usd
        
        # Hops analysis
        hops_stats = defaultdict(lambda: {'count': 0, 'avg_roi': 0})
        for opp in self.opportunities:
            hops_stats[opp.hops]['count'] += 1
        
        for hop_count in hops_stats:
            hop_opps = [o for o in self.opportunities if o.hops == hop_count]
            hops_stats[hop_count]['avg_roi'] = sum(o.roi for o in hop_opps) / len(hop_opps)
        
        # Calculate hourly opportunity rate
        runtime_hours = max(1, self.total_cycles / 60)  # Assuming 60 cycles per hour
        
        return {
            'summary': {
                'total_opportunities': len(self.opportunities),
                'total_cycles': self.total_cycles,
                'pool_refreshes': self.pool_refreshes,
                'runtime_hours': round(runtime_hours, 2),
                'opportunities_per_hour': round(len(self.opportunities) / runtime_hours, 2),
                'total_errors': len(self.errors)
            },
            'profitability': {
                'avg_roi_percent': round(sum(rois) / len(rois), 4),
                'min_roi_percent': round(min(rois), 4),
                'max_roi_percent': round(max(rois), 4),
                'avg_profit_usd': round(sum(profits) / len(profits), 4),
                'total_potential_profit_usd': round(sum(profits), 2),
                'best_opportunity_usd': round(max(profits), 4),
                'worst_opportunity_usd': round(min(profits), 4)
            },
            'routes': {
                route: {
                    'count': stats['count'],
                    'avg_roi': round(sum(stats['avg_roi']) / len(stats['avg_roi']), 4),
                    'total_profit_usd': round(stats['total_profit'], 2)
                }
                for route, stats in sorted(route_stats.items(), 
                                         key=lambda x: x[1]['count'], reverse=True)[:5]
            },
            'hops': dict(hops_stats),
            'hourly_distribution': dict(hourly_distribution),
            'confidence': {
                'avg_confidence': round(
                    sum(o.confidence for o in self.opportunities) / len(self.opportunities), 2
                ),
                'high_confidence_count': len([o for o in self.opportunities if o.confidence > 99])
            }
        }
    
    def generate_text_report(self, data: Dict) -> str:
        """Generate human-readable text report"""
        lines = [
            "=" * 70,
            "   🤖 Robinhood L2 Arbitrage Bot - 24-Hour Analysis Report",
            "=" * 70,
            "",
            f"📅 Analysis Period: {data['summary']['runtime_hours']} hours",
            f"📊 Total Opportunities: {data['summary']['total_opportunities']}",
            f"🔄 Total Cycles: {data['summary']['total_cycles']}",
            f"⚡ Opportunities/Hour: {data['summary']['opportunities_per_hour']}",
            f"🔄 Pool Refreshes: {data['summary']['pool_refreshes']}",
            f"❌ Errors: {data['summary']['total_errors']}",
            "",
            "-" * 70,
            "   💰 Profitability Metrics",
            "-" * 70,
            "",
            f"   Average ROI:          {data['profitability']['avg_roi_percent']:.4f}%",
            f"   ROI Range:            {data['profitability']['min_roi_percent']:.4f}% - {data['profitability']['max_roi_percent']:.4f}%",
            f"   Average Profit:       ${data['profitability']['avg_profit_usd']:.4f}",
            f"   Best Opportunity:     ${data['profitability']['best_opportunity_usd']:.4f}",
            f"   Total Potential:      ${data['profitability']['total_potential_profit_usd']:.2f}",
            "",
            "-" * 70,
            "   🛣️  Top Routes by Frequency",
            "-" * 70,
            "",
        ]
        
        for i, (route, stats) in enumerate(data['routes'].items(), 1):
            lines.append(f"   #{i} {route}")
            lines.append(f"      Count: {stats['count']} | Avg ROI: {stats['avg_roi']:.4f}% | Total: ${stats['total_profit_usd']}")
            lines.append("")
        
        lines.extend([
            "-" * 70,
            "   📊 Hops Analysis",
            "-" * 70,
            "",
        ])
        
        for hops, stats in sorted(data['hops'].items()):
            lines.append(f"   {hops} hops: {stats['count']} opportunities (avg ROI: {stats['avg_roi']:.4f}%)")
        
        lines.extend([
            "",
            "-" * 70,
            "   🎯 Confidence Metrics",
            "-" * 70,
            "",
            f"   Average Confidence: {data['confidence']['avg_confidence']:.2f}%",
            f"   High Confidence (>99%): {data['confidence']['high_confidence_count']} opportunities",
            "",
            "=" * 70,
            "   📈 Recommendations",
            "=" * 70,
            "",
        ])
        
        # Generate recommendations
        avg_roi = data['profitability']['avg_roi_percent']
        opp_per_hour = data['summary']['opportunities_per_hour']
        
        if avg_roi > 0.20 and opp_per_hour > 2:
            lines.append("   ✅ STRONG SIGNAL: Consistent opportunities with good ROI")
            lines.append(f"      Projected daily profit: ${data['profitability']['avg_profit_usd'] * opp_per_hour * 24:.2f}")
        elif avg_roi > 0.15:
            lines.append("   ⚠️  MODERATE: Opportunities exist but margins are tight")
            lines.append("      Consider reducing position size or waiting for better conditions")
        else:
            lines.append("   ❌ WEAK: Low ROI opportunities detected")
            lines.append("      Not recommended for live trading at this time")
        
        lines.extend([
            "",
            "   💡 Next Steps:",
            f"      1. Continue monitoring for {max(48, int(data['summary']['runtime_hours'] * 2))} more hours",
            "      2. Analyze during market hours (9:30 AM - 4:00 PM ET)",
            "      3. Compare weekend vs weekday patterns",
            "",
            "=" * 70,
        ])
        
        return '\n'.join(lines)
    
    def generate_html_report(self, data: Dict) -> str:
        """Generate HTML report"""
        html = f"""<!DOCTYPE html>
<html>
<head>
    <title>Robinhood L2 Bot - Analysis Report</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 40px; background: #f5f5f5; }}
        .container {{ max-width: 1000px; margin: 0 auto; background: white; padding: 40px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        h1 {{ color: #1a1a1a; border-bottom: 3px solid #00C805; padding-bottom: 10px; }}
        h2 {{ color: #333; margin-top: 30px; }}
        .metric {{ display: inline-block; margin: 10px 20px 10px 0; padding: 15px; background: #f8f9fa; border-radius: 6px; min-width: 150px; }}
        .metric-label {{ font-size: 12px; color: #666; text-transform: uppercase; }}
        .metric-value {{ font-size: 24px; font-weight: bold; color: #1a1a1a; margin-top: 5px; }}
        .positive {{ color: #00C805; }}
        .negative {{ color: #FF5000; }}
        .warning {{ color: #FF9900; }}
        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
        th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #eee; }}
        th {{ background: #f8f9fa; font-weight: 600; }}
        tr:hover {{ background: #f8f9fa; }}
        .recommendation {{ padding: 20px; border-radius: 6px; margin: 20px 0; }}
        .recommendation.strong {{ background: #e8f5e9; border-left: 4px solid #00C805; }}
        .recommendation.moderate {{ background: #fff3e0; border-left: 4px solid #FF9900; }}
        .recommendation.weak {{ background: #ffebee; border-left: 4px solid #FF5000; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>🤖 Robinhood L2 Arbitrage Bot</h1>
        <h2>24-Hour Analysis Report</h2>
        
        <div class="metrics">
            <div class="metric">
                <div class="metric-label">Runtime</div>
                <div class="metric-value">{data['summary']['runtime_hours']}h</div>
            </div>
            <div class="metric">
                <div class="metric-label">Opportunities</div>
                <div class="metric-value">{data['summary']['total_opportunities']}</div>
            </div>
            <div class="metric">
                <div class="metric-label">Opportunities/Hour</div>
                <div class="metric-value {'positive' if data['summary']['opportunities_per_hour'] > 2 else 'warning'}">{data['summary']['opportunities_per_hour']}</div>
            </div>
            <div class="metric">
                <div class="metric-label">Avg ROI</div>
                <div class="metric-value {'positive' if data['profitability']['avg_roi_percent'] > 0.2 else 'warning'}">{data['profitability']['avg_roi_percent']:.4f}%</div>
            </div>
        </div>
        
        <h2>💰 Profitability Analysis</h2>
        <table>
            <tr><th>Metric</th><th>Value</th></tr>
            <tr><td>Average ROI</td><td>{data['profitability']['avg_roi_percent']:.4f}%</td></tr>
            <tr><td>ROI Range</td><td>{data['profitability']['min_roi_percent']:.4f}% - {data['profitability']['max_roi_percent']:.4f}%</td></tr>
            <tr><td>Average Profit per Trade</td><td>${data['profitability']['avg_profit_usd']:.4f}</td></tr>
            <tr><td>Best Opportunity</td><td class="positive">${data['profitability']['best_opportunity_usd']:.4f}</td></tr>
            <tr><td>Total Potential Profit (24h)</td><td class="positive">${data['profitability']['total_potential_profit_usd']:.2f}</td></tr>
        </table>
        
        <h2>🛣️ Route Performance</h2>
        <table>
            <tr><th>Route</th><th>Count</th><th>Avg ROI</th><th>Total Profit</th></tr>
"""
        
        for route, stats in data['routes'].items():
            html += f"            <tr><td>{route}</td><td>{stats['count']}</td><td>{stats['avg_roi']:.4f}%</td><td>${stats['total_profit_usd']}</td></tr>\n"
        
        # Recommendation
        avg_roi = data['profitability']['avg_roi_percent']
        opp_per_hour = data['summary']['opportunities_per_hour']
        
        if avg_roi > 0.20 and opp_per_hour > 2:
            rec_class = "strong"
            rec_title = "✅ STRONG SIGNAL"
            rec_text = f"Consistent opportunities with good ROI. Projected daily profit: ${data['profitability']['avg_profit_usd'] * opp_per_hour * 24:.2f}"
        elif avg_roi > 0.15:
            rec_class = "moderate"
            rec_title = "⚠️ MODERATE"
            rec_text = "Opportunities exist but margins are tight. Consider reducing position size."
        else:
            rec_class = "weak"
            rec_title = "❌ WEAK"
            rec_text = "Low ROI opportunities detected. Not recommended for live trading."
        
        html += f"""        </table>
        
        <h2>🎯 Recommendation</h2>
        <div class="recommendation {rec_class}">
            <strong>{rec_title}</strong><br>
            {rec_text}
        </div>
        
        <h2>💡 Next Steps</h2>
        <ol>
            <li>Continue monitoring for {max(48, int(data['summary']['runtime_hours'] * 2))} more hours</li>
            <li>Analyze during market hours (9:30 AM - 4:00 PM ET)</li>
            <li>Compare weekend vs weekday patterns</li>
            <li>Review gas costs during peak congestion</li>
        </ol>
        
        <p style="margin-top: 40px; padding-top: 20px; border-top: 1px solid #eee; color: #666; font-size: 12px;">
            Report generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        </p>
    </div>
</body>
</html>"""
        
        return html


def main():
    parser = argparse.ArgumentParser(description='Analyze Robinhood L2 bot logs')
    parser.add_argument('log_file', type=Path, help='Path to log file')
    parser.add_argument('--output', '-o', type=Path, help='Output file (default: stdout)')
    parser.add_argument('--format', '-f', choices=['text', 'html', 'json'], 
                       default='text', help='Output format')
    
    args = parser.parse_args()
    
    if not args.log_file.exists():
        print(f"❌ Log file not found: {args.log_file}")
        return 1
    
    # Parse and analyze
    analyzer = LogAnalyzer(args.log_file)
    analyzer.parse()
    data = analyzer.analyze()
    
    if 'error' in data:
        print(f"❌ {data['error']}")
        return 1
    
    # Generate report
    if args.format == 'text':
        report = analyzer.generate_text_report(data)
    elif args.format == 'html':
        report = analyzer.generate_html_report(data)
    else:  # json
        report = json.dumps(data, indent=2)
    
    # Output
    if args.output:
        args.output.write_text(report)
        print(f"✅ Report saved to: {args.output}")
    else:
        print(report)
    
    return 0


if __name__ == '__main__':
    exit(main())
