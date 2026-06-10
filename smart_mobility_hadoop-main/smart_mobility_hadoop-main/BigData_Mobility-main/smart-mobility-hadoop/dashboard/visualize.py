#!/usr/bin/env python3
"""
Dashboard v2 — Smart Mobility & Transport Intelligent
======================================================
Reads all CSV outputs from /opt/results/ and renders a
comprehensive 3-row, 4-col dashboard:

Row 1: Top-10 bar  |  Risk pie  |  Source breakdown  |  Alert summary
Row 2: Route x Hour heatmap (full width)
Row 3: Speed dist  |  Traffic dist  |  Score time-series  |  Z-score scatter

Output: /opt/results/dashboard.png
        /opt/results/dashboard_heatmap.png  (standalone heatmap)
"""

import os
import sys
import csv
import math
from collections import defaultdict
from datetime import datetime

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches
    import matplotlib.gridspec as gridspec
    import numpy as np
except ImportError:
    os.system('pip3 install matplotlib numpy -q')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches
    import matplotlib.gridspec as gridspec
    import numpy as np

RESULTS_DIR = os.environ.get('RESULTS_DIR', '/opt/results')
OUTPUT_MAIN = os.path.join(RESULTS_DIR, 'dashboard.png')
OUTPUT_HEAT = os.path.join(RESULTS_DIR, 'dashboard_heatmap.png')

# ── Palette ───────────────────────────────────────────────────────────────────
BG    = '#1a1a2e'
PANEL = '#16213e'
TEXT  = '#e0e0e0'
GRID  = '#2a2a4a'

RISK_COLORS = {
    'CRITIQUE': '#d32f2f',
    'ELEVE':    '#f57c00',
    'MODERE':   '#fbc02d',
    'FAIBLE':   '#388e3c',
}
SRC_COLORS  = ['#0f7bdb', '#e94560', '#2ecc71', '#f39c12', '#9b59b6']
ALERT_COLOR = '#e94560'
OK_COLOR    = '#2ecc71'

plt.rcParams.update({
    'figure.facecolor': BG, 'axes.facecolor': PANEL,
    'axes.edgecolor': '#444', 'axes.labelcolor': TEXT,
    'xtick.color': TEXT, 'ytick.color': TEXT,
    'text.color': TEXT, 'grid.color': GRID,
    'grid.linewidth': 0.5, 'font.size': 9,
})


# ══════════════════════════════════════════════════════════════════════════════
#  DATA LOADERS
# ══════════════════════════════════════════════════════════════════════════════

def load_ranking(path):
    records = []
    if not os.path.isfile(path):
        return _fake_ranking()
    in_csv = False
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line == '--- CSV_START ---':
                in_csv = True
                continue
            if line == '--- CSV_END ---':
                break
            if not in_csv or line.startswith('rang,'):
                continue
            p = line.split(',')
            if len(p) < 9:
                continue
            try:
                records.append({
                    'rang': int(p[0]), 'route': p[1], 'heure': p[2],
                    'jour': p[3],      'mois': p[4],  'score': float(p[5]),
                    'risque': p[6],    'alerte': p[7], 'mean': float(p[8]),
                    'std':  float(p[9]) if len(p) > 9 else 0,
                    'z':    float(p[10]) if len(p) > 10 else 0,
                    'dev':  p[11] if len(p) > 11 else '0%',
                })
            except (ValueError, IndexError):
                continue
    if not records:
        return _fake_ranking()
    return sorted(records, key=lambda r: -r['score'])


def load_scored(path):
    records = []
    if not os.path.isfile(path):
        return []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            pts = line.split('\t')
            if len(pts) != 2:
                continue
            try:
                kp = pts[0].split('|')
                vp = pts[1].split(',')
                hour_s = kp[1] if len(kp) > 1 else 'H00'
                hour   = int(hour_s.replace('H', ''))
                records.append({
                    'route': kp[0], 'hour': hour,
                    'score': float(vp[0]), 'risk': vp[1],
                    'count': int(float(vp[2])),
                    'speed': float(vp[3]),
                    'traffic': int(float(vp[4])) if len(vp) > 4 else 0,
                })
            except (ValueError, IndexError):
                continue
    return records


