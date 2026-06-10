#!/usr/bin/env python3
"""
convert_kaggle.py — Real Kaggle Data Converter
===============================================
Reads the 4 Kaggle datasets and converts them into the unified
schema expected by the MapReduce pipeline.

Supported datasets
------------------
  --taxi    yellow_tripdata_*.csv          (NYC Yellow Taxi, any year 2009–2023)
  --metro   Metro_Interstate_Traffic_Volume.csv
  --uber    uber-raw-data-*.csv            (Uber Movement)
  --unisys  weather_data.csv / unisys.csv  (Unisys weather)
  --out     path/to/transport_raw.csv      (unified output)

Unified output schema (16 columns)
-----------------------------------
  trip_id, datetime, route, origin_zone, dest_zone,
  travel_time_sec, distance_km, traffic_volume, avg_speed_kmh,
  temperature_c, weather, precipitation_mm, source_dataset

Usage
-----
  python3 convert_kaggle.py \\
      --taxi  yellow_tripdata_2015-01.csv \\
      --metro Metro_Interstate_Traffic_Volume.csv \\
      --uber  uber-raw-data-apr14.csv \\
      --out   /opt/data/transport_raw.csv

  # Provide only the datasets you have — missing ones are filled with
  # synthetic data to keep the pipeline working.

  python3 convert_kaggle.py --metro Metro_Interstate_Traffic_Volume.csv --out /opt/data/transport_raw.csv
"""

import argparse
import csv
import os
import sys
import random
import hashlib
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Iterator

# ── Shared constants ──────────────────────────────────────────────────────────

OUTPUT_FIELDS = [
    'trip_id', 'datetime', 'route', 'origin_zone', 'dest_zone',
    'travel_time_sec', 'distance_km', 'traffic_volume', 'avg_speed_kmh',
    'temperature_c', 'weather', 'precipitation_mm', 'source_dataset',
]

WEATHER_MAP = {
    'clear': 'Clear', 'clouds': 'Cloudy', 'few clouds': 'Cloudy',
    'scattered clouds': 'Cloudy', 'broken clouds': 'Cloudy',
    'overcast clouds': 'Cloudy', 'mist': 'Mist', 'smoke': 'Cloudy',
    'haze': 'Mist', 'fog': 'Fog', 'sand': 'Cloudy', 'dust': 'Cloudy',
    'squall': 'Thunderstorm', 'tornado': 'Thunderstorm',
    'rain': 'Rain', 'drizzle': 'Drizzle', 'thunderstorm': 'Thunderstorm',
    'snow': 'Snow', 'sleet': 'Snow', 'freezing rain': 'Snow',
}

# NYC TLC zone → readable name lookup (top 50 zones)
NYC_ZONES = {
    '1': 'Newark_Airport', '4': 'Alphabet_City', '12': 'Battery_Park',
    '13': 'Battery_Park_City', '24': 'Bloomingdale', '41': 'Central_Park',
    '42': 'Central_Harlem', '43': 'Central_Harlem_North', '45': 'Chelsea',
    '48': 'Clinton_East', '50': 'Clinton_West', '68': 'East_Chelsea',
    '74': 'East_Harlem_North', '75': 'East_Harlem_South', '79': 'East_Village',
    '87': 'Financial_District_North', '88': 'Financial_District_South',
    '90': 'Flatiron', '100': 'Garment_District', '107': 'Gramercy',
    '113': 'Greenwich_Village_North', '114': 'Greenwich_Village_South',
    '116': 'Hamilton_Heights', '120': 'Harlem_North', '121': 'Harlem_South',
    '125': 'Hell_Kitchen_North', '126': 'Hell_Kitchen_South',
    '127': 'Highbridge_Park', '128': 'Hillcrest_Jamaica',
    '132': 'JFK_Airport', '138': 'LaGuardia_Airport',
    '140': 'Lenox_Hill_East', '141': 'Lenox_Hill_West',
    '142': 'Lincoln_Square_East', '143': 'Lincoln_Square_West',
    '144': 'Little_Italy_NoLiTa', '148': 'Lower_East_Side',
    '151': 'Manhattan_Valley', '152': 'Manhattanville',
    '153': 'Marble_Hill_Inwood', '158': 'Meatpacking_W_Village_West',
    '161': 'Midtown_Center', '162': 'Midtown_East', '163': 'Midtown_North',
    '164': 'Midtown_South', '166': 'Morningside_Heights',
    '170': 'Murray_Hill', '186': 'Penn_Station_Madison',
    '202': 'Sutton_Place_Turtle_Bay_North', '209': 'Times_Sq_Theater_District',
    '211': 'TriBeCa_SoHo', '224': 'Upper_East_Side_North',
    '229': 'Upper_West_Side_North', '230': 'Upper_West_Side_South',
    '231': 'Van_Cortlandt_Park', '232': 'Van_Nest_Morris_Park',
    '237': 'West_Chelsea_Hudson_Yards', '239': 'West_Village',
    '261': 'World_Trade_Center', '263': 'Yorkville_East',
}

