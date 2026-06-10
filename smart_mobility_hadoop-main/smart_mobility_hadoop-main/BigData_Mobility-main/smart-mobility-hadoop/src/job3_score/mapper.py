#!/usr/bin/env python3
"""
JOB 3 — SCORE DE CONGESTION : Mapper
======================================
Lit la sortie agrégée de Job 2 et calcule un score de congestion
pour chaque combinaison route/heure.

Formule (inspirée du projet santé, adaptée au transport) :

  Score = vitesse_inversée      × 0.35   (lenteur → congestion)
        + densité_trafic        × 0.30   (volume élevé → congestion)
        + durée_trajet_normalisée × 0.20  (longs trajets → congestion)
        + facteur_météo         × 0.15   (précip → risque)

Chaque composante est normalisée entre 0 et 1 avant pondération.
Score final : 0–100 (100 = congestion maximale).

Sortie :
  route|H<hh>|<jour>|M<mm>\tscore,niveau_risque,count,avg_speed,total_traffic,avg_travel_sec
"""

import sys

# ── Bornes de normalisation (calibrées sur dataset) ───────────────────────────
SPEED_MIN       =   4.0    # km/h (bouchon total)
SPEED_MAX       = 115.0    # km/h (autoroute fluide)
TRAFFIC_MAX     = 8_000    # véhicules/heure pour une route
TRAVEL_MAX      = 7_200    # 2 heures en secondes
PRECIP_MAX      =  50.0    # mm

DAYS = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche']


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def normalize(v: float, lo: float, hi: float) -> float:
    if hi == lo:
        return 0.0
    return clamp((v - lo) / (hi - lo), 0.0, 1.0)


def compute_score(avg_speed: float, total_traffic: int, count: int,
                  avg_travel: float, avg_precip: float) -> float:
    # Plus la vitesse est basse → score élevé
    speed_factor   = 1.0 - normalize(avg_speed, SPEED_MIN, SPEED_MAX)
    # Densité = trafic total / nombre de relevés (proxy véhicules/heure)
    density        = total_traffic / max(count, 1)
    traffic_factor = normalize(density, 0, TRAFFIC_MAX)
    # Durée de trajet
    travel_factor  = normalize(avg_travel, 0, TRAVEL_MAX)
    # Précipitations
    meteo_factor   = normalize(avg_precip, 0, PRECIP_MAX)

    score = (speed_factor   * 0.35
             + traffic_factor * 0.30
             + travel_factor  * 0.20
             + meteo_factor   * 0.15)
    return round(score * 100, 2)


def risk_level(score: float) -> str:
    if score >= 75:
        return 'CRITIQUE'
    elif score >= 55:
        return 'ELEVE'
    elif score >= 35:
        return 'MODERE'
    else:
        return 'FAIBLE'


for line in sys.stdin:
    line = line.strip()
    if not line:
        continue

    parts = line.split('\t')
    if len(parts) != 2:
        continue

    key, value = parts

    try:
        kp = key.split('|')
        route       = kp[0]
        hour        = int(kp[1])
        dow         = int(kp[2])
        month       = int(kp[3])

        vp = value.split(',')
        count        = int(float(vp[0]))
        avg_travel   = float(vp[1])
        avg_dist     = float(vp[2])
        total_traffic = int(float(vp[3]))
        avg_speed    = float(vp[4])
        avg_temp     = float(vp[5])
        avg_precip   = float(vp[6])
    except (ValueError, IndexError):
        continue

    score = compute_score(avg_speed, total_traffic, count, avg_travel, avg_precip)
    risk  = risk_level(score)
    day   = DAYS[dow] if 0 <= dow <= 6 else 'Inconnu'

    out_key = f'{route}|H{hour:02d}|{day}|M{month:02d}'
    out_val = (f'{score},{risk},{count},{avg_speed:.1f},'
               f'{total_traffic},{avg_travel:.0f},{avg_dist:.2f}')
    print(f'{out_key}\t{out_val}')