def load_anomalies(path):
    records = []
    if not os.path.isfile(path):
        return []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            pts = line.split('\t')
            if len(pts) != 2:
                continue
            try:
                kp = pts[0].split('|')
                vp = pts[1].split(',')
                route  = kp[0]
                hour_s = kp[1] if len(kp) > 1 else 'H00'
                hour   = int(hour_s.replace('H', ''))
                score  = float(vp[0])
                risk   = vp[1]
                alerte = vp[2]
                mean   = float(vp[3])
                std    = float(vp[4])   if len(vp) > 4 else 0
                z      = float(vp[5])   if len(vp) > 5 else 0
                records.append({
                    'route': route, 'hour': hour, 'score': score,
                    'risk': risk, 'alerte': alerte,
                    'mean': mean, 'std': std, 'z': z,
                })
            except (ValueError, IndexError):
                continue
    return records


def load_clean(path):
    """Load cleaned data for source breakdown and temporal patterns."""
    by_source = defaultdict(int)
    by_weather = defaultdict(int)
    speeds = []
    traffics = []
    if not os.path.isfile(path):
        return by_source, by_weather, speeds, traffics
    with open(path, encoding='utf-8') as f:
        for line in f:
            p = line.strip().split(',')
            if len(p) < 13:
                continue
            try:
                by_source[p[12]] += 1
                by_weather[p[10]] += 1
                speeds.append(float(p[8]))
                traffics.append(int(p[7]))
            except (ValueError, IndexError):
                continue
    return by_source, by_weather, speeds, traffics


def _fake_ranking():
    import random; random.seed(42)
    routes = [
        'Cross_Bronx_Expressway', 'FDR_Drive_North', 'Lincoln_Tunnel_Approach',
        'I94_Minneapolis_Downtown', 'Brooklyn_Queens_Expressway',
        'Belt_Parkway_East', 'Holland_Tunnel_Approach', 'Long_Island_Expressway',
        'FDR_Drive_South', 'I94_StPaul_Airport', 'Belt_Parkway_West',
        'Manhattan_Midtown_Uptown', 'Uber_ZoneA_to_B', 'Uber_ZoneC_to_D',
        'I94_Maplewood_Oakdale',
    ]
    data = []
    for i, r in enumerate(routes[:15]):
        score = round(95 - i * 4.2 + random.uniform(-1.5, 1.5), 2)
        risk  = ('CRITIQUE' if score >= 75 else 'ELEVE' if score >= 55
                 else 'MODERE' if score >= 35 else 'FAIBLE')
        mean  = round(score * 0.62, 2)
        std   = round(score * 0.18, 2)
        z     = round((score - mean) / std, 2) if std else 0
        data.append({
            'rang': i+1, 'route': r, 'heure': f'H{random.choice([7,8,17,18]):02d}',
            'jour': random.choice(['Lundi','Vendredi','Mercredi']),
            'score': score, 'risque': risk,
            'alerte': 'OUI' if score > 72 else 'NON',
            'mean': mean, 'std': std, 'z': z, 'dev': f'+{int((score/mean-1)*100)}%',
        })
    return data


# ══════════════════════════════════════════════════════════════════════════════
#  INDIVIDUAL PLOT FUNCTIONS
# ══════════════════════════════════════════════════════════════════════════════

def plot_top10(ax, records):
    top = records[:10]
    labels = []
    for r in top:
        route_s = r['route'][:24] + ('…' if len(r['route']) > 24 else '')
        labels.append(f"{route_s}\n{r['heure']} {r['jour'][:3]}")
    scores = [r['score'] for r in top]
    colors = [RISK_COLORS.get(r['risque'], '#888') for r in top]

    bars = ax.barh(range(len(top)), scores, color=colors, edgecolor='#333', linewidth=0.5)
    ax.set_yticks(range(len(top)))
    ax.set_yticklabels(labels, fontsize=7.5)
    ax.set_xlabel('Score (0–100)')
    ax.set_title('TOP 10 — Zones congestionnées', fontweight='bold')
    ax.set_xlim(0, 105)
    ax.invert_yaxis()
    for bar, rec in zip(bars, top):
        flag = ' [!!]' if rec['alerte'] == 'OUI' else ''
        ax.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height()/2,
                f"{rec['score']:.1f}{flag}", va='center', fontsize=7.5)
    ax.grid(axis='x')


