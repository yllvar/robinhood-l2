from typing import Optional
import requests


class TelegramAlert:
    """Send arbitrage alerts via Telegram"""
    
    def __init__(self, bot_token: Optional[str] = None, chat_id: Optional[str] = None):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}" if bot_token else None
    
    def send_alert(self, message: str) -> bool:
        """Send an alert message"""
        if not self.base_url or not self.chat_id:
            print(f"[Telegram] {message}")
            return True
        
        try:
            url = f"{self.base_url}/sendMessage"
            data = {
                'chat_id': self.chat_id,
                'text': message,
                'parse_mode': 'HTML'
            }
            response = requests.post(url, json=data, timeout=10)
            return response.status_code == 200
        except Exception as e:
            print(f"Failed to send Telegram alert: {e}")
            return False
    
    def send_opportunity_alert(self, opportunity) -> bool:
        """Send a formatted arbitrage opportunity alert"""
        message = (
            f"<b>🚀 Arbitrage Opportunity Detected!</b>\n\n"
            f"<b>Route:</b> {' → '.join(opportunity.route.tokens)}\n"
            f"<b>Hops:</b> {opportunity.route.hop_count}\n"
            f"<b>Gross Profit:</b> {opportunity.gross_profit}\n"
            f"<b>Net Profit:</b> {opportunity.net_profit}\n"
            f"<b>ROI:</b> {opportunity.roi:.4%}\n"
            f"<b>Confidence:</b> {opportunity.confidence:.2%}\n"
            f"<b>Gas Cost:</b> {opportunity.gas_cost}\n"
        )
        return self.send_alert(message)
