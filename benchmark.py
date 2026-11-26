"""Fair-baseline benchmark for the closed loop: does TabPFN still win once the classical controller gets the same information?

    set -a; . ./.env; set +a; TABPFN_NO_BROWSER=1 MUJOCO_GL=egl .venv/bin/python benchmark.py            # 5 seeds x 12 loads
    ... --seeds 7 --moves 4    # quick smoke test

Same world as mujoco_closed_loop.py (150 commissioning moves on short slings, then new loads on long hidden slings),
repeated over several seeds. Every strategy sees the same loads. Strategies (all full speed unless noted):
  industry       ZV shaper tuned for the operator-entered 0.5 m sling (the original baseline)
  slow           40% speed, same shaper
  zvd_entered    robust ZVD shaper, entered 0.5 m sling
  zv_measured    adaptive: ZV tuned to the measured lift-off sway period (the same signal TabPFN gets)
  zvd_measured   adaptive + robust: ZVD tuned to the measured period
  tabpfn         TabPFN picks speed and one of 4 fixed shaper tunings (the original method)
  tabpfn_meas    physics-informed: TabPFN may also pick the shaper tuned to the measured period
  trees, trees_meas   the same two deciders with gradient-boosted trees instead of TabPFN (licence-free check)
Output: results/benchmark.json (per seed and mean with 95% interval)
"""
import argparse
import json
import math
import os
import time

import numpy as np

import mujoco_closed_loop as cl

FIXED = {
    'industry': lambda j: (1.0, cl.ENTERED, 'zv'),
    'slow': lambda j: (0.4, cl.ENTERED, 'zv'),
    'zvd_entered': lambda j: (1.0, cl.ENTERED, 'zvd'),
    'zv_measured': lambda j: (1.0, cl.measured_tune(j['c'], j['meas']), 'zv'),
    'zvd_measured': lambda j: (1.0, cl.measured_tune(j['c'], j['meas']), 'zvd'),
}
DECIDERS = {'tabpfn': ('tabpfn', False), 'tabpfn_meas': ('tabpfn', True), 'trees': ('trees', False), 'trees_meas': ('trees', True)}
T95 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26}   # Student t, two-sided 95%, by dof


def stats(lane):
    tot = sum(r['cycle_s'] for r in lane)
    return dict(total_s=round(tot, 1), moves_per_hour=round(3600 * len(lane) / tot, 1), hits=int(sum(r['hit'] for r in lane)),
                mean_settle_s=round(float(np.mean([r['settle_s'] for r in lane])), 2), max_amp_m=round(max(r['amp'] for r in lane), 3))


def mean_ci(xs):
    xs = np.asarray(xs, float); m = float(xs.mean())
    h = T95.get(len(xs) - 1, 1.96) * float(xs.std(ddof=1)) / math.sqrt(len(xs)) if len(xs) > 1 else float('nan')
    return dict(mean=round(m, 1), ci95=round(h, 1))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--seeds', default='7,11,23,42,99'); ap.add_argument('--moves', type=int, default=12)
    a = ap.parse_args(); seeds = [int(s) for s in a.seeds.split(',')]
    per_seed, t0 = {}, time.time()
    for seed in seeds:
        fleet, jobs = cl.make_world(seed, a.moves); res = {}
        for name, pick in FIXED.items():
            res[name] = stats([cl.simulate_move(j['c'], f, t, kind=k) for j in jobs for f, t, k in [pick(j)]])
        for name, (model, wm) in DECIDERS.items():
            res[name] = stats(cl.run_decider(fleet, jobs, model, wm, quiet=True))
        per_seed[seed] = res
        print(f'seed {seed} ({time.time() - t0:.0f} s): ' + '  '.join(f'{n} {r["total_s"]:.0f}s/{r["hits"]}hit' for n, r in res.items()), flush=True)
    names = list(per_seed[seeds[0]])
    summary = {n: dict(total_s=mean_ci([per_seed[s][n]['total_s'] for s in seeds]), moves_per_hour=mean_ci([per_seed[s][n]['moves_per_hour'] for s in seeds]),
                       hits=int(sum(per_seed[s][n]['hits'] for s in seeds)), max_amp_m=max(per_seed[s][n]['max_amp_m'] for s in seeds)) for n in names}
    # paired per-seed gap to the best classical baseline that saw the same information (adaptive shapers)
    paired = {}
    for n in DECIDERS:
        for b in ('zv_measured', 'zvd_measured'):
            paired[f'{n}_vs_{b}_pct'] = mean_ci([100 * (per_seed[s][n]['total_s'] / per_seed[s][b]['total_s'] - 1) for s in seeds])
    out = dict(seeds=seeds, moves_per_seed=a.moves, clearance_m=cl.mc.CLEAR, entered_sling_m=cl.ENTERED, hit_penalty_s=cl.HIT_PENALTY,
               summary=summary, paired_time_change=paired, per_seed=per_seed)
    json.dump(out, open(os.path.join(cl.OUT, 'benchmark.json'), 'w'), indent=1)
    w = max(map(len, names))
    print(f'\n{"strategy":{w}s}  total time (s, mean ± 95%)   moves/h          hits  max swing')
    for n in names:
        s = summary[n]; print(f'{n:{w}s}  {s["total_s"]["mean"]:7.1f} ± {s["total_s"]["ci95"]:5.1f}          {s["moves_per_hour"]["mean"]:6.1f} ± {s["moves_per_hour"]["ci95"]:4.1f}   {s["hits"]:3d}   {s["max_amp_m"]:.2f} m')
    print('\npaired time change vs adaptive shapers (negative = faster):'); [print(f'  {k}: {v["mean"]:+.1f}% ± {v["ci95"]:.1f}') for k, v in paired.items()]


if __name__ == '__main__':
    main()