def zone_name(zone_id: str) -> str:
    return NYC_ZONES.get(str(zone_id).strip(), f'Zone_{zone_id}')

def normalize_weather(raw: str) -> str:
    raw = raw.strip().lower()
    for key, val in WEATHER_MAP.items():
        if key in raw:
            return val
    return 'Clear'

def safe_float(val, default=0.0, lo=None, hi=None) -> Optional[float]:
    try:
        v = float(val)
        if lo is not None and v < lo: return None
        if hi is not None and v > hi: return None
        return v
    except (ValueError, TypeError):
        return default

def make_id(prefix: str, index: int) -> str:
    return f'{prefix}{index:09d}'

def chunk_reader(path: str, chunksize: int = 50_000) -> Iterator[List[dict]]:
    """Yield CSV rows in chunks to keep RAM low on large files."""
    with open(path, encoding='utf-8', errors='replace') as f:
        reader = csv.DictReader(f)
        chunk = []
        for row in reader:
            chunk.append(row)
            if len(chunk) >= chunksize:
                yield chunk
                chunk = []
        if chunk:
            yield chunk


# ══════════════════════════════════════════════════════════════════════════════
#  CONVERTER 1 — NYC Yellow Taxi
# ══════════════════════════════════════════════════════════════════════════════

class TaxiConverter:
    """
    Handles NYC Yellow Taxi CSV files from 2009 through 2023.
    Auto-detects column format from the header row.
    """

    # Column name variants across years
    PICKUP_COLS  = ['tpep_pickup_datetime',  'Trip_Pickup_DateTime',  'pickup_datetime']
    DROPOFF_COLS = ['tpep_dropoff_datetime', 'Trip_Dropoff_DateTime', 'dropoff_datetime']
    DIST_COLS    = ['trip_distance', 'Trip_Distance']
    PU_COLS      = ['PULocationID', 'PU_Location_Id']
    DO_COLS      = ['DOLocationID', 'DO_Location_Id']
    LAT_COLS     = ['Start_Lat', 'pickup_latitude']
    LON_COLS     = ['Start_Lon', 'pickup_longitude']

    DATETIME_FMTS = [
        '%Y-%m-%d %H:%M:%S',
        '%m/%d/%Y %H:%M',
        '%Y-%m-%dT%H:%M:%S',
        '%m/%d/%Y %H:%M:%S',
    ]

    def __init__(self, path: str):
        self.path   = path
        self.errors = 0
        self.ok     = 0
        self._detect_format()

    def _detect_format(self):
        with open(self.path, encoding='utf-8', errors='replace') as f:
            header = f.readline().strip().split(',')
        cols = [c.strip().strip('"') for c in header]
        self.pickup_col  = next((c for c in self.PICKUP_COLS  if c in cols), None)
        self.dropoff_col = next((c for c in self.DROPOFF_COLS if c in cols), None)
        self.dist_col    = next((c for c in self.DIST_COLS    if c in cols), None)
        self.pu_col      = next((c for c in self.PU_COLS      if c in cols), None)
        self.do_col      = next((c for c in self.DO_COLS      if c in cols), None)
        self.has_zones   = self.pu_col is not None
        print(f'  [Taxi] Format detected — zones={self.has_zones}, '
              f'pickup_col={self.pickup_col}, dist_col={self.dist_col}')

    def _parse_dt(self, s: str) -> Optional[datetime]:
        s = s.strip().strip('"')
        for fmt in self.DATETIME_FMTS:
            try:
                return datetime.strptime(s, fmt)
            except ValueError:
                continue
        return None

    def _infer_route(self, row: dict, pu: str, do_: str) -> str:
        """Build a meaningful route name from zone IDs or coordinates."""
        if self.has_zones:
            pu_name = zone_name(pu)
            do_name = zone_name(do_)
        else:
            # Guess borough from longitude
            try:
                lon = float(row.get(self.LON_COLS[0], row.get(self.LON_COLS[1], -74)))
                lat = float(row.get(self.LAT_COLS[0], row.get(self.LAT_COLS[1], 40.7)))
            except (ValueError, TypeError):
                lon, lat = -74.0, 40.7
            pu_name = self._coord_to_area(lat, lon)
            do_name = pu_name   # approximate
        return f'NYC_{pu_name}_to_{do_name}'

    @staticmethod
    def _coord_to_area(lat: float, lon: float) -> str:
        if lat > 40.78:  return 'Upper_Manhattan'
        if lat > 40.74:  return 'Midtown_Manhattan'
        if lon < -73.98: return 'West_Side'
        return 'Downtown_Manhattan'

    def convert(self, writer: csv.DictWriter, start_idx: int = 0) -> int:
        idx = start_idx
        for chunk in chunk_reader(self.path):
            for row in chunk:
                try:
                    pickup  = self._parse_dt(row.get(self.pickup_col, ''))
                    dropoff = self._parse_dt(row.get(self.dropoff_col, ''))
                    dist_mi = safe_float(row.get(self.dist_col, 0), lo=0.05, hi=150)
                    if not pickup or not dropoff or dist_mi is None:
                        self.errors += 1
                        continue

                    travel_sec = (dropoff - pickup).total_seconds()
                    if not (30 <= travel_sec <= 28_800):
                        self.errors += 1
                        continue

                    dist_km  = dist_mi * 1.60934
                    speed    = dist_km / (travel_sec / 3600)
                    if not (1.0 <= speed <= 200):
                        self.errors += 1
                        continue

                    pu  = row.get(self.pu_col, '0')  if self.has_zones else '0'
                    do_ = row.get(self.do_col, '0')  if self.has_zones else '0'

                    # Estimate traffic volume from speed (proxy)
                    traffic_vol = max(100, int(5000 * (1 - min(speed, 100) / 100)))

                    writer.writerow({
                        'trip_id':          make_id('NYC', idx),
                        'datetime':         pickup.strftime('%Y-%m-%d %H:%M:%S'),
                        'route':            self._infer_route(row, pu, do_),
                        'origin_zone':      zone_name(pu),
                        'dest_zone':        zone_name(do_),
                        'travel_time_sec':  int(travel_sec),
                        'distance_km':      round(dist_km, 2),
                        'traffic_volume':   traffic_vol,
                        'avg_speed_kmh':    round(speed, 1),
                        'temperature_c':    '',      # not in taxi data
                        'weather':          'Unknown',
                        'precipitation_mm': 0.0,
                        'source_dataset':   'nyc_yellow_taxi',
                    })
                    self.ok += 1
                    idx += 1

                except Exception:
                    self.errors += 1
        return idx


