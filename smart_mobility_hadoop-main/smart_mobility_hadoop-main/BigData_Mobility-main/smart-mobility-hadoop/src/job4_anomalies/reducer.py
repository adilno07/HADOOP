#!/usr/bin/env python3
"""
JOB 4 — DÉTECTION D'ANOMALIES : Reducer (v2 — Z-score based)
==============================================================
Receives all scores for one route (sorted by key = route name).
Computes:
  mean   = average score for this route across all time slots
  std    = standard deviation
  z      = (score - mean) / std

Anomaly rules (both must be true):
  1. z-score  > Z_THRESHOLD  (default 1.8 = top ~3.6% statistically)
  2. score    >= ABS_MIN      (avoids alerting on already-low-traffic routes)

Output per time slot:
  route|H<hh>|<day>|M<mm> \\t score,risk,alert,mean,std,z_score,deviation_pct,p90
"""
import sys
import math

Z_THRESHOLD = 1.8     # z-score threshold for anomaly
ABS_MIN     = 50.0    # minimum absolute score to trigger alert

current_route = None
records = []    # list of (time_key, score, risk, extras)


def compute_z_stats(scores):
    n    = len(scores)
    mean = sum(scores) / n
    if n > 1:
        variance = sum((s - mean) ** 2 for s in scores) / (n - 1)
        std      = math.sqrt(variance)
    else:
        std = 0.0
    sorted_s = sorted(scores)
    p90 = sorted_s[int(0.90 * n)] if n >= 10 else sorted_s[-1]
    return mean, std, p90


def emit_anomalies(route, records):
    if not records:
        return
    scores = [r[1] for r in records]
    mean, std, p90 = compute_z_stats(scores)

    for time_key, score, risk, *extras in records:
        if std > 0:
            z = (score - mean) / std
        else:
            z = 0.0

        is_anomaly = (z >= Z_THRESHOLD and score >= ABS_MIN)
        alerte     = 'OUI' if is_anomaly else 'NON'
        dev_pct    = ((score - mean) / mean * 100) if mean > 0 else 0.0

        key = f'{route}|{time_key}'
        val = (
            f'{score:.2f},{risk},{alerte},'
            f'{mean:.2f},{std:.2f},{z:.2f},{dev_pct:+.1f}%,{p90:.2f}'
        )
        print(f'{key}\t{val}')


for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    parts = line.split('\t')
    if len(parts) != 2:
        continue
    route, value = parts
    try:
        vp       = value.split(',')
        time_key = vp[0]
        score    = float(vp[1])
        risk     = vp[2]
        extras   = vp[3:]
    except (ValueError, IndexError):
        continue

    if route == current_route:
        records.append((time_key, score, risk, *extras))
    else:
        if current_route is not None:
            emit_anomalies(current_route, records)
        current_route = route
        records       = [(time_key, score, risk, *extras)]

if current_route is not None:
    emit_anomalies(current_route, records)