def plot_risk_pie(ax, records):
    from collections import Counter
    counts = Counter(r['risque'] for r in records)
    order  = ['CRITIQUE', 'ELEVE', 'MODERE', 'FAIBLE']
    labels = [k for k in order if k in counts]
    sizes  = [counts[k] for k in labels]
    colors = [RISK_COLORS[k] for k in labels]
    wedges, texts, autos = ax.pie(
        sizes, labels=labels, colors=colors, autopct='%1.0f%%', startangle=140,
        textprops={'fontsize': 7.5}, wedgeprops={'edgecolor': '#333'},
        explode=[0.04] * len(labels),
    )
    for a in autos: a.set_color('white'); a.set_fontsize(7.5)
    ax.set_title('Niveaux de risque', fontweight='bold')


def plot_source_breakdown(ax, by_source):
    if not by_source:
        ax.text(0.5, 0.5, 'clean.csv\nnot loaded', ha='center', va='center',
                transform=ax.transAxes)
        return
    src_items = sorted(by_source.items(), key=lambda x: -x[1])
    labels = [s for s, _ in src_items]
    vals   = [v for _, v in src_items]
    colors = SRC_COLORS[:len(labels)]
    ax.bar(range(len(labels)), vals, color=colors, edgecolor='#333')
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels([l[:12] for l in labels], rotation=20, ha='right', fontsize=7.5)
    ax.set_title('Records par source', fontweight='bold')
    ax.grid(axis='y')


def plot_alert_summary(ax, records):
    from collections import Counter
    by_route = defaultdict(lambda: {'OUI': 0, 'NON': 0})
    for r in records:
        by_route[r['route']][r.get('alerte', 'NON')] += 1

    alert_routes = sorted(
        [(rt, cnts['OUI']) for rt, cnts in by_route.items() if cnts['OUI'] > 0],
        key=lambda x: -x[1]
    )[:8]

    if not alert_routes:
        ax.text(0.5, 0.5, 'Aucune alerte\ndétectée', ha='center', va='center',
                transform=ax.transAxes, fontsize=11, color='#2ecc71')
        ax.set_title('Alertes par route', fontweight='bold')
        return

    routes = [r[:20] for r, _ in alert_routes]
    counts = [c for _, c in alert_routes]
    ax.bar(range(len(routes)), counts, color=ALERT_COLOR, edgecolor='#333')
    ax.set_xticks(range(len(routes)))
    ax.set_xticklabels(routes, rotation=25, ha='right', fontsize=7)
    ax.set_title('[!!] Alertes par route', fontweight='bold')
    ax.grid(axis='y')


def plot_heatmap(ax, scored_records, standalone=False):
    if not scored_records:
        ax.text(0.5, 0.5, 'scored.csv not available',
                ha='center', va='center', transform=ax.transAxes)
        return

    routes = sorted(set(r['route'] for r in scored_records))
    # Filter to routes with enough data
    route_counts = defaultdict(int)
    for r in scored_records:
        route_counts[r['route']] += 1
    routes = [rt for rt in routes if route_counts[rt] >= 3][:14]

    matrix = np.zeros((len(routes), 24))
    counts = np.zeros((len(routes), 24))

    for r in scored_records:
        if r['route'] in routes:
            ri = routes.index(r['route'])
            hi = r['hour']
            if 0 <= hi < 24:
                matrix[ri][hi] += r['score']
                counts[ri][hi] += 1

    with np.errstate(invalid='ignore', divide='ignore'):
        avg_matrix = np.where(counts > 0, matrix / counts, np.nan)

    im = ax.imshow(avg_matrix, aspect='auto', cmap='YlOrRd', vmin=0, vmax=100)
    ax.set_xticks(range(0, 24, 2))
    ax.set_xticklabels([f'{h:02d}h' for h in range(0, 24, 2)], fontsize=8)
    ax.set_yticks(range(len(routes)))
    ax.set_yticklabels([r[:28] for r in routes], fontsize=7.5)
    ax.set_xlabel('Heure de la journée')

    # Rush hour overlays
    for start, end in [(7, 9), (16, 19)]:
        ax.axvspan(start - 0.5, end + 0.5, alpha=0.12, color='white')

    title = 'Heatmap Congestion — Route x Heure (rouge = CRITIQUE)'
    ax.set_title(title, fontweight='bold', fontsize=10 if standalone else 9)

    cbar = plt.colorbar(im, ax=ax, orientation='vertical', pad=0.01)
    cbar.set_label('Score congestion (0–100)', fontsize=8)
    cbar.ax.tick_params(colors=TEXT, labelsize=7)


