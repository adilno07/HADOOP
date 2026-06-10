#!/usr/bin/env python3
"""
data_profiler.py — Pre-pipeline Data Quality Report
====================================================
Reads transport_raw.csv and prints a full quality audit:
  - Row counts per source
  - Missing value rates per column
  - Value range distributions
  - Hourly/daily traffic patterns
  - Weather condition breakdown
  - Dirty row catalogue (first 10 examples per issue)

Outputs:
  /opt/results/data_profile.txt   (text report)
  /opt/results/data_profile.png   (charts)

Usage
-----
  python3 data_profiler.py [--input path] [--out-dir path]
"""

import argparse
import csv
import os
import sys
from collections import defaultdict, Counter
from datetime import datetime

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.gridspec as gridspec
    import numpy as np
except ImportError:
    os.system('pip3 install matplotlib numpy -q')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.gridspec as gridspec
    import numpy as np

# ── Config ────────────────────────────────────────────────────────────────────
INPUT_DEFAULT  = '/opt/data/transport_raw.csv'
OUTDIR_DEFAULT = '/opt/results'

NUMERIC_COLS = [
    'travel_time_sec', 'distance_km', 'traffic_volume',
    'avg_speed_kmh', 'temperature_c', 'precipitation_mm',
]
ALL_COLS = [
    'trip_id', 'datetime', 'route', 'origin_zone', 'dest_zone',
    'travel_time_sec', 'distance_km', 'traffic_volume', 'avg_speed_kmh',
    'temperature_c', 'weather', 'precipitation_mm', 'source_dataset',
]
VALID_RANGES = {
    'travel_time_sec':  (30,    28_800),
    'distance_km':      (0.1,   300),
    'traffic_volume':   (0,     50_000),
    'avg_speed_kmh':    (1,     220),
    'temperature_c':    (-60,   60),
    'precipitation_mm': (0,     500),
}

# ── Dark theme ────────────────────────────────────────────────────────────────
BG     = '#1a1a2e'
PANEL  = '#16213e'
TEXT   = '#e0e0e0'
ACCENT = '#e94560'
BLUE   = '#0f7bdb'
GREEN  = '#2ecc71'
AMBER  = '#f39c12'
RED    = '#e74c3c'

plt.rcParams.update({
    'figure.facecolor':  BG,
    'axes.facecolor':    PANEL,
    'axes.edgecolor':    '#444',
    'axes.labelcolor':   TEXT,
    'xtick.color':       TEXT,
    'ytick.color':       TEXT,
    'text.color':        TEXT,
    'grid.color':        '#2a2a4a',
    'grid.linewidth':    0.5,
    'font.size':         9,
})


# ══════════════════════════════════════════════════════════════════════════════
#  DATA LOADER
# ══════════════════════════════════════════════════════════════════════════════

def load_data(path: str):
    rows = []
    issues = defaultdict(list)
    total  = 0

    with open(path, encoding='utf-8', errors='replace') as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            total += 1
            row_issues = []

            # Missing fields
            for col in ALL_COLS:
                if col not in row or row[col].strip() == '':
                    issues['missing_' + col].append(i)
                    row_issues.append(f'missing:{col}')

            # Range checks
            for col, (lo, hi) in VALID_RANGES.items():
                val = row.get(col, '').strip()
                if val:
                    try:
                        v = float(val)
                        if not (lo <= v <= hi):
                            issues['range_' + col].append(i)
                            row_issues.append(f'range:{col}={v}')
                    except ValueError:
                        issues['parse_' + col].append(i)
                        row_issues.append(f'parse:{col}')

            # Date format
            dt_str = row.get('datetime', '').strip()
            dt = None
            for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S', '%m/%d/%Y %H:%M:%S']:
                try:
                    dt = datetime.strptime(dt_str, fmt)
                    break
                except ValueError:
                    continue
            if not dt:
                issues['bad_datetime'].append(i)
                row_issues.append('bad_datetime')

            row['_issues']  = row_issues
            row['_dt']      = dt
            row['_row_num'] = i
            rows.append(row)

    return rows, issues, total


# ══════════════════════════════════════════════════════════════════════════════
#  STATISTICS
# ══════════════════════════════════════════════════════════════════════════════

