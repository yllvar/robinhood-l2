# 🚀 FlashSwapArbitrage Contract Deployment Guide

> **Contract:** FlashSwapArbitrage.sol  
> **Chain:** Robinhood Chain (Chain ID 4663)  
> **Cost:** $0 (gas subsidized)  
> **Time:** ~2 minutes

---

## 📋 Pre-Deployment Checklist

| Item | Status | Notes |
|------|--------|-------|
| Bot wallet funded | ✅ | Has USDG + ETH for initial test |
| Verified addresses | ✅ | Factory, Router, tokens confirmed |
| VPS monitoring active | ✅ | 721+ opportunities collected |
| Private key ready | ✅ | For deployment transaction |
| RPC endpoint working | ✅ | https://rpc.mainnet.chain.robinhood.com |

---

## 🛠️ Step 1: Install Dependencies

### Option A: Using Foundry (Recommended)

```bash
# Install Foundry
curl -L https://foundry.paradigm.xyz | bash
foundryup

# Clone the repo (if not already)
cd /opt/robinhood-l2

# Install dependencies
forge install OpenZeppelin/openzeppelin-contracts --no-commit
forge install Uniswap/v3-core --no-commit
forge install Uniswap/v3-periphery --no-commit
```

### Option B: Using Hardhat

```bash
npm install --save-dev hardhat
npm install @openzeppelin/contracts @uniswap/v3-core @uniswap/v3-periphery
```

---

## 🔨 Step 2: Compile Contract

### Using Foundry

```bash
# Create foundry.toml if not exists
cat > foundry.toml << 'EOF'
[profile.default]
src = "contracts"
out = "out"
libs = ["lib"]

[rpc_endpoints]
robinhood = "https://rpc.mainnet.chain.robinhood.com"

[etherscan]
robinhood = { key = "", url = "https://explorer.robinhoodchain.com/api" }
EOF

# Compile
forge build
```

### Using Hardhat

```javascript
// hardhat.config.js
require('@nomicfoundation/hardhat-toolbox');

module.exports = {
  solidity: '0.8.19',
  networks: {
    robinhood: {
      url: 'https://rpc.mainnet.chain.robinhood.com',
      chainId: 4663,
      accounts: [process.env.PRIVATE_KEY]
    }
  },
  etherscan: {
    apiKey: {
      robinhood: 'your-api-key'
    },
    customChains: [{
      network: 'robinhood',
      chainId: 4663,
      urls: {
        apiURL: 'https://explorer.robinhoodchain.com/api',
        browserURL: 'https://explorer.robinhoodchain.com'
      }
    }]
  }
};
```

---

## 🚀 Step 3: Deploy Contract

### Using Foundry Script

```bash
# Create deployment script
cat > scripts/Deploy.s.sol << 'EOF'
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

import "forge-std/Script.sol";
import "../contracts/FlashSwapArbitrage.sol";

contract DeployScript is Script {
    function run() external {
        uint256 deployerPrivateKey = vm.envUint("PRIVATE_KEY");
        
        vm.startBroadcast(deployerPrivateKey);
        
        FlashSwapArbitrage arbitrage = new FlashSwapArbitrage();
        
        console.log("Contract deployed at:", address(arbitrage));
        
        vm.stopBroadcast();
    }
}
EOF

# Set environment variable
export PRIVATE_KEY=your_private_key_here

# Deploy
forge script scripts/Deploy.s.sol --rpc-url robinhood --broadcast
```

### Using Hardhat

```javascript
// scripts/deploy.js
const { ethers } = require('hardhat');

async function main() {
  const FlashSwapArbitrage = await ethers.getContractFactory('FlashSwapArbitrage');
  const arbitrage = await FlashSwapArbitrage.deploy();
  
  await arbitrage.deployed();
  
  console.log('Contract deployed to:', arbitrage.address);
  
  // Verify contract (optional but recommended)
  await hre.run('verify:verify', {
    address: arbitrage.address,
    constructorArguments: []
  });
}

main()
  .then(() => process.exit(0))
  .catch((error) => {
    console.error(error);
    process.exit(1);
  });
```

```bash
npx hardhat run scripts/deploy.js --network robinhood
```

---

## ✅ Step 4: Verify Deployment

### Check Contract on Explorer

```bash
# Replace with your deployed address
CONTRACT_ADDRESS=0x...

# Open in browser
open https://explorer.robinhoodchain.com/address/$CONTRACT_ADDRESS
```

### Verify via RPC

```bash
# Check contract exists
curl -X POST https://rpc.mainnet.chain.robinhood.com \
  -H "Content-Type: application/json" \
  -d "{
    \"jsonrpc\":\"2.0\",
    \"method\":\"eth_getCode\",
    \"params\":[\"$CONTRACT_ADDRESS\", \"latest\"],
    \"id\":1
  }"
```

---

## 🔧 Step 5: Configure Contract

### Add Bot as Executor

```bash
# Using cast (Foundry)
cast send $CONTRACT_ADDRESS \
  "setExecutor(address,bool)" \
  $BOT_WALLET_ADDRESS \
  true \
  --rpc-url https://rpc.mainnet.chain.robinhood.com \
  --private-key $OWNER_PRIVATE_KEY
```

### Verify Configuration

```bash
# Check executor is whitelisted
cast call $CONTRACT_ADDRESS \
  "whitelistedExecutors(address)" \
  $BOT_WALLET_ADDRESS \
  --rpc-url https://rpc.mainnet.chain.robinhood.com
```

---

## 🧪 Step 6: Test Deployment

### Manual Test Trade (Before Bot Integration)

