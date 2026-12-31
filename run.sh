#!/usr/bin/env bash
cd /opt/zeromail
pkill -f "python3 /opt/zeromail/main.py" 2>/dev/null || true
sleep 0.1
exec python3 /opt/zeromail/main.py --fb >> /tmp/zeromail.log 2>&1
