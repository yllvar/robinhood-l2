from web3 import Web3
from typing import Optional, TYPE_CHECKING
from .signer import Signer
from .transaction_builder import TransactionBuilder

if TYPE_CHECKING:
    from graph.route_enumerator import Route


class Executor:
    """Executes arbitrage transactions"""
    
    def __init__(self, w3: Web3, signer: Signer, transaction_builder: TransactionBuilder):
        self.w3 = w3
        self.signer = signer
        self.transaction_builder = transaction_builder
    
    def execute_route(
        self,
        route: 'Route',
        amount_in: int,
        deadline: Optional[int] = None,
        slippage_bps: int = 50
    ) -> str:
        """
        Execute an arbitrage route via SwapRouter multicall.
        Returns transaction hash.
        """
        if deadline is None:
            deadline = self.w3.eth.get_block('latest')['timestamp'] + 120
        
        recipient = self.signer.get_address()
        
        tx = self.transaction_builder.build_swap_transaction(
            route=route,
            amount_in=amount_in,
            recipient=recipient,
            deadline=deadline,
            slippage_bps=slippage_bps
        )
        
        signed_tx = self.signer.sign_transaction(tx)
        tx_hash = self.w3.eth.send_raw_transaction(signed_tx.raw_transaction)
        
        return tx_hash.hex()
    
    def execute_single_swap(
        self,
        token_in: str,
        token_out: str,
        fee: int,
        amount_in: int,
        amount_out_min: int = 0,
        deadline: Optional[int] = None
    ) -> str:
        """
        Execute a single swap on a specific pool.
        Use for manual test trades.
        """
        if deadline is None:
            deadline = self.w3.eth.get_block('latest')['timestamp'] + 120
        
        recipient = self.signer.get_address()
        
        tx = self.transaction_builder.build_single_swap(
            token_in=token_in,
            token_out=token_out,
            fee=fee,
            amount_in=amount_in,
            recipient=recipient,
            amount_out_min=amount_out_min,
            deadline=deadline
        )
        
        signed_tx = self.signer.sign_transaction(tx)
        tx_hash = self.w3.eth.send_raw_transaction(signed_tx.raw_transaction)
        
        return tx_hash.hex()
    
    def wait_for_confirmation(self, tx_hash: str, timeout: int = 120) -> dict:
        """Wait for transaction confirmation"""
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout)
        return receipt
