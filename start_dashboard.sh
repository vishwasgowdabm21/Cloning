#!/bin/bash
# Multi-Agent Control Tower Launcher

echo "🚀 Activating Virtual Environment..."
source venv/bin/activate

echo "📡 Starting Control Tower Backend..."
nohup ./venv/bin/python3 dashboard/server.py > dashboard_log.txt 2>&1 &
SERVER_PID=$!

echo "🏁 Control Tower is now live at http://localhost:8000"
echo "Agents are now authorized to report to the dashboard."

# Keep the script running to monitor
sleep 2
if ps -p $SERVER_PID > /dev/null; then
  echo "✅ Server started successfully (PID: $SERVER_PID)"
else
  echo "❌ Server failed to start. Check dashboard_log.txt"
fi
