#!/usr/bin/env python3
"""
Générateur de données transport combinées
Simule les datasets Kaggle :
  - NYC Yellow Taxi Trip Data
  - Metro Interstate Traffic Volume (I-94)
  - Uber Travel Movement Data
  - Unisys Weather Data

Schéma unifié :
  trip_id, datetime, route, origin_zone, dest_zone,
  travel_time_sec, distance_km, traffic_volume, avg_speed_kmh,
  temperature_c, weather, precipitation_mm, source_dataset
"""

import csv
import random
import sys
import os
from datetime import datetime, timedelta

# ── Routes inspirées NYC Taxi + I-94 Minnesota ────────────────────────────────
ROUTES = [
    'Manhattan_Midtown_Uptown',
    'Brooklyn_Queens_Expressway',
    'Lincoln_Tunnel_Approach',
    'Holland_Tunnel_Approach',
    'FDR_Drive_North',
    'FDR_Drive_South',
    'Cross_Bronx_Expressway',
    'Belt_Parkway_East',
    'Belt_Parkway_West',
    'Long_Island_Expressway',
    'I94_Minneapolis_Downtown',
    'I94_StPaul_Airport',
    'I94_Maplewood_Oakdale',
    'Uber_Zone_A_to_B',
    'Uber_Zone_C_to_D',
    'Uber_Zone_E_to_F',
]

ZONES_ORIGIN = [
    'Midtown_Manhattan', 'Downtown_Brooklyn', 'Flushing_Queens',
    'South_Bronx', 'Staten_Island_North', 'JFK_Airport',
    'Minneapolis_CBD', 'StPaul_CBD', 'Newark_NJ',
]

ZONES_DEST = [
    'Upper_Manhattan', 'LaGuardia_Airport', 'JFK_Airport',
    'Hoboken_NJ', 'Long_Island_City', 'Williamsburg',
    'StPaul_CBD', 'Minneapolis_CBD', 'Eagan_MN',
]

WEATHER_CONDITIONS = ['Clear', 'Cloudy', 'Rain', 'Snow', 'Fog', 'Thunderstorm', 'Mist', 'Drizzle']

SOURCES = ['nyc_yellow_taxi', 'metro_interstate_i94', 'uber_movement', 'unisys_weather']

WEATHER_WEIGHTS = [0.35, 0.25, 0.15, 0.08, 0.07, 0.04, 0.04, 0.02]


def random_datetime(start: datetime, end: datetime) -> datetime:
    delta = int((end - start).total_seconds())
    return start + timedelta(seconds=random.randint(0, delta))


def traffic_volume_by_hour(hour: int) -> int:
    """Simulate realistic hourly traffic volume."""
    base = random.randint(400, 1800)
    if hour in range(7, 10):          # Morning rush
        mult = random.uniform(3.0, 5.0)
    elif hour in range(16, 20):       # Evening rush
        mult = random.uniform(3.5, 5.5)
    elif hour in range(11, 14):       # Midday
        mult = random.uniform(1.8, 2.8)
    elif hour in range(0, 5):         # Night
        mult = random.uniform(0.05, 0.3)
    else:
        mult = random.uniform(0.7, 1.6)
    return max(10, int(base * mult))


def avg_speed_kmh(traffic_volume: int, weather: str, distance_km: float) -> float:
    """Simulate realistic speed based on traffic density and weather."""
    base_speed = random.uniform(55, 115)
    # Congestion factor: high traffic → lower speed
    congestion_factor = max(0.15, 1.0 - (traffic_volume / 12000))
    weather_factors = {
        'Clear': 1.00, 'Cloudy': 0.97, 'Mist': 0.90,
        'Drizzle': 0.85, 'Rain': 0.78, 'Fog': 0.70,
        'Thunderstorm': 0.60, 'Snow': 0.45,
    }
    w_factor = weather_factors.get(weather, 1.0)
    speed = base_speed * congestion_factor * w_factor
    return round(max(4.0, speed), 1)


def precipitation_mm(weather: str) -> float:
    if weather in ('Rain', 'Thunderstorm', 'Drizzle'):
        return round(random.uniform(0.5, 55.0), 1)
    if weather == 'Snow':
        return round(random.uniform(0.5, 30.0), 1)
    return 0.0


