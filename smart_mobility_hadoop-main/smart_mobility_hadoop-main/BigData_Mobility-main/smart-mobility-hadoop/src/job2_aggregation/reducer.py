#!/usr/bin/env python3
"""
JOB 2 — AGRÉGATION PAR ROUTE / HEURE : Reducer
================================================
Reçoit les paires (route|hour|dow|month, valeurs) triées par clé.
Calcule pour chaque combinaison :
  - count         : nombre de trajets
  - avg_travel    : durée de trajet moyenne (s)
  - avg_distance  : distance moyenne (km)
  - total_traffic : volume de trafic cumulé (indicateur densité)
  - avg_speed     : vitesse moyenne (km/h)
  - avg_temp      : température moyenne (°C)
  - avg_precip    : précipitations moyennes (mm)

Sortie :
  route|hour|dow|month\tcount,avg_travel,avg_dist,total_traffic,avg_speed,avg_temp,avg_precip
"""

import sys

current_key  = None
sum_tt       = 0.0
sum_dist     = 0.0
sum_traffic  = 0
sum_speed    = 0.0
sum_temp     = 0.0
sum_precip   = 0.0
count        = 0


def emit(key, s_tt, s_dist, s_tr, s_sp, s_tp, s_pr, n):
    avg_tt   = s_tt  / n
    avg_dist = s_dist / n
    avg_sp   = s_sp  / n
    avg_tp   = s_tp  / n
    avg_pr   = s_pr  / n
    print(
        f'{key}\t'
        f'{n},{avg_tt:.1f},{avg_dist:.2f},{s_tr},{avg_sp:.2f},{avg_tp:.1f},{avg_pr:.2f}'
    )


for line in sys.stdin:
    line = line.strip()
    if not line:
        continue

    parts = line.split('\t')
    if len(parts) != 2:
        continue

    key, value = parts

    try:
        v = value.split(',')
        tt    = float(v[0])
        dist  = float(v[1])
        tv    = int(v[2])
        sp    = float(v[3])
        tp    = float(v[4])
        pr    = float(v[5])
        cnt   = int(v[6])
    except (ValueError, IndexError):
        continue

    if key == current_key:
        sum_tt      += tt
        sum_dist    += dist
        sum_traffic += tv
        sum_speed   += sp
        sum_temp    += tp
        sum_precip  += pr
        count       += cnt
    else:
        if current_key is not None:
            emit(current_key, sum_tt, sum_dist, sum_traffic,
                 sum_speed, sum_temp, sum_precip, count)
        current_key = key
        sum_tt      = tt
        sum_dist    = dist
        sum_traffic = tv
        sum_speed   = sp
        sum_temp    = tp
        sum_precip  = pr
        count       = cnt

if current_key is not None:
    emit(current_key, sum_tt, sum_dist, sum_traffic,
         sum_speed, sum_temp, sum_precip, count)
