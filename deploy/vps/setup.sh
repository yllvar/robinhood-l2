#!/bin/bash
# Robinhood L2 Bot - VPS Deployment Script
# Run this on your VPS to set up the bot for 24/7 monitoring

set -e

BOT_DIR="/opt/robinhood-l2"
LOG_DIR="/var/log/robinhood-l2"
SERVICE_NAME="robinhood-l2"

echo "🚀 Setting up Robinhood L2 Bot on VPS..."
echo ""

# Check if running as root
if [ "$EUID" -ne 0 ]; then 
    echo "❌ Please run as root (use sudo)"
    exit 1
fi

# Check if .env file exists
if [ ! -f ".env" ]; then
    echo "❌ .env file not found!"
    echo "   Please create .env with PRIVATE_KEY and RPC_URL"
    exit 1
fi

echo "📦 Step 1: Installing system dependencies..."
apt-get update -qq
apt-get install -y -qq python3 python3-pip python3-venv logrotate rsync

echo ""
echo "📁 Step 2: Setting up directories..."
mkdir -p "$BOT_DIR"
mkdir -p "$LOG_DIR"

# Copy bot files (assumes you're running from the repo directory)
if [ -f "main.py" ]; then
    echo "   Copying bot files from current directory..."
    cp -r . "$BOT_DIR/"
else
    echo "   Please ensure bot files are in $BOT_DIR"
    exit 1
fi

echo ""
echo "🐍 Step 3: Setting up Python environment..."
cd "$BOT_DIR"
python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt

echo ""
echo "🔧 Step 4: Installing systemd service..."
cp deploy/vps/robinhood-l2.service /etc/systemd/system/
systemctl daemon-reload

echo ""
echo "📝 Step 5: Setting up log rotation..."
cp deploy/vps/logrotate-robinhood-l2 /etc/logrotate.d/robinhood-l2
chmod 644 /etc/logrotate.d/robinhood-l2

echo ""
echo "🔒 Step 6: Securing permissions..."
chmod 600 "$BOT_DIR/.env"
chown -R root:root "$BOT_DIR"
chown -R root:root "$LOG_DIR"

echo ""
echo "✅ Setup complete!"
echo ""
echo "🎯 Next steps:"
echo ""
echo "   1. Review the service:"
echo "      systemctl cat $SERVICE_NAME"
echo ""
echo "   2. Start monitoring (no execution):"
echo "      systemctl start $SERVICE_NAME"
echo ""
echo "   3. Check status:"
echo "      systemctl status $SERVICE_NAME"
echo ""
echo "   4. View logs:"
echo "      tail -f $LOG_DIR/bot.log"
echo ""
echo "   5. Enable auto-start on boot:"
echo "      systemctl enable $SERVICE_NAME"
echo ""
echo "   6. After 24+ hours, analyze logs:"
echo "      python3 deploy/vps/analyze_logs.py $LOG_DIR/bot.log"
echo ""
echo "⚠️  IMPORTANT: This setup runs in MONITOR-ONLY mode."
echo "   To enable execution, edit /etc/systemd/system/$SERVICE_NAME.service"
echo "   and add --execute flag, then: systemctl daemon-reload && systemctl restart $SERVICE_NAME"
echo ""