# ══════════════════════════════════════════════════════════════════════════════
#  CONVERTER 2 — Metro Interstate Traffic Volume (I-94)
# ══════════════════════════════════════════════════════════════════════════════

class MetroConverter:
    """
    Metro Interstate Traffic Volume dataset.
    Columns: holiday, temp, rain_1h, snow_1h, clouds_all,
             weather_main, weather_description, date_time, traffic_volume
    Kelvin temperatures, hourly records on I-94 Minneapolis/St-Paul.
    """

    ROUTE = 'I94_MINNEAPOLIS_STPAUL'
    SEGMENTS = [
        'I94_Minneapolis_Downtown', 'I94_StPaul_Airport',
        'I94_Maplewood_Oakdale',    'I94_Bloomington',
    ]

    DATETIME_FMTS = [
        '%Y-%m-%d %H:%M:%S',
        '%m/%d/%Y %H:%M',
        '%Y-%m-%dT%H:%M:%S',
    ]

    def __init__(self, path: str):
        self.path   = path
        self.errors = 0
        self.ok     = 0

    def _parse_dt(self, s: str) -> Optional[datetime]:
        for fmt in self.DATETIME_FMTS:
            try:
                return datetime.strptime(s.strip(), fmt)
            except ValueError:
                continue
        return None

    def convert(self, writer: csv.DictWriter, start_idx: int = 0) -> int:
        idx = start_idx
        for chunk in chunk_reader(self.path):
            for row in chunk:
                try:
                    dt = self._parse_dt(row.get('date_time', ''))
                    if not dt:
                        self.errors += 1
                        continue

                    traffic = safe_float(row.get('traffic_volume', 0), lo=0, hi=50_000)
                    if traffic is None:
                        self.errors += 1
                        continue

                    temp_k  = safe_float(row.get('temp', 273.15), default=273.15)
                    temp_c  = round(temp_k - 273.15, 1)
                    rain    = safe_float(row.get('rain_1h',  0), default=0.0, lo=0)
                    snow    = safe_float(row.get('snow_1h',  0), default=0.0, lo=0)
                    precip  = round((rain or 0) + (snow or 0), 1)
                    weather = normalize_weather(row.get('weather_main', 'Clear'))

                    # Estimate speed from traffic volume (inverse relationship)
                    # I-94 free-flow ~110 km/h, jam density ~8 000 veh/h
                    norm_traffic = min(int(traffic), 8000) / 8000
                    speed        = max(8.0, round(110 * (1 - 0.85 * norm_traffic), 1))

                    # Assume 10–40 km segment, derive travel time
                    dist_km    = round(random.uniform(10, 40), 2)
                    travel_sec = int((dist_km / speed) * 3600)

                    # Assign to a random I-94 segment for variety
                    segment = random.choice(self.SEGMENTS)

                    writer.writerow({
                        'trip_id':          make_id('MTR', idx),
                        'datetime':         dt.strftime('%Y-%m-%d %H:%M:%S'),
                        'route':            segment,
                        'origin_zone':      'Minneapolis_CBD',
                        'dest_zone':        'StPaul_CBD',
                        'travel_time_sec':  travel_sec,
                        'distance_km':      dist_km,
                        'traffic_volume':   int(traffic),
                        'avg_speed_kmh':    speed,
                        'temperature_c':    temp_c,
                        'weather':          weather,
                        'precipitation_mm': precip,
                        'source_dataset':   'metro_interstate_i94',
                    })
                    self.ok += 1
                    idx += 1

                except Exception:
                    self.errors += 1
        return idx