def compute_stats(rows):
    stats = {}

    # Per-source counts
    stats['by_source'] = Counter(r.get('source_dataset', 'unknown') for r in rows)

    # Missing rates
    stats['missing'] = {}
    n = len(rows)
    for col in ALL_COLS:
        missing = sum(1 for r in rows if not r.get(col, '').strip())
        stats['missing'][col] = (missing, round(100 * missing / n, 1) if n else 0)

    # Numeric distributions
    stats['numeric'] = {}
    for col in NUMERIC_COLS:
        vals = []
        for r in rows:
            v = r.get(col, '').strip()
            if v:
                try:
                    vals.append(float(v))
                except ValueError:
                    pass
        if vals:
            arr = np.array(vals)
            stats['numeric'][col] = {
                'min': float(arr.min()),   'max': float(arr.max()),
                'mean': float(arr.mean()), 'median': float(np.median(arr)),
                'std':  float(arr.std()),  'p5': float(np.percentile(arr, 5)),
                'p95':  float(np.percentile(arr, 95)),
                'vals': arr,
            }

    # Hourly distribution
    hourly = defaultdict(int)
    for r in rows:
        if r['_dt']:
            hourly[r['_dt'].hour] += 1
    stats['hourly'] = dict(sorted(hourly.items()))

    # Day-of-week
    dow = defaultdict(int)
    dow_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    for r in rows:
        if r['_dt']:
            dow[r['_dt'].weekday()] += 1
    stats['dow'] = {dow_names[k]: v for k, v in sorted(dow.items())}

    # Monthly
    monthly = defaultdict(int)
    month_names = ['Jan','Feb','Mar','Apr','May','Jun',
                   'Jul','Aug','Sep','Oct','Nov','Dec']
    for r in rows:
        if r['_dt']:
            monthly[r['_dt'].month] += 1
    stats['monthly'] = {month_names[k-1]: v for k, v in sorted(monthly.items())}

    # Weather breakdown
    stats['weather'] = Counter(r.get('weather', 'Unknown') for r in rows)

    # Route breakdown (top 15)
    stats['routes'] = Counter(r.get('route', 'Unknown') for r in rows).most_common(15)

    # Clean vs dirty
    stats['dirty'] = sum(1 for r in rows if r['_issues'])
    stats['clean'] = len(rows) - stats['dirty']

    return stats


# ══════════════════════════════════════════════════════════════════════════════
#  TEXT REPORT
# ══════════════════════════════════════════════════════════════════════════════

