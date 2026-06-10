#!/usr/bin/env python3
"""
JOB 1 — NETTOYAGE : Mapper
==========================
Lit chaque ligne du dataset brut depuis stdin (Hadoop Streaming).
  - Filtre les lignes incomplètes ou corrompues
  - Valide les types et les plages de valeurs
  - Normalise le format datetime et les noms de routes
  - Ajoute les colonnes dérivées : hour, month, day_of_week

Sortie (stdout) :
  CLEAN\t<champs_nettoyés_séparés_par_virgule>
"""

import sys
from datetime import datetime

# ── Constantes de validation ──────────────────────────────────────────────────
MIN_TRAVEL_TIME    =    30       # secondes
MAX_TRAVEL_TIME    = 28_800      # 8 heures max
MIN_DISTANCE       =   0.1      # km
MAX_DISTANCE       = 300.0      # km
MIN_TRAFFIC        =     0
MAX_TRAFFIC        = 50_000
MIN_SPEED          =     1.0    # km/h
MAX_SPEED          =   220.0    # km/h
MIN_TEMP           =   -50.0    # °C
MAX_TEMP           =    60.0    # °C
MIN_PRECIP         =     0.0
MAX_PRECIP         =   500.0

VALID_WEATHERS = {
    'Clear', 'Cloudy', 'Rain', 'Snow', 'Fog',
    'Thunderstorm', 'Mist', 'Drizzle', 'Haze', 'Smoke',
}

DATETIME_FORMATS = [
    '%Y-%m-%d %H:%M:%S',
    '%Y-%m-%dT%H:%M:%S',
    '%m/%d/%Y %H:%M:%S',
    '%d-%m-%Y %H:%M',
]

EXPECTED_COLS = 13   # colonnes minimales dans le header


# ── Fonctions utilitaires ─────────────────────────────────────────────────────

def parse_datetime(s: str):
    s = s.strip()
    for fmt in DATETIME_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def valid_float(s: str, lo: float, hi: float):
    try:
        v = float(s)
        return v if lo <= v <= hi else None
    except (ValueError, TypeError):
        return None


def normalize_route(s: str) -> str:
    return s.strip().replace(' ', '_').upper()


def normalize_weather(s: str) -> str:
    s = s.strip().capitalize()
    return s if s in VALID_WEATHERS else 'Unknown'


# ── Main ──────────────────────────────────────────────────────────────────────
header_skipped = False

for raw_line in sys.stdin:
    line = raw_line.strip()
    if not line:
        continue

    # Skip CSV header
    if not header_skipped:
        header_skipped = True
        if line.startswith('trip_id'):
            continue

    parts = line.split(',')
    if len(parts) < EXPECTED_COLS:
        continue        # trop peu de champs → ligne rejetée

    (trip_id, dt_str, route, origin, dest,
     travel_time_s, distance_s, traffic_s,
     speed_s, temp_s, weather_s, precip_s, source) = parts[:13]

    # ── Validation datetime ───────────────────────────────────────────────────
    dt = parse_datetime(dt_str)
    if dt is None:
        continue

    # ── Validation numériques ─────────────────────────────────────────────────
    travel_time = valid_float(travel_time_s, MIN_TRAVEL_TIME, MAX_TRAVEL_TIME)
    distance    = valid_float(distance_s,    MIN_DISTANCE,    MAX_DISTANCE)
    traffic     = valid_float(traffic_s,     MIN_TRAFFIC,     MAX_TRAFFIC)
    speed       = valid_float(speed_s,       MIN_SPEED,       MAX_SPEED)
    temp        = valid_float(temp_s,        MIN_TEMP,        MAX_TEMP)
    precip      = valid_float(precip_s,      MIN_PRECIP,      MAX_PRECIP)

    if any(v is None for v in [travel_time, distance, traffic, speed, temp, precip]):
        continue

    # ── Normalisation ─────────────────────────────────────────────────────────
    clean_route   = normalize_route(route)
    clean_weather = normalize_weather(weather_s)
    clean_source  = source.strip().lower()
    clean_dt      = dt.strftime('%Y-%m-%d %H:%M:%S')

    hour        = dt.hour
    month       = dt.month
    day_of_week = dt.weekday()   # 0=Lundi, 6=Dimanche

    # ── Émission ──────────────────────────────────────────────────────────────
    # Clé neutre → le reducer collecte tout (mode pass-through)
    out = ','.join([
        trip_id.strip(),
        clean_dt,
        clean_route,
        origin.strip(),
        dest.strip(),
        str(int(travel_time)),
        f'{distance:.2f}',
        str(int(traffic)),
        f'{speed:.1f}',
        f'{temp:.1f}',
        clean_weather,
        f'{precip:.1f}',
        clean_source,
        str(hour),
        str(month),
        str(day_of_week),
    ])
    print(f'CLEAN\t{out}')
