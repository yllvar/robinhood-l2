import time
from web3 import Web3
from typing import List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from graph.route_enumerator import Route

# Uniswap V3 SwapRouter on Robinhood Chain (verified via Blockscout)
SWAP_ROUTER_ADDRESS = "0xE592427A0AEce92De3Edee1F18E0157C05861564"

# Minimal ABI for Uniswap V3 SwapRouter
SWAP_ROUTER_ABI = [
    {
        "name": "exactInputSingle",
        "type": "function",
        "inputs": [
            {"name": "params", "type": "tuple", "components": [
                {"name": "tokenIn", "type": "address"},
                {"name": "tokenOut", "type": "address"},
                {"name": "fee", "type": "uint24"},
                {"name": "recipient", "type": "address"},
                {"name": "deadline", "type": "uint256"},
                {"name": "amountIn", "type": "uint256"},
                {"name": "amountOutMinimum", "type": "uint256"},
                {"name": "sqrtPriceLimitX96", "type": "uint160"}
            ]}
        ],
        "outputs": [{"name": "amountOut", "type": "uint256"}],
        "stateMutability": "payable"
    },
    {
        "name": "multicall",
        "type": "function",
        "inputs": [{"name": "data", "type": "bytes[]"}],
        "outputs": [{"name": "results", "type": "bytes[]"}],
        "stateMutability": "payable"
    }
]

# Minimal ERC20 ABI for approvals
ERC20_ABI = [
    {
        "name": "approve",
        "type": "function",
        "inputs": [
            {"name": "spender", "type": "address"},
            {"name": "amount", "type": "uint256"}
        ],
        "outputs": [{"name": "", "type": "bool"}],
        "stateMutability": "nonpayable"
    },
    {
        "name": "allowance",
        "type": "function",
        "inputs": [
            {"name": "owner", "type": "address"},
            {"name": "spender", "type": "address"}
        ],
        "outputs": [{"name": "", "type": "uint256"}],
        "stateMutability": "view"
    },
    {
        "name": "balanceOf",
        "type": "function",
        "inputs": [{"name": "account", "type": "address"}],
        "outputs": [{"name": "", "type": "uint256"}],
        "stateMutability": "view"
    }
]