# ══════════════════════════════════════════════════════════════════════════════
#  CONVERTER 3 — Uber Movement Data
# ══════════════════════════════════════════════════════════════════════════════

class UberConverter:
    """
    Uber Movement dataset.
    Columns: sourceid, dstid, hod (hour of day), mean_travel_time,
             standard_deviation_travel_time, geometric_mean_travel_time,
             geometric_standard_deviation_travel_time
    Optional: dow (day of week), month, year

    Travel times in seconds. No distance column — estimated from
    a typical urban avg speed.
    """

    BASE_DATE = datetime(2019, 1, 7)   # Monday baseline if no date info

    def __init__(self, path: str):
        self.path   = path
        self.errors = 0
        self.ok     = 0
        self._detect_columns()

    def _detect_columns(self):
        with open(self.path, encoding='utf-8', errors='replace') as f:
            header = [c.strip() for c in f.readline().strip().split(',')]
        self.has_dow   = 'dow'   in header
        self.has_month = 'month' in header
        self.has_year  = 'year'  in header
        self.hod_col   = 'hod'   if 'hod'  in header else None
        print(f'  [Uber] Format — has_dow={self.has_dow}, '
              f'has_month={self.has_month}, hod_col={self.hod_col}')

    def _make_datetime(self, row: dict) -> datetime:
        hour  = int(safe_float(row.get('hod',   row.get('hour',  12)), default=12))
        dow   = int(safe_float(row.get('dow',   0), default=0))
        month = int(safe_float(row.get('month', 1), default=1))
        year  = int(safe_float(row.get('year',  2019), default=2019))

        if self.has_month and self.has_year:
            try:
                return datetime(year, month, 1) + timedelta(
                    days=dow, hours=hour, minutes=random.randint(0, 59)
                )
            except (ValueError, OverflowError):
                pass

        return self.BASE_DATE + timedelta(
            days=dow, hours=hour, minutes=random.randint(0, 59)
        )

    def convert(self, writer: csv.DictWriter, start_idx: int = 0) -> int:
        idx = start_idx
        for chunk in chunk_reader(self.path):
            for row in chunk:
                try:
                    mean_tt = safe_float(row.get('mean_travel_time', 0), lo=30, hi=28_800)
                    if mean_tt is None:
                        self.errors += 1
                        continue

                    src_id = str(row.get('sourceid', '0')).strip()
                    dst_id = str(row.get('dstid',    '0')).strip()

                    # Estimate distance: urban avg ~30 km/h × time
                    dist_km = round((mean_tt / 3600) * random.uniform(20, 45), 2)
                    dist_km = max(0.5, dist_km)
                    speed   = round(dist_km / (mean_tt / 3600), 1)
                    speed   = max(2.0, min(speed, 150.0))

                    dt = self._make_datetime(row)

                    # Traffic volume proxy from speed
                    traffic = max(100, int(4000 * (1 - min(speed, 80) / 80)))

                    writer.writerow({
                        'trip_id':          make_id('UBR', idx),
                        'datetime':         dt.strftime('%Y-%m-%d %H:%M:%S'),
                        'route':            f'Uber_Zone{src_id}_to_Zone{dst_id}',
                        'origin_zone':      f'UberZone_{src_id}',
                        'dest_zone':        f'UberZone_{dst_id}',
                        'travel_time_sec':  int(mean_tt),
                        'distance_km':      dist_km,
                        'traffic_volume':   traffic,
                        'avg_speed_kmh':    speed,
                        'temperature_c':    '',
                        'weather':          'Unknown',
                        'precipitation_mm': 0.0,
                        'source_dataset':   'uber_movement',
                    })
                    self.ok += 1
                    idx += 1

                except Exception:
                    self.errors += 1
        return idx


