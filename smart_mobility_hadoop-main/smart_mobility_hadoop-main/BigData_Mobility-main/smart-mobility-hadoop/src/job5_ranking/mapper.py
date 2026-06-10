#!/usr/bin/env python3
"""
JOB 5 — RANKING : Mapper (v2)
Anomaly line format: route|H<hh>|<day>|M<mm>\tscore,risk,alert,mean,std,z,dev,p90
Emits inverted sort key for descending order in reducer.
"""
import sys

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    parts = line.split('\t')
    if len(parts) != 2:
        continue
    key, value = parts
    try:
        vp     = value.split(',')
        score  = float(vp[0])
        risk   = vp[1]
        alerte = vp[2]
        mean   = vp[3]
        std    = vp[4]   if len(vp) > 4 else '0'
        z      = vp[5]   if len(vp) > 5 else '0'
        dev    = vp[6]   if len(vp) > 6 else '0%'
        p90    = vp[7]   if len(vp) > 7 else '0'
    except (ValueError, IndexError):
        continue

    sort_key = f'{1000.0 - score:010.4f}'
    out_val  = f'{key},{score:.2f},{risk},{alerte},{mean},{std},{z},{dev},{p90}'
    print(f'{sort_key}\t{out_val}')
