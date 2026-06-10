#!/usr/bin/env python3
"""
JOB 3 — SCORE DE CONGESTION : Reducer
=======================================
Pass-through : le score est calculé atomiquement dans le mapper.
Le reducer sert de point de contrôle et formate la sortie finale.

Sortie :
  route|H<hh>|<jour>|M<mm>\tscore,niveau_risque,count,avg_speed,total_traffic,avg_travel_sec,avg_dist
"""

import sys

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue

    parts = line.split('\t')
    if len(parts) == 2:
        print(line)
