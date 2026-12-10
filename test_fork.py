#!/usr/bin/env python3
"""Flash Swap Fork Test - minimal, focused"""

import subprocess, time, json, sys, os
from decimal import Decimal

RPC_URL = os.getenv("RPC_URL", "https://rpc.mainnet.chain.robinhood.com")
FORK_RPC = "http://127.0.0.1:8545"
PRIVATE_KEY = os.getenv("PRIVATE_KEY", "0x<your-private-key>")
MY = "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266"

USDG = "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168"
NVDA = "0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC"
NVDA_LOW = "0xd4EB21209C4D6093f80B5b84f5C45cc093EA14a3"
NVDA_HIGH = "0xb944cec30bd4175855215d767adc81f39e5f7e2b"
SWAP_ROUTER = "0xCaf681a66D020601342297493863E78C959E5cb2"

ABI_PATH = "/Users/apple/robinhood-l2/out/FlashSwapArbitrage.sol/FlashSwapArbitrage.json"

EXECUTE_ABI = [
    {"inputs":[{"name":"executor","type":"address"},{"name":"enabled","type":"bool"}],"name":"setExecutor","outputs":[],"stateMutability":"nonpayable","type":"function"},
    {"inputs":[{"name":"pool","type":"address"},{"name":"tokenToBorrow","type":"address"},{"name":"amountToBorrow","type":"uint256"},{"name":"route","type":"tuple[]","components":[{"name":"pool","type":"address"},{"name":"tokenIn","type":"address"},{"name":"tokenOut","type":"address"},{"name":"fee","type":"uint24"},{"name":"amountIn","type":"uint256"},{"name":"minAmountOut","type":"uint256"},{"name":"sqrtPriceLimitX96","type":"uint160"}]},{"name":"minProfit","type":"uint256"},{"name":"deadline","type":"uint256"}],"name":"executeFlashSwapArbitrage","outputs":[],"stateMutability":"nonpayable","type":"function"},
    {"inputs":[],"name":"getStats","outputs":[{"name":"trades","type":"uint256"},{"name":"failures","type":"uint256"},{"name":"totalProfit","type":"uint256"},{"name":"accumulated","type":"uint256"}],"stateMutability":"view","type":"function"},
]

ERC20 = [
    {"inputs":[{"name":"_owner","type":"address"}],"name":"balanceOf","outputs":[{"name":"","type":"uint256"}],"stateMutability":"view","type":"function"},
    {"inputs":[{"name":"spender","type":"address"},{"name":"amount","type":"uint256"}],"name":"approve","outputs":[{"name":"","type":"bool"}],"stateMutability":"nonpayable","type":"function"},
    {"inputs":[{"name":"to","type":"address"},{"name":"amount","type":"uint256"}],"name":"transfer","outputs":[{"name":"","type":"bool"}],"stateMutability":"nonpayable","type":"function"},
    {"inputs":[{"name":"owner","type":"address"},{"name":"spender","type":"address"}],"name":"allowance","outputs":[{"name":"","type":"uint256"}],"stateMutability":"view","type":"function"},
]


def rpc(w3, method, params):
    return w3.provider.make_request(method, params)