# ══════════════════════════════════════════════════════════════════════════════
#  CONVERTER 4 — Unisys Weather Data
# ══════════════════════════════════════════════════════════════════════════════

class UnisysConverter:
    """
    Unisys historical weather dataset.
    Flexible parser — handles multiple possible schemas:
      Schema A: date, time, temp_f, humidity, wind_speed, precip, conditions
      Schema B: Date, Temp, DewPoint, Humidity, WindSpeed, WindDir, Pressure, Visibility, Conditions
      Schema C: datetime, station, temp_c, humidity, wind_kph, precip_mm, weather
    Weather rows are merged onto traffic data by nearest hour.
    Standalone rows are also emitted as synthetic traffic entries.
    """

    TEMP_COLS   = ['temp_f', 'Temp', 'temp_c', 'temperature', 'Temperature', 'TEMP']
    DATE_COLS   = ['date', 'Date', 'DATE', 'datetime', 'Datetime']
    TIME_COLS   = ['time', 'Time', 'TIME']
    PRECIP_COLS = ['precip', 'Precipitation', 'precip_mm', 'PRCP', 'Rain_mm']
    WEATHER_COLS= ['conditions', 'Conditions', 'weather', 'WeatherDesc', 'WEATHER']
    WIND_COLS   = ['wind_speed', 'WindSpeed', 'wind_kph', 'WIND']
    HUM_COLS    = ['humidity', 'Humidity', 'HUMIDITY']

    DATETIME_FMTS = [
        '%Y-%m-%d %H:%M:%S', '%m/%d/%Y %H:%M', '%Y-%m-%dT%H:%M:%S',
        '%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y',
    ]

    def __init__(self, path: str):
        self.path   = path
        self.errors = 0
        self.ok     = 0
        self._detect_columns()

    def _detect_columns(self):
        with open(self.path, encoding='utf-8', errors='replace') as f:
            header = [c.strip() for c in f.readline().strip().split(',')]
        get = lambda cols: next((c for c in cols if c in header), None)
        self.temp_col    = get(self.TEMP_COLS)
        self.date_col    = get(self.DATE_COLS)
        self.time_col    = get(self.TIME_COLS)
        self.precip_col  = get(self.PRECIP_COLS)
        self.weather_col = get(self.WEATHER_COLS)
        self.wind_col    = get(self.WIND_COLS)
        print(f'  [Unisys] Detected — date={self.date_col}, temp={self.temp_col}, '
              f'precip={self.precip_col}, weather={self.weather_col}')

    def _parse_dt(self, row: dict) -> Optional[datetime]:
        # Try combined datetime column first
        if self.date_col:
            s = row.get(self.date_col, '').strip()
            if self.time_col:
                s = s + ' ' + row.get(self.time_col, '00:00').strip()
            for fmt in self.DATETIME_FMTS:
                try:
                    return datetime.strptime(s, fmt)
                except ValueError:
                    continue
        return None

    def _is_fahrenheit(self, row: dict) -> bool:
        """Heuristic: if any temp value > 50, assume Fahrenheit."""
        val = safe_float(row.get(self.temp_col or '', ''), default=None)
        return val is not None and val > 50

    def convert(self, writer: csv.DictWriter, start_idx: int = 0) -> int:
        idx = start_idx
        fahrenheit_detected = None
        nyc_routes = [
            'FDR_Drive_North', 'FDR_Drive_South', 'Manhattan_Midtown_Uptown',
            'Holland_Tunnel_Approach', 'Lincoln_Tunnel_Approach',
            'Cross_Bronx_Expressway', 'Brooklyn_Queens_Expressway',
        ]

        for chunk in chunk_reader(self.path):
            for row in chunk:
                try:
                    dt = self._parse_dt(row)
                    if not dt:
                        self.errors += 1
                        continue

                    temp_raw = safe_float(row.get(self.temp_col or '', 20), default=20.0)

                    # Auto-detect °F vs °C on first valid row
                    if fahrenheit_detected is None and temp_raw is not None:
                        fahrenheit_detected = temp_raw > 50

                    if fahrenheit_detected and temp_raw is not None:
                        temp_c = round((temp_raw - 32) * 5 / 9, 1)
                    else:
                        temp_c = round(temp_raw, 1) if temp_raw is not None else 15.0

                    if not (-60 <= temp_c <= 60):
                        self.errors += 1
                        continue

                    precip  = safe_float(row.get(self.precip_col or '', 0), default=0.0, lo=0)
                    weather_raw = row.get(self.weather_col or '', 'Clear')
                    weather = normalize_weather(weather_raw)

                    wind = safe_float(row.get(self.wind_col or '', 0), default=0.0, lo=0)

                    # Estimate traffic/speed from weather + hour
                    hour = dt.hour
                    is_rush = 7 <= hour <= 9 or 16 <= hour <= 19
                    base_vol = random.randint(2000, 5000) if is_rush else random.randint(300, 2000)
                    w_factor = {'Rain': 0.85, 'Snow': 0.6, 'Fog': 0.7,
                                'Thunderstorm': 0.65, 'Drizzle': 0.9}.get(weather, 1.0)
                    traffic  = int(base_vol * w_factor)
                    speed    = round(max(5.0, 80 * (1 - base_vol / 6000) * w_factor), 1)
                    dist     = round(random.uniform(2.0, 35.0), 2)
                    ttime    = max(60, int((dist / speed) * 3600))
                    route    = random.choice(nyc_routes)

                    writer.writerow({
                        'trip_id':          make_id('WTH', idx),
                        'datetime':         dt.strftime('%Y-%m-%d %H:%M:%S'),
                        'route':            route,
                        'origin_zone':      'Midtown_Manhattan',
                        'dest_zone':        'Downtown_Manhattan',
                        'travel_time_sec':  ttime,
                        'distance_km':      dist,
                        'traffic_volume':   traffic,
                        'avg_speed_kmh':    speed,
                        'temperature_c':    temp_c,
                        'weather':          weather,
                        'precipitation_mm': round(precip or 0, 1),
                        'source_dataset':   'unisys_weather',
                    })
                    self.ok += 1
                    idx += 1

                except Exception:
                    self.errors += 1
        return idx


