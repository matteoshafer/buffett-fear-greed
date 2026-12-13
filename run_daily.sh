#!/bin/bash
# Daily cron entry point: computes today's index, appends it to
# data/index_history.csv and sends alerts. Logs to data/live.log.
cd "$(dirname "$0")"
source venv/bin/activate
python3 live.py >> data/live.log 2>&1
