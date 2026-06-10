#!/usr/bin/env python3
"""
JOB 5 — CLASSEMENT DES ZONES CRITIQUES : Reducer (v2)
=======================================================
Receives routes sorted by descending score.
Outputs TOP 20 formatted report + machine-readable CSV block.

New in v2:
  - Includes z-score and std in output
  - Separate sections for CRITIQUE / ELEVE / MODERE
  - CSV section clearly delimited for dashboard parsing
"""
import sys

TOP_N = 20
rank  = 0
all_records = []

# Collect all records first to allow grouping by risk level
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    parts = line.split('\t')
    if len(parts) != 2:
        continue
    _sort_key, value = parts
    try:
        vp     = value.split(',')
        kp     = vp[0].split('|')
        route  = kp[0]
        heure  = kp[1] if len(kp) > 1 else '?'
        jour   = kp[2] if len(kp) > 2 else '?'
        mois   = kp[3] if len(kp) > 3 else '?'
        score  = float(vp[1])
        risk   = vp[2]
        alerte = vp[3]
        mean   = vp[4]
        std    = vp[5]
        z      = vp[6]
        dev    = vp[7] if len(vp) > 7 else '?'
        p90    = vp[8] if len(vp) > 8 else '?'
        all_records.append((score, route, heure, jour, mois,
                            risk, alerte, mean, std, z, dev, p90))
    except (ValueError, IndexError):
        continue

# Sort descending (mapper already sorted, but reducer may receive multiple parts)
all_records.sort(key=lambda x: -x[0])
top = all_records[:TOP_N]

SEP  = '=' * 92
SEP2 = '-' * 92

print(SEP)
print(f"{'SMART MOBILITY — CLASSEMENT FINAL DES ZONES CONGESTIONNEES':^92}")
print(SEP)
print(
    f"{'#':<4} {'ROUTE':<36} {'H':^5} {'JOUR':<10} {'SCORE':>6} "
    f"{'RISQUE':<10} {'ALERTE':<7} {'MEAN':>6} {'Z':>5} {'DEVIATION':>10}"
)
print(SEP2)

for i, (score, route, h, jour, mois, risk, alerte, mean, std, z, dev, p90) in enumerate(top):
    rank = i + 1
    flag = '[!!]' if alerte == 'OUI' else '    '
    route_s = route[:35]
    try:
        mean_f = float(mean)
        z_f    = float(z)
        print(
            f"#{rank:<3} {route_s:<36} {h:^5} {jour:<10} {score:>6.1f} "
            f"{risk:<10} {flag} {alerte:<3} {mean_f:>6.1f} {z_f:>5.2f} {dev:>10}"
        )
    except (ValueError, TypeError):
        print(f"#{rank:<3} {route_s:<36} {h:^5} {jour:<10} {score:>6.1f} {risk:<10}")

print(SEP)

# Risk-level summary
risk_counts = {}
for rec in top:
    r = rec[5]
    risk_counts[r] = risk_counts.get(r, 0) + 1
alert_count = sum(1 for rec in top if rec[6] == 'OUI')

print(f"\n  Breakdown (TOP {TOP_N}):")
for r, c in sorted(risk_counts.items()):
    print(f"    {r:<12} : {c} slots")
print(f"  Alertes actives : {alert_count}")
print()

# Machine-readable CSV block (parsed by dashboard)
print('--- CSV_START ---')
print('rang,route,heure,jour,mois,score,risque,alerte,mean,std,z_score,deviation,p90')
for i, (score, route, h, jour, mois, risk, alerte, mean, std, z, dev, p90) in enumerate(top):
    print(f'{i+1},{route},{h},{jour},{mois},{score:.2f},{risk},{alerte},{mean},{std},{z},{dev},{p90}')
print('--- CSV_END ---')