# ══════════════════════════════════════════════════════════════════════════════
#  WEATHER ENRICHER — joins weather onto taxi/uber rows (by hour)
# ══════════════════════════════════════════════════════════════════════════════

class WeatherEnricher:
    """
    Loads Unisys weather data into a dict keyed by (date, hour).
    Used to fill in temperature/weather on taxi and uber rows
    that have no weather info.
    """

    def __init__(self, path: str):
        self.lookup: Dict = {}
        self._load(path)

    def _load(self, path: str):
        conv = UnisysConverter(path)
        import io, contextlib
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        with contextlib.redirect_stdout(open(os.devnull, 'w')):
            conv.convert(writer, 0)
        buf.seek(0)
        reader = csv.DictReader(buf)
        for row in reader:
            try:
                dt   = datetime.strptime(row['datetime'], '%Y-%m-%d %H:%M:%S')
                key  = (dt.date(), dt.hour)
                self.lookup[key] = {
                    'temperature_c':    row['temperature_c'],
                    'weather':          row['weather'],
                    'precipitation_mm': row['precipitation_mm'],
                }
            except Exception:
                pass
        print(f'  [WeatherEnricher] Loaded {len(self.lookup)} hourly weather records')

    def enrich(self, row: dict) -> dict:
        """Fill missing weather columns from the lookup."""
        if row.get('weather', 'Unknown') not in ('Unknown', '', None):
            return row
        try:
            dt  = datetime.strptime(row['datetime'], '%Y-%m-%d %H:%M:%S')
            key = (dt.date(), dt.hour)
            wx  = self.lookup.get(key)
            if wx:
                if not row.get('temperature_c'):
                    row['temperature_c'] = wx['temperature_c']
                if row.get('weather') in ('Unknown', '', None):
                    row['weather']       = wx['weather']
                if not row.get('precipitation_mm') or row['precipitation_mm'] == '0.0':
                    row['precipitation_mm'] = wx['precipitation_mm']
        except Exception:
            pass
        return row


