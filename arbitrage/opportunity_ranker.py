from typing import List
from decimal import Decimal
from .profit_calculator import Opportunity


class OpportunityRanker:
    """Ranks and sorts arbitrage opportunities"""
    
    def __init__(self):
        pass
    
    def rank_by_net_profit(self, opportunities: List[Opportunity]) -> List[Opportunity]:
        """Rank opportunities by net profit (descending)"""
        return sorted(opportunities, key=lambda x: x.net_profit, reverse=True)
    
    def rank_by_roi(self, opportunities: List[Opportunity]) -> List[Opportunity]:
        """Rank opportunities by ROI (descending)"""
        return sorted(opportunities, key=lambda x: x.roi, reverse=True)
    
    def rank_by_confidence(self, opportunities: List[Opportunity]) -> List[Opportunity]:
        """Rank opportunities by confidence (descending)"""
        return sorted(opportunities, key=lambda x: x.confidence, reverse=True)
    
    def rank_by_hops(self, opportunities: List[Opportunity]) -> List[Opportunity]:
        """Rank opportunities by hop count (ascending - fewer hops is better)"""
        return sorted(opportunities, key=lambda x: x.route.hop_count)
    
    def rank_composite(
        self,
        opportunities: List[Opportunity],
        profit_weight: float = 0.4,
        roi_weight: float = 0.3,
        confidence_weight: float = 0.2,
        hop_weight: float = 0.1
    ) -> List[Opportunity]:
        """
        Rank opportunities using composite score
        Weights should sum to 1.0
        """
        if not opportunities:
            return []
        
        # Normalize metrics
        max_profit = max(opp.net_profit for opp in opportunities) if opportunities else 1
        max_roi = max(opp.roi for opp in opportunities) if opportunities else Decimal(1)
        max_hops = max(opp.route.hop_count for opp in opportunities) if opportunities else 1
        
        scored = []
        for opp in opportunities:
            # Normalize each metric to 0-1 range
            profit_score = opp.net_profit / max_profit if max_profit > 0 else 0
            roi_score = float(opp.roi / max_roi) if max_roi > 0 else 0
            confidence_score = opp.confidence
            hop_score = 1 - (opp.route.hop_count / max_hops) if max_hops > 0 else 1
            
            # Calculate composite score
            composite_score = (
                profit_weight * profit_score +
                roi_weight * roi_score +
                confidence_weight * confidence_score +
                hop_weight * hop_score
            )
            
            scored.append((composite_score, opp))
        
        # Sort by composite score descending
        scored.sort(key=lambda x: x[0], reverse=True)
        
        return [opp for score, opp in scored]
    
    def get_top_n(self, opportunities: List[Opportunity], n: int) -> List[Opportunity]:
        """Get top N opportunities by composite ranking"""
        ranked = self.rank_composite(opportunities)
        return ranked[:n]
