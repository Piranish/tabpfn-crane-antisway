"""Safety guard under a faulty sway-period sensor: does the forecast catch unsafe set-downs?

    set -a; . ./.env; set +a; TABPFN_NO_BROWSER=1 MUJOCO_GL=egl .venv/bin/python fault_guard.py

Proposed system: the adaptive ZV shaper is tuned from the measured lift-off sway period, and a forecast guards the
set-down. Here the period sensor is healthy, reads 20% low or reads 25% high, on the same 12 seed-7 loads (36 moves).
After arrival the final lowering takes 1 s; a touchdown is safe if the load is within +-5 cm of the bay centre and
moves less than 5 cm/s sideways. When may lowering start?
  arrive  : on arrival (trusts the shaper; no guard)
  rule    : today's rule, once |offset| < 5 cm has held for 1 s (a measurement, no forecast)
  physics : guard = single-pendulum forecast of offset(t+1 s) inside +-5 cm; pendulum from the (faulty) measured period
  tabpfn  : guard = TabPFN's whole 90% range for offset(t+1 s) inside +-5 cm; reads the motion, not the period sensor
  *_1s    : the same guards, but the forecast must pass for 1 s in a row before lowering may start
A guard that never opens within the recorded window counts as "held" (no touchdown, operator takes over).
TabPFN context: results/live_fleet_rows.json (same features as live_crane.py). Output: results/fault_guard.json
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mujoco_crane as mc
import mujoco
import mujoco_closed_loop as cl
from live_crane import Mover, features, physics_pred, FEAT

OUT = os.path.join(mc.HERE, 'results')
TOL, VMAX_TD, LOWER_N, EXTRA = 0.05, 0.05, 10, 4.0       # m, m/s, lowering in 0.1-s samples, s recorded after the rule fires
FAULTS = {'healthy': 1.0, 'reads 20% low': 0.8, 'reads 25% high': 1.25}
WHO = ('arrive', 'rule', 'physics', 'tabpfn', 'physics_1s', 'tabpfn_1s')
HOLD_N = 10                                              # *_1s guards: the forecast must pass for 1 s in a row


def main():
    from tabpfn import TabPFNRegressor
    fleet = json.load(open(os.path.join(OUT, 'live_fleet_rows.json')))
    model = TabPFNRegressor(n_estimators=1, fit_mode='fit_with_cache').fit(np.array([[r['f'][k] for k in FEAT] for r in fleet]), np.array([r['y'] for r in fleet]))
    _, jobs = cl.make_world(7, 12)
    moves = []
    for fault, factor in FAULTS.items():
        for n, j in enumerate(jobs):
            c, meas = j['c'], j['meas'] * factor
            mv = cl.simulate_move(c, 1.0, cl.measured_tune(c, meas), record=True, extra=EXTRA)
            m, d = mc.make(c); tid = m.body('trolley').id; trace = []
            for q in mv['frames']:                                             # 10 Hz from the start of the move
                d.qpos[:] = q; mujoco.mj_forward(m, d); trace.append((d.xpos[tid][0], d.site_xpos[0][0] - d.xpos[tid][0]))
            k0 = int(math.ceil(mv['move_s'] / 0.1)); last = len(trace) - LOWER_N - 2
            kr = min(int(round((mv['move_s'] + mv['settle_s']) / 0.1)), last)
            hist = [(i * 0.1, x, o) for i, (x, o) in enumerate(trace)]; mover = Mover(trace[-1][0])
            ks = list(range(k0, last + 1))
            F = [features(hist[k - 39:k + 1], mover, k * 0.1, c, 1) for k in ks]
            lo, hi = (np.asarray(v) for v in model.predict(np.array([[f[x] for x in FEAT] for f in F]), output_type='quantiles', quantiles=[0.05, 0.95]))
            Lp = mc.G * (meas / (2 * math.pi)) ** 2                            # the pendulum the faulty sensor implies
            ph = [physics_pred(f, mover, k * 0.1, c['L1'], Lp) for f, k in zip(F, ks)]
            gate = {'physics': [abs(p) < TOL for p in ph], 'tabpfn': [bool(a > -TOL and b < TOL) for a, b in zip(lo, hi)]}
            first = lambda g, h: next((k for n_, k in enumerate(ks) if n_ + 1 >= h and all(g[n_ - h + 1:n_ + 1])), None)
            start = {'arrive': k0, 'rule': kr, **{w: first(g, 1) for w, g in gate.items()}, **{w + '_1s': first(g, HOLD_N) for w, g in gate.items()}}
            row = dict(fault=fault, load=n + 1, sling_m=round(c['L2'], 2), max_swing_m=round(mv['amp'], 3))
            for w in WHO:
                k = start[w]
                if k is None:
                    row[w] = dict(held=True, wait_s=round((last - k0) * 0.1, 1)); continue
                i = k + LOWER_N; off, spd = abs(trace[i][1]), abs(trace[i + 1][1] - trace[i - 1][1]) / 0.2
                row[w] = dict(held=False, wait_s=round((k - k0) * 0.1, 1), offset_cm=round(off * 100, 1), speed_cm_s=round(spd * 100, 1), safe=bool(off < TOL and spd < VMAX_TD))
            moves.append(row)
            print(f"{fault:15s} load {n + 1:2d} sling {c['L2']:.1f} m swing {mv['amp']:.2f} m  " + '  '.join(
                f"{w}:{'held' if row[w]['held'] else ('ok' if row[w]['safe'] else 'UNSAFE')}/{row[w]['wait_s']}s" for w in WHO), flush=True)
    summ = {f: {w: dict(unsafe=sum(1 for r in moves if r['fault'] == f and not r[w]['held'] and not r[w]['safe']),
                        held=sum(1 for r in moves if r['fault'] == f and r[w]['held']),
                        mean_wait_s=round(float(np.mean([r[w]['wait_s'] for r in moves if r['fault'] == f])), 1)) for w in WHO} for f in FAULTS}
    assert len(moves) == 3 * len(jobs) and all(r[w]['wait_s'] >= 0 for r in moves for w in WHO)   # self-check
    json.dump(dict(tol_m=TOL, max_touchdown_speed_m_s=VMAX_TD, lower_s=LOWER_N / 10, faults=FAULTS, summary=summ, moves=moves),
              open(os.path.join(OUT, 'fault_guard.json'), 'w'), indent=1)
    print('\nunsafe touchdowns / held / mean wait after arrival (12 loads each)')
    for f in FAULTS: print(f'{f:15s} ' + '  '.join(f"{w}: {summ[f][w]['unsafe']} unsafe, {summ[f][w]['held']} held, {summ[f][w]['mean_wait_s']} s" for w in WHO))


if __name__ == '__main__':
    main()