def generate_dataset(output_path: str, n_records: int = 80000) -> None:
    start_date = datetime(2023, 1, 1)
    end_date   = datetime(2024, 12, 31)

    CORRUPT_RATE        = 0.06   # 6% rows with a missing field
    INVALID_DATE_RATE   = 0.015  # 1.5% invalid dates
    NEGATIVE_VOL_RATE   = 0.008  # 0.8% negative traffic volume (bad sensor)
    EXTRA_COMMA_RATE    = 0.005  # 0.5% malformed rows

    headers = [
        'trip_id', 'datetime', 'route', 'origin_zone', 'dest_zone',
        'travel_time_sec', 'distance_km', 'traffic_volume', 'avg_speed_kmh',
        'temperature_c', 'weather', 'precipitation_mm', 'source_dataset',
    ]

    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)

    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()

        for i in range(n_records):
            dt      = random_datetime(start_date, end_date)
            hour    = dt.hour
            route   = random.choice(ROUTES)
            weather = random.choices(WEATHER_CONDITIONS, weights=WEATHER_WEIGHTS, k=1)[0]
            vol     = traffic_volume_by_hour(hour)
            dist    = round(random.uniform(0.4, 48.0), 2)
            speed   = avg_speed_kmh(vol, weather, dist)
            tt      = max(30, int((dist / speed) * 3600))
            temp    = round(random.gauss(12, 12), 1)   # realistic NYC/MN temps
            temp    = max(-25.0, min(42.0, temp))
            precip  = precipitation_mm(weather)
            source  = random.choices(
                SOURCES,
                weights=[0.40, 0.25, 0.25, 0.10],
                k=1
            )[0]

            row = {
                'trip_id':          f'T{i+1:08d}',
                'datetime':         dt.strftime('%Y-%m-%d %H:%M:%S'),
                'route':            route,
                'origin_zone':      random.choice(ZONES_ORIGIN),
                'dest_zone':        random.choice(ZONES_DEST),
                'travel_time_sec':  tt,
                'distance_km':      dist,
                'traffic_volume':   vol,
                'avg_speed_kmh':    speed,
                'temperature_c':    temp,
                'weather':          weather,
                'precipitation_mm': precip,
                'source_dataset':   source,
            }

            # ── Inject dirty data ──────────────────────────────────────────
            if random.random() < CORRUPT_RATE:
                bad_field = random.choice(['travel_time_sec', 'avg_speed_kmh', 'temperature_c', 'distance_km'])
                row[bad_field] = ''   # missing value

            if random.random() < INVALID_DATE_RATE:
                row['datetime'] = f'INVALID_{random.randint(1000,9999)}'

            if random.random() < NEGATIVE_VOL_RATE:
                row['traffic_volume'] = -abs(vol)

            writer.writerow(row)

            if (i + 1) % 10000 == 0:
                print(f"  {i+1:,} / {n_records:,} lignes générées...", flush=True)

    size_mb = os.path.getsize(output_path) / 1e6
    print(f"\n[OK] Dataset généré : {output_path}")
    print(f"     Lignes     : {n_records:,}")
    print(f"     Taille     : {size_mb:.1f} MB")
    print(f"     Sources    : {', '.join(SOURCES)}")


# ── Real Kaggle data loader (optional) ───────────────────────────────────────

def load_real_kaggle_data(kaggle_files: list, output_path: str) -> None:
    """
    If you have downloaded the real Kaggle datasets, this function
    converts them to the unified schema.

    Expected files:
      nyc_yellow_taxi   -> yellow_tripdata_*.csv
      metro_traffic     -> Metro_Interstate_Traffic_Volume.csv
      uber_movement     -> uber-raw-data-*.csv
      unisys            -> weather_data.csv
    """
    print("Loading real Kaggle datasets...")
    # NYC Taxi columns: VendorID, tpep_pickup_datetime, tpep_dropoff_datetime,
    #   passenger_count, trip_distance, PULocationID, DOLocationID, fare_amount
    # Metro Traffic columns: holiday, temp, rain_1h, snow_1h, clouds_all,
    #   weather_main, weather_description, date_time, traffic_volume
    # Uber: sourceid, dstid, hod, mean_travel_time, std_deviation
    # Implementation left for student exercise using pandas.
    print("Refer to README.md for step-by-step Kaggle integration.")


if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 80000
    out = sys.argv[2] if len(sys.argv) > 2 else '/opt/data/transport_raw.csv'
    print(f"=== Génération du dataset transport ({n:,} lignes) ===\n")
    generate_dataset(out, n)
