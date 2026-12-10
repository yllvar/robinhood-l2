from web3 import Web3
from typing import Optional
import os


class Signer:
    """Handles transaction signing"""
    
    def __init__(self, w3: Web3, private_key: Optional[str] = None):
        self.w3 = w3
        if private_key is None:
            private_key = os.getenv('PRIVATE_KEY')
        
        if private_key:
            self.account = self.w3.eth.account.from_key(private_key)
        else:
            self.account = None
    
    def sign_transaction(self, transaction: dict) -> dict:
        """Sign a transaction"""
        if self.account is None:
            raise ValueError("No account configured for signing")
        
        signed = self.w3.eth.account.sign_transaction(transaction, self.account.key)
        return signed
    
    def get_address(self) -> str:
        """Get the signer's address"""
        if self.account is None:
            raise ValueError("No account configured")
        return self.account.address
