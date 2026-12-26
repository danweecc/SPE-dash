"""Optional envelope and ADC model for the virtual PD1/PR1 pair only."""
from math import exp, sqrt, isfinite
from functools import lru_cache
from random import Random


PROFILES = {"quiet":(0,1,0),"nominal":(.55,1,.015),"stress":(1.25,10,.05)}


@lru_cache(maxsize=1)
def _noise():
    # Fixed white noise for deterministic replay, independent of local RNG settings.
    rng = Random(701)
    return tuple(rng.gauss(0,1) for _ in range(262144))


class Detector:
    def __init__(self, seed=1, sigma=.55, scale=1.0, ripple=.015):
        if not all(map(isfinite,(sigma,scale,ripple))) or sigma<0 or scale<=0 or not 0<=ripple<1:
            raise ValueError("Invalid virtual detector parameters")
        self.index = (int(seed)*7919) & 262143
        self.sigma, self.scale, self.ripple = sigma, scale, ripple
        self.f = self.r = self.modulation = 0.

    def sample(self, watts, gamma, dt_ms):
        noise = _noise()
        i = self.index
        self.index = (i+3)&262143
        # Correlated source-amplitude fluctuation with a 6 ms correlation time.
        a = exp(-dt_ms/6)
        self.modulation = a*self.modulation + sqrt(1-a*a)*noise[i]
        target = max(0.,50*sqrt(watts)*(1+self.ripple*self.modulation))
        reflected = target*gamma
        self.f += (target-self.f)*(1-exp(-dt_ms/(self.scale*(.151 if target>self.f else .486))))
        self.r += (reflected-self.r)*(1-exp(-dt_ms/(self.scale*(.069 if reflected>self.r else .312))))
        return (min(1023,max(0,round(self.f+self.sigma*noise[(i+1)&262143]))),
                min(1023,max(0,round(self.r+self.sigma*noise[(i+2)&262143]))))
