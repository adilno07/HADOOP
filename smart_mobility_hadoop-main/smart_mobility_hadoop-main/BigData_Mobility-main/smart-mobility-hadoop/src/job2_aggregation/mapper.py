#!/usr/bin/env python3
"""
JOB 2 — AGRÉGATION PAR ROUTE / HEURE : Mapper
===============================================
Lit les données nettoyées (sortie Job 1).

Clé Map  : route|hour|day_of_week|month
Valeur   : travel_time, distance, traffic_volume, avg_speed,
           temperature, precipitation, count=1

Le reducer calculera les moyennes et totaux.
"""

import sys

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue

    parts = line.split(',')
    if len(parts) < 16:
        continue

    try:
        route        = parts[2]
        travel_time  = float(parts[5])
        distance     = float(parts[6])
        traffic_vol  = int(parts[7])
        avg_speed    = float(parts[8])
        temperature  = float(parts[9])
        precipitation = float(parts[11])
        hour         = int(parts[13])
        month        = int(parts[14])
        day_of_week  = int(parts[15])
    except (ValueError, IndexError):
        continue

    key   = f'{route}|{hour:02d}|{day_of_week}|{month:02d}'
    value = f'{travel_time},{distance},{traffic_vol},{avg_speed},{temperature},{precipitation},1'

    print(f'{key}\t{value}')
