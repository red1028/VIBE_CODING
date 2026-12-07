"""Periodic read-only sync of explicitly supplied source directories."""
import argparse
import os
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from source_manager import sync

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--directory', action='append',required=True,help='directory to sync (repeatable)')
    parser.add_argument('--interval',type=int,default=3600)
    parser.add_argument('--once',action='store_true')
    args=parser.parse_args()
    if not args.once and args.interval<60:parser.error('interval must be at least 60 seconds')
    while True:
        for folder in args.directory:
            try:print(sync(folder),flush=True)
            except Exception as ex:print(f'SYNC ERROR: {folder}: {ex}',file=sys.stderr,flush=True)
        if args.once:break
        time.sleep(args.interval)
if __name__=='__main__':main()