def main():
    from web3 import Web3
    w3 = Web3(Web3.HTTPProvider(FORK_RPC))

    print("FLASH SWAP FORK TEST")
    print("=" * 50)

    anvil = subprocess.Popen(
        ["anvil", "--fork-url", RPC_URL, "--port", "8545", "--block-time", "1"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    time.sleep(3)
    assert w3.is_connected()
    print(f"Block: {w3.eth.block_number}")

    try:
        # Fund our account with ETH and USDG
        rpc(w3, "anvil_setBalance", [MY, hex(100 * 10**18)])
        rpc(w3, "anvil_impersonateAccount", [MY])

        # Get USDG by impersonating the low-fee pool
        rpc(w3, "anvil_impersonateAccount", [NVDA_LOW])
        usdg = w3.eth.contract(address=w3.to_checksum_address(USDG), abi=ERC20)
        pool_nonce = w3.eth.get_transaction_count(w3.to_checksum_address(NVDA_LOW))
        tx = usdg.functions.transfer(MY, 10000 * 10**6).build_transaction({
            "from": w3.to_checksum_address(NVDA_LOW),
            "nonce": pool_nonce,
            "gas": 100000,
        })
        signed = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
        w3.eth.send_raw_transaction(signed.raw_transaction)
        w3.eth.wait_for_transaction_receipt(signed.hash)
        rpc(w3, "anvil_stopImpersonatingAccount", [NVDA_LOW])

        balance = usdg.functions.balanceOf(w3.to_checksum_address(MY)).call()
        print(f"USDG balance: {balance / 10**6:.0f}")

        # Step 1: Direct swap test (USDG -> NVDA on 0.05% pool)
        print("\n--- Direct SwapRouter test ---")
        router_abi = [{"inputs":[{"components":[{"name":"tokenIn","type":"address"},{"name":"tokenOut","type":"address"},{"name":"fee","type":"uint24"},{"name":"recipient","type":"address"},{"name":"deadline","type":"uint256"},{"name":"amountIn","type":"uint256"},{"name":"amountOutMinimum","type":"uint256"},{"name":"sqrtPriceLimitX96","type":"uint160"}],"name":"params","type":"tuple"}],"name":"exactInputSingle","outputs":[{"name":"amountOut","type":"uint256"}],"stateMutability":"nonpayable","type":"function"}]
        router = w3.eth.contract(address=w3.to_checksum_address(SWAP_ROUTER), abi=router_abi)
        nvda_contract = w3.eth.contract(address=w3.to_checksum_address(NVDA), abi=ERC20)

        test_amt = 10 * 10**6
        # Approve
        tx = usdg.functions.approve(w3.to_checksum_address(SWAP_ROUTER), test_amt).build_transaction({
            "from": MY, "nonce": w3.eth.get_transaction_count(MY), "gas": 100000,
            "gasPrice": w3.to_wei(0.0641, "gwei"),
        })
        signed = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
        w3.eth.send_raw_transaction(signed.raw_transaction)
        w3.eth.wait_for_transaction_receipt(signed.hash)

        nvda_before = nvda_contract.functions.balanceOf(w3.to_checksum_address(MY)).call()
        tx = router.functions.exactInputSingle({
            "tokenIn": w3.to_checksum_address(USDG),
            "tokenOut": w3.to_checksum_address(NVDA),
            "fee": 500,
            "recipient": w3.to_checksum_address(MY),
            "deadline": int(time.time()) + 300,
            "amountIn": test_amt,
            "amountOutMinimum": 1,
            "sqrtPriceLimitX96": 0,
        }).build_transaction({
            "from": MY, "nonce": w3.eth.get_transaction_count(MY),
            "gas": 500000, "gasPrice": w3.to_wei(0.0641, "gwei"),
        })
        signed = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
        if receipt.status == 1:
            nvda_after = nvda_contract.functions.balanceOf(w3.to_checksum_address(MY)).call()
            print(f"Direct swap OK: got {(nvda_after - nvda_before) / 1e12:.4f} NVDA")
        else:
            print(f"Direct swap FAILED")
            try:
                w3.eth.call(tx)
            except Exception as e:
                print(f"Error: {str(e)[:300]}")

        # Step 2: Flash swap
        print("\n--- Flash swap test ---")
        with open(ABI_PATH) as f:
            bytecode = json.load(f)["bytecode"]["object"]
        contract = w3.eth.contract(abi=EXECUTE_ABI, bytecode=bytecode)
        tx = contract.constructor().build_transaction({
            "from": MY, "nonce": w3.eth.get_transaction_count(MY),
            "gas": 5000000, "gasPrice": w3.to_wei(0.0641, "gwei"),
        })
        signed = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        addr = receipt["contractAddress"]
        print(f"Deployed: {addr}")
        contract = w3.eth.contract(address=w3.to_checksum_address(addr), abi=EXECUTE_ABI)

        # Whitelist
        tx = contract.functions.setExecutor(MY, True).build_transaction({
            "from": MY, "nonce": w3.eth.get_transaction_count(MY),
            "gas": 100000, "gasPrice": w3.to_wei(0.0641, "gwei"),
        })
        signed = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
        w3.eth.send_raw_transaction(signed.raw_transaction)
        w3.eth.wait_for_transaction_receipt(signed.hash)

        # Route: USDG -> NVDA (1-hop)
        route = [{
            "pool": w3.to_checksum_address(NVDA_LOW),
            "tokenIn": w3.to_checksum_address(USDG),
            "tokenOut": w3.to_checksum_address(NVDA),
            "fee": 500,
            "amountIn": 1,
            "minAmountOut": 1,
            "sqrtPriceLimitX96": 0,
        }]
        amount_borrow = 100 * 10**6

        tx = contract.functions.executeFlashSwapArbitrage(
            w3.to_checksum_address(NVDA_HIGH),
            w3.to_checksum_address(USDG),
            amount_borrow,
            route, 0, int(time.time()) + 300,
        ).build_transaction({
            "from": MY, "nonce": w3.eth.get_transaction_count(MY),
            "gas": 2000000, "gasPrice": w3.to_wei(0.0641, "gwei"), "chainId": 4663,
        })

        try:
            gas = w3.eth.estimate_gas(tx)
            tx["gas"] = int(gas * 1.2)
            print(f"Gas: {gas:,}")
        except Exception as e:
            print(f"Gas estimation FAILED: {e}")
            try:
                w3.eth.call(tx)
            except Exception as inner:
                print(f"Revert: {str(inner)[:500]}")
            tx["gas"] = 2000000

        signed = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)

        if receipt.status == 1:
            print(f"\nSUCCESS! Gas: {receipt.gasUsed:,}")
            stats = contract.functions.getStats().call()
            print(f"Stats: trades={stats[0]}, profit={stats[2]}")
        else:
            print(f"\nFAILED TX: {tx_hash.hex()}")

    finally:
        anvil.kill()
        print("\nDone")


if __name__ == "__main__":
    main()
