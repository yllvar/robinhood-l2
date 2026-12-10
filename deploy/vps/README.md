# 🤖 Robinhood L2 Bot - VPS Deployment Guide

Complete setup for 24/7 monitoring on your VPS (Hetzner or any Linux server).

## 📦 What's Included

| File | Purpose |
|------|---------|
| `setup.sh` | One-command deployment script |
| `robinhood-l2.service` | Systemd service for persistence |
| `logrotate-robinhood-l2` | Log rotation configuration |
| `analyze_logs.py` | 24-hour analysis report generator |

## 🚀 Quick Start (One Command)

```bash
# 1. SSH to your VPS
ssh root@46.225.150.103

# 2. Clone or upload the bot
rsync -avz /local/path/to/robinhood-l2/ root@46.225.150.103:/tmp/robinhood-l2/

# 3. Run setup
cd /tmp/robinhood-l2/deploy/vps
chmod +x setup.sh
./setup.sh
```

## 📋 Manual Setup (If Needed)

### Step 1: Install Dependencies

```bash
apt-get update
apt-get install -y python3 python3-pip python3-venv logrotate
```

### Step 2: Copy Bot Files

```bash
mkdir -p /opt/robinhood-l2
cp -r /path/to/bot/* /opt/robinhood-l2/
cd /opt/robinhood-l2
```

### Step 3: Setup Python Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Step 4: Install Systemd Service

```bash
cp deploy/vps/robinhood-l2.service /etc/systemd/system/
systemctl daemon-reload
```

### Step 5: Setup Log Rotation

```bash
cp deploy/vps/logrotate-robinhood-l2 /etc/logrotate.d/robinhood-l2
```

### Step 6: Create Log Directory

```bash
mkdir -p /var/log/robinhood-l2
chmod 755 /var/log/robinhood-l2
```

## 🎮 Managing the Bot

### Start Monitoring (No Execution)

```bash
systemctl start robinhood-l2
```

### Check Status

```bash
systemctl status robinhood-l2
```

### View Live Logs

```bash
# Live tail
tail -f /var/log/robinhood-l2/bot.log

# Last 100 lines
tail -100 /var/log/robinhood-l2/bot.log

# Search for opportunities
grep "opportunity" /var/log/robinhood-l2/bot.log

# Search for errors
grep -i "error\|exception\|failed" /var/log/robinhood-l2/bot.log
```

### Restart Bot

```bash
systemctl restart robinhood-l2
```

### Stop Bot

```bash
systemctl stop robinhood-l2
```

### Enable Auto-Start on Boot

```bash
systemctl enable robinhood-l2
```

## 📊 Analyzing 24-Hour Data

After running for 24+ hours, generate a report:

```bash
# Text report (stdout)
python3 deploy/vps/analyze_logs.py /var/log/robinhood-l2/bot.log

# HTML report
python3 deploy/vps/analyze_logs.py /var/log/robinhood-l2/bot.log \
  --format html --output report.html

# JSON for programmatic analysis
python3 deploy/vps/analyze_logs.py /var/log/robinhood-l2/bot.log \
  --format json --output data.json
```

### What the Report Shows

- **Total opportunities** found
- **Average ROI** across all opportunities
- **Opportunities per hour** (frequency)
- **Best/worst routes** by profitability
- **Peak times** for opportunities
- **Recommendation** on whether to enable execution

## ⚠️ IMPORTANT: Monitor-Only Mode

The default systemd service runs in **MONITOR-ONLY** mode:
- ✅ Discovers pools
- ✅ Builds graphs
- ✅ Finds opportunities
- ✅ Logs all data
- ❌ **Does NOT submit transactions**

This is intentional. **Never enable execution until:**
1. You've collected 24-48 hours of data
2. Analysis shows consistent >0.20% ROI
3. You're confident in the opportunity patterns

## 🔓 Enabling Execution (When Ready)

**DANGER: Only do this after thorough analysis!**

1. Edit the service:
   ```bash
   nano /etc/systemd/system/robinhood-l2.service
   ```

2. Add `--execute` flag:
   ```ini
   ExecStart=/opt/robinhood-l2/.venv/bin/python /opt/robinhood-l2/main.py --auto --execute
   ```

3. Reload and restart:
   ```bash
   systemctl daemon-reload
   systemctl restart robinhood-l2
   ```

## 🔍 Troubleshooting

### Bot Won't Start

```bash
# Check for errors
systemctl status robinhood-l2

# Check logs
journalctl -u robinhood-l2 -n 50

# Check if .env exists and has correct permissions
ls -la /opt/robinhood-l2/.env
# Should be: -rw------- 1 root root
```

### No Opportunities Found

```bash
# Check if RPC is responding
curl -X POST https://rpc.mainnet.chain.robinhood.com \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}'

# Check bot logs for errors
tail -100 /var/log/robinhood-l2/bot.log | grep -i error
```

### Logs Not Rotating

```bash
# Test logrotate manually
logrotate -d /etc/logrotate.d/robinhood-l2

# Force rotation
logrotate -f /etc/logrotate.d/robinhood-l2
```

## 📈 Expected Data Collection

Over 24 hours, the bot will collect:

| Metric | Description |
|--------|-------------|
| Pool states | Liquidity, prices, tick data |
| Opportunity frequency | How often arbitrage appears |
| ROI patterns | Consistency of 0.20-0.25% returns |
| Time patterns | Peak hours, weekend vs weekday |
| Gas costs | Transaction fee trends |

## 🎯 Recommended Monitoring Schedule

| Timeframe | Action |
|-----------|--------|
| **Hour 1** | Verify bot started, logs flowing |
| **Hour 6** | Quick check: opportunities appearing? |
| **Hour 12** | Review first 12 hours of data |
| **Hour 24** | Generate analysis report |
| **Hour 48** | Compare weekend vs weekday patterns |
| **After analysis** | Decide on execution enablement |

## 📞 Support

If you encounter issues:

1. Check logs: `tail -f /var/log/robinhood-l2/bot.log`
2. Check status: `systemctl status robinhood-l2`
3. Restart: `systemctl restart robinhood-l2`
4. Review the main bot README for detailed architecture info

---

**Remember: The hunter watches before they strike. Collect data first.**