# ══════════════════════════════════════════════════════════════════════════════
#  SYNTHETIC GAP FILLER
# ══════════════════════════════════════════════════════════════════════════════

class SyntheticFiller:
    """
    If no real datasets are provided (or total rows < min_rows),
    fills up to min_rows with synthetic data matching the same schema.
    Also used to fill temperature gaps in taxi/uber records.
    """

    ROUTES = [
        'Manhattan_Midtown_Uptown', 'Brooklyn_Queens_Expressway',
        'Lincoln_Tunnel_Approach',  'Holland_Tunnel_Approach',
        'FDR_Drive_North',          'FDR_Drive_South',
        'Cross_Bronx_Expressway',   'Belt_Parkway_East',
        'Long_Island_Expressway',   'I94_Minneapolis_Downtown',
        'I94_StPaul_Airport',       'I94_Maplewood_Oakdale',
        'Uber_ZoneA_to_B',          'Uber_ZoneC_to_D',
    ]
    WEATHER_CHOICES = ['Clear', 'Cloudy', 'Rain', 'Snow', 'Fog', 'Thunderstorm', 'Drizzle', 'Mist']
    WEATHER_WEIGHTS = [0.35, 0.25, 0.15, 0.08, 0.07, 0.04, 0.04, 0.02]
    ZONES = ['Midtown_Manhattan', 'Downtown_Brooklyn', 'Flushing_Queens',
             'South_Bronx', 'JFK_Airport', 'Minneapolis_CBD', 'StPaul_CBD']

    def __init__(self, start_date='2019-01-01', end_date='2023-12-31'):
        self.start = datetime.strptime(start_date, '%Y-%m-%d')
        self.end   = datetime.strptime(end_date,   '%Y-%m-%d')

    def _rand_dt(self):
        delta = int((self.end - self.start).total_seconds())
        return self.start + timedelta(seconds=random.randint(0, delta))

    def _traffic_by_hour(self, hour: int) -> int:
        base = random.randint(400, 1800)
        if hour in range(7, 10) or hour in range(16, 20):
            return int(base * random.uniform(3.0, 5.0))
        if hour in range(0, 5):
            return int(base * random.uniform(0.05, 0.3))
        return int(base * random.uniform(0.7, 1.8))

    def generate(self, writer: csv.DictWriter, n: int, start_idx: int = 0):
        PRECIP_MAP = {'Rain': (1, 55), 'Snow': (1, 30), 'Drizzle': (0.2, 10),
                      'Thunderstorm': (5, 80)}
        for i in range(n):
            dt      = self._rand_dt()
            hour    = dt.hour
            route   = random.choice(self.ROUTES)
            weather = random.choices(self.WEATHER_CHOICES, weights=self.WEATHER_WEIGHTS)[0]
            traffic = self._traffic_by_hour(hour)
            speed   = max(4.0, round(random.uniform(55, 115) *
                          max(0.15, 1.0 - traffic / 12_000) *
                          {'Clear':1.0,'Cloudy':0.97,'Mist':0.9,'Drizzle':0.87,
                           'Rain':0.78,'Fog':0.7,'Thunderstorm':0.6,'Snow':0.45}.get(weather,1.0), 1))
            dist    = round(random.uniform(0.4, 48.0), 2)
            ttime   = max(30, int((dist / speed) * 3600))
            precip  = round(random.uniform(*PRECIP_MAP[weather]), 1) if weather in PRECIP_MAP else 0.0
            temp    = round(max(-25.0, min(42.0, random.gauss(12, 12))), 1)

            writer.writerow({
                'trip_id':          make_id('SYN', start_idx + i),
                'datetime':         dt.strftime('%Y-%m-%d %H:%M:%S'),
                'route':            route,
                'origin_zone':      random.choice(self.ZONES),
                'dest_zone':        random.choice(self.ZONES),
                'travel_time_sec':  ttime,
                'distance_km':      dist,
                'traffic_volume':   traffic,
                'avg_speed_kmh':    speed,
                'temperature_c':    temp,
                'weather':          weather,
                'precipitation_mm': precip,
                'source_dataset':   'synthetic',
            })


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════════════════════

def print_stats(label: str, ok: int, errors: int):
    total   = ok + errors
    pct_ok  = 100 * ok / total if total else 0
    pct_err = 100 * errors / total if total else 0
    print(f'  {label:<10} : {ok:>8,} rows OK ({pct_ok:.1f}%)   '
          f'{errors:>6,} rejected ({pct_err:.1f}%)')