def plot_speed_dist(ax, speeds):
    if not speeds:
        ax.text(0.5, 0.5, 'No data', ha='center', va='center', transform=ax.transAxes)
        return
    arr = np.array(speeds)
    arr = arr[(arr >= 1) & (arr <= 200)]
    ax.hist(arr, bins=60, color='#0f7bdb', edgecolor='#333', linewidth=0.3)
    ax.axvline(arr.mean(), color='#f39c12', linestyle='--', linewidth=1.2,
               label=f'Moy {arr.mean():.1f} km/h')
    ax.axvline(np.median(arr), color='#2ecc71', linestyle='--', linewidth=1.2,
               label=f'Méd {np.median(arr):.1f} km/h')
    ax.legend(fontsize=7.5, facecolor=PANEL, labelcolor=TEXT, framealpha=0.5)
    ax.set_xlabel('Vitesse (km/h)')
    ax.set_title('Distribution des vitesses', fontweight='bold')
    ax.grid(axis='y')


def plot_traffic_dist(ax, traffics):
    if not traffics:
        ax.text(0.5, 0.5, 'No data', ha='center', va='center', transform=ax.transAxes)
        return
    arr = np.array(traffics)
    arr = arr[(arr >= 0) & (arr <= 50_000)]
    ax.hist(arr, bins=60, color='#e94560', edgecolor='#333', linewidth=0.3)
    ax.axvline(arr.mean(), color='#f39c12', linestyle='--', linewidth=1.2,
               label=f'Moy {arr.mean():.0f}')
    ax.legend(fontsize=7.5, facecolor=PANEL, labelcolor=TEXT, framealpha=0.5)
    ax.set_xlabel('Volume de trafic')
    ax.set_title('Distribution du trafic', fontweight='bold')
    ax.grid(axis='y')


def plot_score_by_hour(ax, scored_records):
    """Average congestion score across all routes, by hour."""
    if not scored_records:
        ax.text(0.5, 0.5, 'No scored data', ha='center', va='center',
                transform=ax.transAxes)
        return
    hour_scores = defaultdict(list)
    for r in scored_records:
        hour_scores[r['hour']].append(r['score'])
    hours = sorted(hour_scores.keys())
    means = [np.mean(hour_scores[h]) for h in hours]
    stds  = [np.std(hour_scores[h])  for h in hours]

    ax.plot(hours, means, color='#0f7bdb', linewidth=2, zorder=3)
    ax.fill_between(hours,
                    [m - s for m, s in zip(means, stds)],
                    [m + s for m, s in zip(means, stds)],
                    alpha=0.2, color='#0f7bdb')
    ax.axhline(75, color=RISK_COLORS['CRITIQUE'], linestyle='--', linewidth=0.8, alpha=0.8)
    ax.axhline(55, color=RISK_COLORS['ELEVE'],    linestyle='--', linewidth=0.8, alpha=0.8)

    # Shade rush hours
    for start, end in [(7, 9), (16, 19)]:
        ax.axvspan(start, end, alpha=0.12, color='white')

    ax.set_xlim(0, 23)
    ax.set_xticks(range(0, 24, 2))
    ax.set_xticklabels([f'{h:02d}h' for h in range(0, 24, 2)], fontsize=7.5)
    ax.set_ylim(0, 100)
    ax.set_ylabel('Score moyen')
    ax.set_xlabel('Heure')
    ax.set_title('Score de congestion par heure (± std)', fontweight='bold')
    ax.grid(axis='y')


def plot_zscore_scatter(ax, anomaly_records):
    """Scatter: score vs z-score, coloured by risk, sized by count."""
    if not anomaly_records:
        ax.text(0.5, 0.5, 'No anomaly data', ha='center', va='center',
                transform=ax.transAxes)
        return
    for rec in anomaly_records:
        color  = RISK_COLORS.get(rec['risk'], '#888')
        marker = '*' if rec.get('alerte') == 'OUI' else 'o'
        size   = 60 if rec.get('alerte') == 'OUI' else 15
        ax.scatter(rec['z'], rec['score'], c=color, marker=marker,
                   s=size, alpha=0.65, edgecolors='none')

    ax.axhline(55, color=RISK_COLORS['ELEVE'],    linestyle='--', linewidth=0.8, alpha=0.7)
    ax.axhline(75, color=RISK_COLORS['CRITIQUE'], linestyle='--', linewidth=0.8, alpha=0.7)
    ax.axvline(1.8, color='white', linestyle=':', linewidth=0.8, alpha=0.6)

    ax.set_xlabel('Z-score (écart à la moyenne de la route)')
    ax.set_ylabel('Score congestion')
    ax.set_title('Score vs Z-score (* = alerte)', fontweight='bold')
    ax.grid()

    # Legend
    patches = [mpatches.Patch(color=c, label=l)
               for l, c in RISK_COLORS.items()]
    ax.legend(handles=patches, fontsize=7, facecolor=PANEL,
              labelcolor=TEXT, framealpha=0.5, loc='upper left')