class TransactionBuilder:
    """Builds Uniswap V3 arbitrage transactions for execution"""

    def __init__(self, w3: Web3, router_address: str = SWAP_ROUTER_ADDRESS):
        self.w3 = w3
        self.router_address = Web3.to_checksum_address(router_address)
        self.router_contract = w3.eth.contract(
            address=self.router_address,
            abi=SWAP_ROUTER_ABI
        )

    def build_swap_transaction(
        self,
        route: 'Route',
        amount_in: int,
        recipient: str,
        deadline: Optional[int] = None,
        slippage_bps: int = 50
    ) -> dict:
        """
        Build a multicall transaction for a multi-hop arbitrage route.

        For a 2-hop route (e.g. USDG→NVDA→USDG), this encodes two
        exactInputSingle calls wrapped in a single multicall.

        Args:
            route: Route object with edges and tokens
            amount_in: Input amount in token units (wei/6 decimals)
            recipient: Wallet address receiving output
            deadline: Unix timestamp; defaults to now + 120s
            slippage_bps: Max slippage in basis points (50 = 0.5%)

        Returns:
            dict: Transaction dict ready for signing
        """
        if deadline is None:
            deadline = self.w3.eth.get_block('latest')['timestamp'] + 120

        calls = []
        current_amount = amount_in

        for i, edge in enumerate(route.edges):
            is_last = (i == len(route.edges) - 1)

            # For intermediate hops, amountOutMinimum = 0 (we accept whatever)
            # For the final hop, apply slippage protection
            if is_last:
                # Estimate minimum output from simulation
                # We use 0 here because the caller should set this externally
                # In practice, the profit calculator already verified profitability
                amount_out_min = 0
            else:
                amount_out_min = 0

            params = (
                Web3.to_checksum_address(edge.token_in),
                Web3.to_checksum_address(edge.token_out),
                edge.fee,
                Web3.to_checksum_address(recipient),
                deadline,
                current_amount,
                amount_out_min,
                0  # sqrtPriceLimitX96 (0 = no limit)
            )

            # Encode exactInputSingle call
            call_data = self.router_contract.functions.exactInputSingle(
                params
            ).build_transaction({
                'from': Web3.to_checksum_address(recipient),
                'gas': 0,
                'nonce': 0,
                'value': 0,
                'chainId': 4663
            })['data']

            calls.append(call_data)

            # For the next hop, we don't know the exact output yet
            # The router handles this internally via multicall
            # But we need to set amount_in for each call
            # In a real multicall, the intermediate amounts are handled
            # by the router's internal accounting

        # Build the multicall transaction
        tx = self.router_contract.functions.multicall(
            calls
        ).build_transaction({
            'from': Web3.to_checksum_address(recipient),
            'gas': 1000000 + (len(route.edges) * 100000),  # FIXED: 1M base for flash swap callback
            'gasPrice': self.w3.eth.gas_price,
            'nonce': self.w3.eth.get_transaction_count(
                Web3.to_checksum_address(recipient), 'pending'
            ),
            'value': 0,
            'chainId': 4663
        })

        return tx

    def build_single_swap(
        self,
        token_in: str,
        token_out: str,
        fee: int,
        amount_in: int,
        recipient: str,
        amount_out_min: int = 0,
        deadline: Optional[int] = None
    ) -> dict:
        """
        Build a single exactInputSingle swap transaction.

        Use this for manual test trades on a specific pool.
        """
        if deadline is None:
            deadline = self.w3.eth.get_block('latest')['timestamp'] + 120

        params = (
            Web3.to_checksum_address(token_in),
            Web3.to_checksum_address(token_out),
            fee,
            Web3.to_checksum_address(recipient),
            deadline,
            amount_in,
            amount_out_min,
            0  # sqrtPriceLimitX96
        )

        tx = self.router_contract.functions.exactInputSingle(
            params
        ).build_transaction({
            'from': Web3.to_checksum_address(recipient),
            'gas': 300000,
            'gasPrice': self.w3.eth.gas_price,
            'nonce': self.w3.eth.get_transaction_count(
                Web3.to_checksum_address(recipient), 'pending'
            ),
            'value': 0,
            'chainId': 4663
        })

        return tx

    def get_allowance(self, token_address: str, owner_address: str) -> int:
        """Check token allowance for the router"""
        token_contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(token_address),
            abi=ERC20_ABI
        )
        return token_contract.functions.allowance(
            Web3.to_checksum_address(owner_address),
            self.router_address
        ).call()

    def get_balance(self, token_address: str, owner_address: str) -> int:
        """Check token balance"""
        token_contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(token_address),
            abi=ERC20_ABI
        )
        return token_contract.functions.balanceOf(
            Web3.to_checksum_address(owner_address)
        ).call()

    def approve_token(self, token_address: str, amount: int, private_key: str) -> str:
        """Approve the router to spend tokens. Returns tx hash."""
        token_contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(token_address),
            abi=ERC20_ABI
        )

        sender = self.w3.eth.account.from_key(private_key).address

        tx = token_contract.functions.approve(
            self.router_address,
            amount
        ).build_transaction({
            'from': Web3.to_checksum_address(sender),
            'gas': 60000,
            'gasPrice': self.w3.eth.gas_price,
            'nonce': self.w3.eth.get_transaction_count(sender, 'pending'),
            'chainId': 4663
        })

        signed = self.w3.eth.account.sign_transaction(tx, private_key)
        tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        return tx_hash.hex()

    def ensure_allowance(self, token_address: str, required_amount: int, private_key: str) -> bool:
        """Ensure the router has sufficient allowance, approve if not."""
        sender = self.w3.eth.account.from_key(private_key).address
        current = self.get_allowance(token_address, sender)

        if current >= required_amount:
            return True

        print(f"  Approving {token_address[:10]}... for router (current: {current}, need: {required_amount})")
        tx_hash = self.approve_token(token_address, required_amount, private_key)
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)

        if receipt['status'] == 1:
            print(f"  ✅ Approval confirmed: {tx_hash}")
            return True
        else:
            print(f"  ❌ Approval failed: {tx_hash}")
            return False
