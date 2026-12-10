from typing import Optional
import requests


class DiscordAlert:
    """Send arbitrage alerts via Discord webhook"""
    
    def __init__(self, webhook_url: Optional[str] = None):
        self.webhook_url = webhook_url
    
    def send_alert(self, message: str) -> bool:
        """Send an alert message"""
        if not self.webhook_url:
            print(f"[Discord] {message}")
            return True
        
        try:
            data = {'content': message}
            response = requests.post(self.webhook_url, json=data, timeout=10)
            return response.status_code == 204
        except Exception as e:
            print(f"Failed to send Discord alert: {e}")
            return False
    
    def send_opportunity_alert(self, opportunity) -> bool:
        """Send a formatted arbitrage opportunity alert"""
        message = (
            f"🚀 **Arbitrage Opportunity Detected!**\n\n"
            f"**Route:** {' → '.join(opportunity.route.tokens)}\n"
            f"**Hops:** {opportunity.route.hop_count}\n"
            f"**Gross Profit:** {opportunity.gross_profit}\n"
            f"**Net Profit:** {opportunity.net_profit}\n"
            f"**ROI:** {opportunity.roi:.4%}\n"
            f"**Confidence:** {opportunity.confidence:.2%}\n"
            f"**Gas Cost:** {opportunity.gas_cost}\n"
        )
        return self.send_alert(message)
