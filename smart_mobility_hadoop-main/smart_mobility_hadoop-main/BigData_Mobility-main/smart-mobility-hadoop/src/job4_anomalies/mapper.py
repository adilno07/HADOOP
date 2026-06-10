#!/usr/bin/env python3
"""
JOB 4 — DÉTECTION D'ANOMALIES : Mapper (v2 — Z-score)
=======================================================
Reads congestion scores (Job 3 output).
Groups by route so the reducer can compute per-route
mean and std, then flag statistically significant peaks.

Clé    : route
Valeur : hour|day|month,score,risk,count,avg_speed,total_traffic,avg_travel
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
        kp    = key.split('|')
        route = kp[0]
        hour  = kp[1] if len(kp) > 1 else 'H00'
        day   = kp[2] if len(kp) > 2 else 'Inconnu'
        month = kp[3] if len(kp) > 3 else 'M01'

        vp    = value.split(',')
        score = float(vp[0])
        risk  = vp[1]
    except (ValueError, IndexError):
        continue

    time_key  = f'{hour}|{day}|{month}'
    out_value = f'{time_key},{score},{risk},{",".join(vp[2:])}'
    print(f'{route}\t{out_value}')