```bash
# 1. Check contract stats
cast call $CONTRACT_ADDRESS "getStats()" \
  --rpc-url https://rpc.mainnet.chain.robinhood.com

# 2. Verify pool exists
cast call $CONTRACT_ADDRESS \
  "verifyPool(address,address,uint24)" \
  0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168 \
  0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC \
  100 \
  --rpc-url https://rpc.mainnet.chain.robinhood.com

# 3. Execute test trade (owner only)
# Prepare route data off-chain first, then:
# cast send $CONTRACT_ADDRESS "executeFlashSwapArbitrage(...)" ...
```

---

## 🔗 Step 7: Bot Integration

### Update Bot Code

```python
# Add to your bot's execution module
CONTRACT_ADDRESS = "0x..."  # Your deployed contract

async def execute_flash_swap_arbitrage(opportunity):
    """Execute arbitrage via flash swap contract"""
    
    # Build route from opportunity
    route = []
    for hop in opportunity.route.edges:
        route.append({
            'pool': hop.pool.address,
            'tokenIn': hop.token_in,
            'tokenOut': hop.token_out,
            'fee': hop.fee,
            'amountIn': 0,  # Calculated by contract for subsequent hops
            'minAmountOut': int(hop.expected_output * 0.995),  # 0.5% slippage
            'sqrtPriceLimitX96': 0
        })
    
    # First hop gets the actual amount
    route[0]['amountIn'] = opportunity.initial_amount
    
    # Call contract
    tx = await contract.functions.executeFlashSwapArbitrage(
        opportunity.route.edges[0].pool.address,  # Pool to borrow from
        opportunity.route.tokens[0],               # Token to borrow (USDG)
        opportunity.initial_amount,                # Amount to borrow
        route,                                     # The full route
        int(opportunity.net_profit * 0.8),         # Min profit (80% of expected)
        int(time.time()) + 120                     # Deadline: 2 min
    ).transact({'from': bot_wallet_address})
    
    return tx
```

---

## 📊 Post-Deployment Verification

### Checklist

- [ ] Contract deployed and verified on Blockscout
- [ ] Bot wallet added as executor
- [ ] Initial test trade executed successfully
- [ ] Profit withdrawal function tested
- [ ] Emergency sweep function tested
- [ ] Stats functions returning correct data
- [ ] Events being emitted correctly

### Monitor First 24 Hours

```bash
# Watch for events
ssh root@46.225.150.103 "tail -f /var/log/robinhood-l2/bot.log | grep -E 'FlashSwap|Arbitrage|Profit'"

# Check contract stats hourly
ssh root@46.225.150.103 "cd /opt/robinhood-l2 && source .venv/bin/activate && python3 -c \"
from web3 import Web3
w3 = Web3(Web3.HTTPProvider('https://rpc.mainnet.chain.robinhood.com'))
contract = w3.eth.contract(address='$CONTRACT_ADDRESS', abi=[...])
stats = contract.functions.getStats().call()
print(f'Trades: {stats[0]}, Failed: {stats[1]}, Profit: {stats[2] / 1e6:.2f} USDG')
\""
```

---

## 🆘 Troubleshooting

### Issue: "Gas estimation failed"

**Cause:** Contract compilation issue or wrong constructor args

**Fix:**
```bash
# Recompile with exact version
forge build --force

# Verify bytecode matches
forge inspect FlashSwapArbitrage bytecode
```

### Issue: "Callback failed"

**Cause:** Pool address mismatch or factory verification failing

**Fix:**
```bash
# Verify factory returns expected pool
cast call 0x1f7d7550b1b028f7571e69a784071f0205fd2efa \
  "getPool(address,address,uint24)" \
  0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168 \
  0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC \
  100 \
  --rpc-url https://rpc.mainnet.chain.robinhood.com
```

### Issue: "Route execution failed"

**Cause:** Insufficient liquidity or wrong slippage values

**Fix:**
- Reduce trade size
- Increase minAmountOut buffer
- Check pool liquidity before trade

---

## 📈 Expected Gas Costs

| Operation | Gas Estimate | Cost (USD) |
|-----------|--------------|------------|
| **Contract Deployment** | ~2,500,000 | $0.00 (subsidized) |
| **Flash Swap (2-hop)** | ~400,000 | $0.05-0.08 |
| **Flash Swap (3-hop)** | ~550,000 | $0.07-0.11 |
| **Profit Withdrawal** | ~80,000 | $0.01-0.02 |

---

## 🔐 Security Checklist

- [ ] Private key never committed to git
- [ ] Contract verified on Blockscout
- [ ] Bot wallet is whitelisted executor (not owner)
- [ ] Owner wallet is separate from bot wallet
- [ ] Emergency sweep tested with small amount
- [ ] ReentrancyGuard confirmed working
- [ ] Callback validation tested

---

## 🎯 Success Criteria

| Phase | Metric | Target |
|-------|--------|--------|
| **Deployment** | Contract live | < 5 minutes |
| **Configuration** | Executor added | < 2 minutes |
| **Test Trade** | First execution | Profit > $0.40 |
| **24-Hour Run** | Success rate | > 80% |
| **Weekly Run** | Total profit | > $500 |

---

## 📞 Support

If deployment fails:

1. Check RPC is responding: `curl https://rpc.mainnet.chain.robinhood.com`
2. Verify private key has balance: `cast balance $WALLET_ADDRESS`
3. Check contract compiles: `forge build`
4. Review error messages in deployment output
5. Check Blockscout for failed transactions

---

**Ready to deploy? Run Step 3 and capture the contract address!** 🚀