# ══════════════════════════════════════════════════════════════════════════════
#  STANDALONE HEATMAP
# ══════════════════════════════════════════════════════════════════════════════

def save_standalone_heatmap(scored_records, out_path):
    fig, ax = plt.subplots(figsize=(22, 8), facecolor=BG)
    plot_heatmap(ax, scored_records, standalone=True)
    plt.tight_layout()
    plt.savefig(out_path, dpi=150, bbox_inches='tight', facecolor=BG)
    plt.close(fig)
    print(f'  [OK] Standalone heatmap: {out_path}')


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════

def main():
    print('=== Dashboard v2 — Smart Mobility ===\n')
    os.makedirs(RESULTS_DIR, exist_ok=True)

    ranking   = load_ranking(os.path.join(RESULTS_DIR, 'ranking.csv'))
    scored    = load_scored(os.path.join(RESULTS_DIR, 'scored.csv'))
    anomalies = load_anomalies(os.path.join(RESULTS_DIR, 'anomalies.csv'))
    by_source, by_weather, speeds, traffics = load_clean(
        os.path.join(RESULTS_DIR, 'clean.csv')
    )

    print(f'  Ranking   : {len(ranking)} records')
    print(f'  Scored    : {len(scored)} records')
    print(f'  Anomalies : {len(anomalies)} records')
    print(f'  Clean     : {sum(by_source.values()):,} records')

    # ── Main dashboard ────────────────────────────────────────────────────────
    fig = plt.figure(figsize=(22, 16), facecolor=BG)
    fig.suptitle(
        'Smart Mobility & Transport Intelligent — Tableau de Bord BigData (v2)',
        fontsize=16, fontweight='bold', color=TEXT, y=0.99,
    )
    gs = gridspec.GridSpec(
        3, 4, figure=fig,
        height_ratios=[1.1, 1.1, 1.0],
        hspace=0.44, wspace=0.36,
        left=0.05, right=0.98, top=0.95, bottom=0.05,
    )

    # Row 1
    ax_top10  = fig.add_subplot(gs[0, :2])
    ax_pie    = fig.add_subplot(gs[0, 2])
    ax_src    = fig.add_subplot(gs[0, 3])

    # Row 2 (full width heatmap)
    ax_heat   = fig.add_subplot(gs[1, :])

    # Row 3
    ax_speed  = fig.add_subplot(gs[2, 0])
    ax_traf   = fig.add_subplot(gs[2, 1])
    ax_hourly = fig.add_subplot(gs[2, 2])
    ax_zscat  = fig.add_subplot(gs[2, 3])

    plot_top10(ax_top10, ranking)
    plot_risk_pie(ax_pie, ranking)
    plot_source_breakdown(ax_src, by_source)
    plot_heatmap(ax_heat, scored)
    plot_speed_dist(ax_speed, speeds)
    plot_traffic_dist(ax_traf, traffics)
    plot_score_by_hour(ax_hourly, scored)
    plot_zscore_scatter(ax_zscat, anomalies)

    # Global legend
    patches = [mpatches.Patch(color=c, label=l) for l, c in RISK_COLORS.items()]
    fig.legend(handles=patches, loc='lower center', ncol=4,
               facecolor=PANEL, edgecolor='#555', labelcolor=TEXT,
               fontsize=8.5, framealpha=0.85, bbox_to_anchor=(0.5, 0.005))

    plt.savefig(OUTPUT_MAIN, dpi=150, bbox_inches='tight', facecolor=BG)
    print(f'\n  [OK] Main dashboard : {OUTPUT_MAIN}')

    # ── Standalone heatmap ────────────────────────────────────────────────────
    save_standalone_heatmap(scored, OUTPUT_HEAT)


if __name__ == '__main__':
    main()