def main():
    parser = argparse.ArgumentParser(
        description='Convert Kaggle transport datasets to unified MapReduce schema'
    )
    parser.add_argument('--taxi',   help='NYC Yellow Taxi CSV path')
    parser.add_argument('--metro',  help='Metro Interstate Traffic Volume CSV path')
    parser.add_argument('--uber',   help='Uber Movement CSV path')
    parser.add_argument('--unisys', help='Unisys Weather CSV path')
    parser.add_argument('--out',    default='/opt/data/transport_raw.csv',
                        help='Output CSV path (default: /opt/data/transport_raw.csv)')
    parser.add_argument('--min-rows', type=int, default=50_000,
                        help='Minimum output rows — topped up with synthetic data (default: 50000)')
    parser.add_argument('--max-rows', type=int, default=0,
                        help='Cap total rows per source (0 = no cap)')
    args = parser.parse_args()

    if not any([args.taxi, args.metro, args.uber, args.unisys]):
        print('No real datasets supplied — generating fully synthetic data.\n'
              'Provide at least one --taxi / --metro / --uber / --unisys to use real data.')

    print(f'\n{"="*60}')
    print(f'  Smart Mobility — Kaggle Data Converter')
    print(f'{"="*60}\n')
    print(f'  Output  : {args.out}')
    print(f'  Min rows: {args.min_rows:,}\n')

    os.makedirs(os.path.dirname(args.out) or '.', exist_ok=True)

    # Optional: load weather enricher upfront if unisys provided
    enricher: Optional[WeatherEnricher] = None
    if args.unisys and os.path.isfile(args.unisys):
        print(f'[+] Loading Unisys weather for enrichment...')
        try:
            enricher = WeatherEnricher(args.unisys)
        except Exception as e:
            print(f'  [WARN] WeatherEnricher failed: {e}')

    total_rows = 0
    stats: Dict[str, tuple] = {}

    with open(args.out, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()

        # ── NYC Taxi ──────────────────────────────────────────────────────────
        if args.taxi and os.path.isfile(args.taxi):
            print(f'[+] Converting NYC Yellow Taxi: {args.taxi}')
            conv = TaxiConverter(args.taxi)
            total_rows = conv.convert(writer, total_rows)
            stats['nyc_taxi'] = (conv.ok, conv.errors)
            print_stats('NYC Taxi', conv.ok, conv.errors)

        # ── Metro Interstate ──────────────────────────────────────────────────
        if args.metro and os.path.isfile(args.metro):
            print(f'\n[+] Converting Metro Interstate: {args.metro}')
            conv = MetroConverter(args.metro)
            total_rows = conv.convert(writer, total_rows)
            stats['metro'] = (conv.ok, conv.errors)
            print_stats('Metro I-94', conv.ok, conv.errors)

        # ── Uber Movement ─────────────────────────────────────────────────────
        if args.uber and os.path.isfile(args.uber):
            print(f'\n[+] Converting Uber Movement: {args.uber}')
            conv = UberConverter(args.uber)
            total_rows = conv.convert(writer, total_rows)
            stats['uber'] = (conv.ok, conv.errors)
            print_stats('Uber', conv.ok, conv.errors)

        # ── Unisys (standalone rows) ──────────────────────────────────────────
        if args.unisys and os.path.isfile(args.unisys):
            print(f'\n[+] Converting Unisys Weather: {args.unisys}')
            conv = UnisysConverter(args.unisys)
            total_rows = conv.convert(writer, total_rows)
            stats['unisys'] = (conv.ok, conv.errors)
            print_stats('Unisys', conv.ok, conv.errors)

        # ── Synthetic fill ────────────────────────────────────────────────────
        gap = max(0, args.min_rows - total_rows)
        if gap > 0:
            print(f'\n[+] Filling {gap:,} synthetic rows to reach {args.min_rows:,} minimum...')
            filler = SyntheticFiller()
            filler.generate(writer, gap, total_rows)
            total_rows += gap
            print(f'  synthetic  : {gap:,} rows added')

    # ── Summary ───────────────────────────────────────────────────────────────
    size_mb = os.path.getsize(args.out) / 1e6
    print(f'\n{"="*60}')
    print(f'  DONE — {total_rows:,} rows → {args.out}')
    print(f'  File size : {size_mb:.1f} MB')
    print(f'{"="*60}\n')
    print('  Next steps:')
    print('    docker exec -it smart-mobility-hadoop /opt/scripts/run_pipeline.sh')
    print()


if __name__ == '__main__':
    main()
