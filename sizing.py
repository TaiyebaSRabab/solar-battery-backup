"""Find the minimum nameplate for each distinct realized outage at 90% opening SOC."""
from itertools import product
import numpy as np
import planner as m

def trial(s):
    pv, _, load, _ = m.profiles(s)
    a, b = s.start, s.start + s.duration
    # Track energy missing from a full battery. Excess beyond full is spilled.
    deficit = peak = 0.
    for net in load[a:b] - pv[a:b]:
        if net > m.CHARGE_LIMIT_KW:
            raise ValueError("Discharge power limit exceeded")
        deficit = max(0., deficit + (net/m.EFF_DISCHARGE if net >= 0 else
                                     max(net, -m.CHARGE_LIMIT_KW)*m.EFF_CHARGE))
        peak = max(deficit, peak)
    required = peak/(m.SOC_MAX-m.SOC_MIN)
    # Cross-check the analytical threshold with the original hourly dispatcher.
    z = np.zeros(m.HOURS)
    def passes(size):
        solar, critical = z.copy(), z.copy()
        solar[:s.duration], critical[:s.duration] = pv[a:b], load[a:b]
        t = m.simulate(size,'self_use',solar,critical,z,z,z,z,m.SOC_MAX)
        return int(t[:,m.FIELDS.index('unmet_essential_kWh')].max() <= 1e-7)
    assert passes(required) and not passes(required-.001)
    flags = {f'pass_{c}kWh':passes(c) for c in m.CAPACITIES}
    for c in m.CAPACITIES:
        assert flags[f'pass_{c}kWh'] == (required <= c)
    return dict(weather=s.weather,sample=s.sample,start_hour=a%24,duration_h=s.duration,
                min_nameplate_kWh=required,**flags)

if __name__ == '__main__':
    rows = [trial(m.Scenario(w,'neutral',i,a,d)) for w,i,a,d in
            product(m.WEATHER,range(5),(39,40,41),(18,24,30))]
    m.write_csv('sizing_bounds.csv',rows)
    print(max(rows,key=lambda r:r['min_nameplate_kWh']))
    for d in [18,24,30,None]:
        subset = [r for r in rows if not d or r['duration_h']==d]
        print(d,[sum(r[f'pass_{c}kWh'] for r in subset) for c in m.CAPACITIES],
              max(r['min_nameplate_kWh'] for r in subset))