def write_text_report(rows, stats, issues, total, out_path):
    lines = []
    SEP  = '=' * 68
    SEP2 = '-' * 68

    lines += [SEP, '  SMART MOBILITY — DATA QUALITY PROFILE REPORT', SEP,
              f'  Generated  : {datetime.now():%Y-%m-%d %H:%M:%S}',
              f'  Input rows : {total:,}',
              f'  Clean rows : {stats["clean"]:,}  ({100*stats["clean"]/total:.1f}%)',
              f'  Dirty rows : {stats["dirty"]:,}  ({100*stats["dirty"]/total:.1f}%)',
              SEP2, '']

    # Source breakdown
    lines += ['  ROWS BY SOURCE DATASET', SEP2]
    for src, cnt in sorted(stats['by_source'].items(), key=lambda x: -x[1]):
        bar = '█' * int(30 * cnt / total)
        lines.append(f'  {src:<30} {cnt:>8,}  {bar}')
    lines.append('')

    # Missing values
    lines += ['  MISSING VALUE RATES', SEP2]
    for col in ALL_COLS:
        missing, pct = stats['missing'][col]
        flag = '  ⚠' if pct > 10 else ('  ✓' if pct == 0 else '   ')
        lines.append(f'  {col:<25} {missing:>8,}  ({pct:5.1f}%){flag}')
    lines.append('')

    # Numeric stats
    lines += ['  NUMERIC COLUMN STATISTICS', SEP2]
    lines.append(f'  {"Column":<22} {"Min":>10} {"Mean":>10} {"Median":>10} {"Max":>10} {"Std":>10}')
    lines.append('  ' + '-' * 66)
    for col, s in stats['numeric'].items():
        lines.append(
            f'  {col:<22} {s["min"]:>10.1f} {s["mean"]:>10.1f} '
            f'{s["median"]:>10.1f} {s["max"]:>10.1f} {s["std"]:>10.1f}'
        )
    lines.append('')

    # Top routes
    lines += ['  TOP 15 ROUTES BY RECORD COUNT', SEP2]
    for route, cnt in stats['routes']:
        bar = '█' * int(20 * cnt / max(c for _, c in stats['routes']))
        lines.append(f'  {route:<40} {cnt:>7,}  {bar}')
    lines.append('')

    # Weather breakdown
    lines += ['  WEATHER CONDITION BREAKDOWN', SEP2]
    total_wx = sum(stats['weather'].values())
    for wx, cnt in stats['weather'].most_common():
        bar = '█' * int(20 * cnt / total_wx)
        lines.append(f'  {wx:<20} {cnt:>8,}  ({100*cnt/total_wx:5.1f}%)  {bar}')
    lines.append('')

    # Issue summary
    lines += ['  DATA ISSUE SUMMARY', SEP2]
    for issue_key in sorted(issues.keys()):
        cnt  = len(issues[issue_key])
        pct  = 100 * cnt / total
        flag = '  !!!  ' if pct > 5 else '       '
        lines.append(f'  {issue_key:<35} {cnt:>7,} rows ({pct:5.1f}%){flag}')

        # Show first 3 examples
        for row_num in list(issues[issue_key])[:3]:
            r = rows[row_num]
            lines.append(f'       Row {row_num:>6}: {r.get("trip_id","?")} '
                         f'| {r.get("datetime","?")} '
                         f'| issues={r.get("_issues",[])}')
    lines.append('')
    lines.append(SEP)
    lines.append('  END OF REPORT')
    lines.append(SEP)

    with open(out_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    # Also print to stdout
    for line in lines:
        print(line)


# ══════════════════════════════════════════════════════════════════════════════
#  CHARTS
# ══════════════════════════════════════════════════════════════════════════════

def plot_charts(stats, out_path):
    fig = plt.figure(figsize=(20, 14), facecolor=BG)
    fig.suptitle('Smart Mobility — Data Quality Profile',
                 fontsize=16, fontweight='bold', color=TEXT, y=0.98)

    gs = gridspec.GridSpec(3, 4, figure=fig,
                           hspace=0.45, wspace=0.38,
                           left=0.06, right=0.97, top=0.93, bottom=0.06)

    # ── 1. Source breakdown (pie) ─────────────────────────────────────────────
    ax = fig.add_subplot(gs[0, 0])
    src = stats['by_source']
    colors = [BLUE, ACCENT, GREEN, AMBER, '#9b59b6', '#1abc9c']
    wedges, texts, autos = ax.pie(
        src.values(), labels=src.keys(),
        colors=colors[:len(src)], autopct='%1.1f%%', startangle=140,
        textprops={'color': TEXT, 'fontsize': 7},
        wedgeprops={'edgecolor': '#333', 'linewidth': 0.8},
    )
    for a in autos: a.set_color('white'); a.set_fontsize(7)
    ax.set_title('Rows by source', color=TEXT, fontsize=10, fontweight='bold')

    # ── 2. Missing value heatmap ──────────────────────────────────────────────
    ax = fig.add_subplot(gs[0, 1:3])
    cols_display = [c for c in ALL_COLS if c not in ('trip_id',)]
    pcts = [stats['missing'][c][1] for c in cols_display]
    bar_colors = [RED if p > 10 else AMBER if p > 3 else GREEN for p in pcts]
    bars = ax.barh(range(len(cols_display)), pcts, color=bar_colors, edgecolor='#333')
    ax.set_yticks(range(len(cols_display)))
    ax.set_yticklabels(cols_display, fontsize=8)
    ax.set_xlabel('Missing value rate (%)', fontsize=9)
    ax.set_title('Missing Values per Column', color=TEXT, fontsize=10, fontweight='bold')
    ax.axvline(5, color=AMBER, linestyle='--', linewidth=0.8, alpha=0.7)
    ax.axvline(10, color=RED, linestyle='--', linewidth=0.8, alpha=0.7)
    for bar, pct in zip(bars, pcts):
        ax.text(bar.get_width() + 0.2, bar.get_y() + bar.get_height()/2,
                f'{pct:.1f}%', va='center', fontsize=7, color=TEXT)
    ax.invert_yaxis()

    # ── 3. Clean vs dirty (donut) ─────────────────────────────────────────────
    ax = fig.add_subplot(gs[0, 3])
    clean = stats['clean']
    dirty = stats['dirty']
    total = clean + dirty
    wedges, _ = ax.pie(
        [clean, dirty], colors=[GREEN, RED],
        startangle=90, wedgeprops={'edgecolor': '#333', 'linewidth': 1, 'width': 0.5},
    )
    ax.text(0, 0, f'{100*clean/total:.1f}%\nclean',
            ha='center', va='center', fontsize=11, fontweight='bold', color=GREEN)
    ax.set_title('Data Quality', color=TEXT, fontsize=10, fontweight='bold')
    ax.legend(['Clean', 'Has issues'], loc='lower center',
              fontsize=7, facecolor=PANEL, labelcolor=TEXT, framealpha=0.5)

    # ── 4. Hourly traffic pattern ─────────────────────────────────────────────
    ax = fig.add_subplot(gs[1, 0:2])
    hours  = list(range(24))
    counts = [stats['hourly'].get(h, 0) for h in hours]
    rush   = [ACCENT if (7<=h<=9 or 16<=h<=19) else BLUE for h in hours]
    ax.bar(hours, counts, color=rush, edgecolor='#333', linewidth=0.4)
    ax.set_xticks(hours)
    ax.set_xticklabels([f'{h:02d}h' for h in hours], fontsize=7, rotation=45)
    ax.set_ylabel('Record count', fontsize=9)
    ax.set_title('Records by Hour of Day', color=TEXT, fontsize=10, fontweight='bold')
    ax.axvspan(7, 9, alpha=0.1, color=ACCENT)
    ax.axvspan(16, 19, alpha=0.1, color=ACCENT)
    ax.text(8, max(counts)*0.9, 'Morning\nrush', ha='center', fontsize=7, color=ACCENT)
    ax.text(17.5, max(counts)*0.9, 'Evening\nrush', ha='center', fontsize=7, color=ACCENT)
    ax.grid(axis='y')

    # ── 5. Day-of-week pattern ────────────────────────────────────────────────
    ax = fig.add_subplot(gs[1, 2])
    dow_labels = list(stats['dow'].keys())
    dow_vals   = list(stats['dow'].values())
    dow_colors = [ACCENT if d in ('Sat','Sun') else BLUE for d in dow_labels]
    ax.bar(range(len(dow_labels)), dow_vals, color=dow_colors, edgecolor='#333')
    ax.set_xticks(range(len(dow_labels)))
    ax.set_xticklabels(dow_labels, fontsize=8)
    ax.set_title('Records by Day of Week', color=TEXT, fontsize=10, fontweight='bold')
    ax.grid(axis='y')

    # ── 6. Monthly pattern ────────────────────────────────────────────────────
    ax = fig.add_subplot(gs[1, 3])
    mo_labels = list(stats['monthly'].keys())
    mo_vals   = list(stats['monthly'].values())
    ax.bar(range(len(mo_labels)), mo_vals, color=BLUE, edgecolor='#333')
    ax.set_xticks(range(len(mo_labels)))
    ax.set_xticklabels(mo_labels, fontsize=7, rotation=45)
    ax.set_title('Records by Month', color=TEXT, fontsize=10, fontweight='bold')
    ax.grid(axis='y')

    # ── 7. Speed distribution ─────────────────────────────────────────────────
    ax = fig.add_subplot(gs[2, 0])
    if 'avg_speed_kmh' in stats['numeric']:
        s = stats['numeric']['avg_speed_kmh']
        ax.hist(s['vals'], bins=50, color=BLUE, edgecolor='#333', linewidth=0.3)
        ax.axvline(s['mean'], color=AMBER, linestyle='--', linewidth=1.2,
                   label=f'Mean {s["mean"]:.1f}')
        ax.axvline(s['median'], color=GREEN, linestyle='--', linewidth=1.2,
                   label=f'Median {s["median"]:.1f}')
        ax.legend(fontsize=7, facecolor=PANEL, labelcolor=TEXT, framealpha=0.5)
        ax.set_xlabel('Speed (km/h)', fontsize=9)
        ax.set_title('Speed Distribution', color=TEXT, fontsize=10, fontweight='bold')
        ax.grid(axis='y')

    # ── 8. Traffic volume distribution ───────────────────────────────────────
    ax = fig.add_subplot(gs[2, 1])
    if 'traffic_volume' in stats['numeric']:
        s = stats['numeric']['traffic_volume']
        ax.hist(s['vals'], bins=50, color=ACCENT, edgecolor='#333', linewidth=0.3)
        ax.axvline(s['mean'], color=AMBER, linestyle='--', linewidth=1.2,
                   label=f'Mean {s["mean"]:.0f}')
        ax.legend(fontsize=7, facecolor=PANEL, labelcolor=TEXT, framealpha=0.5)
        ax.set_xlabel('Traffic volume', fontsize=9)
        ax.set_title('Traffic Volume Distribution', color=TEXT, fontsize=10, fontweight='bold')
        ax.grid(axis='y')

    # ── 9. Weather breakdown ──────────────────────────────────────────────────
    ax = fig.add_subplot(gs[2, 2])
    wx_items = stats['weather'].most_common(8)
    wx_labels = [w for w, _ in wx_items]
    wx_vals   = [c for _, c in wx_items]
    wx_colors = {
        'Clear': GREEN, 'Cloudy': BLUE, 'Rain': '#3498db',
        'Snow': '#ecf0f1', 'Fog': '#95a5a6', 'Thunderstorm': RED,
        'Drizzle': '#2980b9', 'Mist': '#7f8c8d', 'Unknown': '#555',
    }
    colors_wx = [wx_colors.get(w, AMBER) for w in wx_labels]
    ax.barh(range(len(wx_labels)), wx_vals, color=colors_wx, edgecolor='#333')
    ax.set_yticks(range(len(wx_labels)))
    ax.set_yticklabels(wx_labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_title('Weather Conditions', color=TEXT, fontsize=10, fontweight='bold')
    ax.grid(axis='x')

    # ── 10. Top routes ────────────────────────────────────────────────────────
    ax = fig.add_subplot(gs[2, 3])
    route_labels = [r[:22] for r, _ in stats['routes'][:10]]
    route_vals   = [c for _, c in stats['routes'][:10]]
    ax.barh(range(len(route_labels)), route_vals, color=BLUE, edgecolor='#333')
    ax.set_yticks(range(len(route_labels)))
    ax.set_yticklabels(route_labels, fontsize=7)
    ax.invert_yaxis()
    ax.set_title('Top 10 Routes', color=TEXT, fontsize=10, fontweight='bold')
    ax.grid(axis='x')

    plt.savefig(out_path, dpi=150, bbox_inches='tight', facecolor=BG)
    print(f'\n  [OK] Charts saved: {out_path}')


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description='Data Quality Profiler')
    parser.add_argument('--input',   default=INPUT_DEFAULT)
    parser.add_argument('--out-dir', default=OUTDIR_DEFAULT)
    args = parser.parse_args()

    if not os.path.isfile(args.input):
        print(f'[ERROR] Input not found: {args.input}')
        sys.exit(1)

    os.makedirs(args.out_dir, exist_ok=True)

    print(f'=== Data Profiler — {args.input} ===\n')
    print('Loading data...')
    rows, issues, total = load_data(args.input)
    print(f'Loaded {total:,} rows. Computing stats...\n')

    stats = compute_stats(rows)

    txt_path = os.path.join(args.out_dir, 'data_profile.txt')
    png_path = os.path.join(args.out_dir, 'data_profile.png')

    write_text_report(rows, stats, issues, total, txt_path)
    plot_charts(stats, png_path)

    print(f'\n  Text report : {txt_path}')
    print(f'  Charts      : {png_path}')


if __name__ == '__main__':
    main()
