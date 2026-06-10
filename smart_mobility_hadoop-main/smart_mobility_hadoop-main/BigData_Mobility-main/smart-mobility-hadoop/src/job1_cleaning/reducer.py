#!/usr/bin/env python3
"""
JOB 1 — NETTOYAGE : Reducer
============================
Simple pass-through : conserve uniquement les lignes validées
par le mapper (clé = CLEAN).

Sortie : lignes CSV nettoyées sans clé, prêtes pour Job 2.
Colonnes (16) :
  trip_id, datetime, route, origin_zone, dest_zone,
  travel_time_sec, distance_km, traffic_volume, avg_speed_kmh,
  temperature_c, weather, precipitation_mm, source_dataset,
  hour, month, day_of_week
"""

import sys

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue

    parts = line.split('\t', 1)
    if len(parts) != 2:
        continue

    key, value = parts
    if key == 'CLEAN':
        print(value)
