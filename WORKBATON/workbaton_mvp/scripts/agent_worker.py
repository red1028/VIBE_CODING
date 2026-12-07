"""Optional local schedule runner. Once mode suitable for cron/Task Scheduler."""
import argparse
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from assistant_core import run_due

parser=argparse.ArgumentParser()
parser.add_argument('--once', action='store_true', help='Check once, then exit')
parser.add_argument('--interval',type=int,default=3600,help='Polling seconds (>=60)')
args=parser.parse_args()
if args.once:
    print(run_due())
else:
    if args.interval<60:parser.error('interval must be >=60 seconds')
    print('Local agent worker started; Ctrl+C to stop.',flush=True)
    while True:
        print(run_due(),flush=True)
        time.sleep(args.interval)
