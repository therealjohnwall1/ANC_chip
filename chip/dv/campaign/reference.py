"""Independent integer-only model of the fixed ANC arithmetic and test plant.

No dependency on golden/, NumPy, or fxpmath. All numbers are raw signed integers;
the implementation uses chronological lists, not the RTL ring-buffer indexing.
"""

from dataclasses import dataclass
import math
import random

CLOCK_HZ = 25_000_000
RATES = (16_000, 20_000, 25_000, 30_000, 35_000, 40_000, 45_000, 50_000)
TAPS = (32, 40, 50, 60, 70, 80, 90, 100)
SCENARIOS = ("tones", "broadband", "silence", "impulses", "amplitude", "fullscale", "rounding", "reset")


def signed64(value):
    return (value + (1 << 63)) % (1 << 64) - (1 << 63)


def round_even(value, shift):
    """Exact signed round-to-nearest, ties-to-even; no float intermediates."""
    q, r = divmod(value, 1 << shift)
    half = 1 << (shift - 1)
    return q + int(r > half or (r == half and q & 1))


def sat16(value):
    return min(32767, max(-32768, value))


def code_to_q15(code):
    if not 0 <= code <= 4095:
        raise ValueError("ADC code must be 12-bit offset binary")
    return (code - 2048) * 16


def adc_encode(q15):
    """Analog Q15 -> Q1.11 ADC, reporting clipping *after* rounding."""
    raw = round_even(q15, 4)
    clipped = not -2048 <= raw <= 2047
    return min(2047, max(-2048, raw)) + 2048, clipped


def period_cycles(index, rate):
    """Consecutive floor(n*clock/rate) deadlines; no cumulative truncation."""
    return (index + 1) * CLOCK_HZ // rate - index * CLOCK_HZ // rate


def secondary(taps, boundary=False):
    result = [0] * taps
    result[:3] = [32767, 32767, 32767] if boundary else [16384, 4096, -2048]
    # Nonzero far-end coefficient exercises the entire configured S_hat window.
    result[-1] = 16384 if boundary else 32
    return result


def primary(boundary=False):
    return [0, 32767, 32767, 32767] if boundary else [0, 16384, 8192, -4096]


def scenario_secondary(taps, scenario):
    if scenario == "rounding":
        return [2048] + [0] * (taps - 1)
    return secondary(taps, scenario == "fullscale")


def prime_stimulus(taps, seed, policy="masked-mixed"):
    if policy == "flush-zero":
        return [2048] * (2 * taps + 1)
    # Mixed signs and low-level offsets expose stale/uninitialized histories,
    # while keeping the *physical* P/S startup bounded even in boundary tests.
    rng = random.Random(seed ^ 0x5072494D)
    return [2048 + rng.choice((-193, -65, -1, 1, 47, 129)) for _ in range(taps)]


def stimulus(scenario, count, rate, seed, taps):
    """Deterministic ADC codes. The generated file is the definitive stimulus."""
    if scenario not in SCENARIOS:
        raise ValueError(scenario)
    rng = random.Random(seed)
    result = []
    for n in range(count):
        if scenario == "silence":
            q = 0
        elif scenario == "rounding":
            # With S_hat[0]=2048 these hit +/-0.5, +/-1.5, +/-2.5
            # exactly at the Q2.14 rounding point, on real RTL samples.
            q = (1, 3, -1, -3, 5, -5, 0)[n % 7]
        elif scenario in ("broadband", "reset"):
            q = rng.randrange(-768, 769)
        elif scenario == "impulses":
            q = (2047 if (n // (taps + 7)) % 2 == 0 else -2048) if n % (taps + 7) == 0 else 0
        elif scenario == "fullscale":
            # Plateaus provoke Q2.14 saturation; transitions cover every ADC rail.
            levels = (-2048, 2047, 0, -1, 1, -2047, 2046)
            q = levels[(n // (2 * taps + 1)) % len(levels)]
            if n % 17 == 0:
                q = levels[(n // 17) % len(levels)]
        else:
            value = 0.28 * math.sin(2 * math.pi * 300 * n / rate)
            value += 0.17 * math.sin(2 * math.pi * 1100 * n / rate)
            if scenario == "amplitude":
                value *= (0.125, 1.0, 0.0, 0.5)[min(3, n * 4 // count)]
            q = round(value * 2048)
        result.append(min(2047, max(-2048, q)) + 2048)
    return result


@dataclass
class Step:
    y_acc: int
    xf: int
    mu: int
    mu_saturated: bool
    weights: list
    xf_clipped: bool
    weight_clips: int


class Reference:
    def __init__(self, shat):
        self.shat = list(shat)
        self.taps = len(shat)
        self.weights = [0] * self.taps
        self.x_previous = [0] * self.taps
        self.xf_previous = [0] * self.taps

    def step(self, x_code, e_code):
        x, e = code_to_q15(x_code), code_to_q15(e_code)
        # Both W and the update read OLD histories; S_hat includes current x.
        y = signed64(sum(w * v for w, v in zip(self.weights, self.x_previous)))
        x_window = [x] + self.x_previous[:-1]
        xf_raw = round_even(signed64(sum(s * v for s, v in zip(self.shat, x_window))), 16)
        xf = sat16(xf_raw)
        energy = signed64(sum(v * v * 4 for v in self.xf_previous))
        denominator = energy + (84 << 7)
        quotient, remainder = divmod(3277 << 32, denominator)
        quotient += int(2 * remainder >= denominator)  # Divider ties round up.
        mu = min((1 << 31) - 1, quotient)
        new_weights, clips = [], 0
        for w, v in zip(self.weights, self.xf_previous):
            raw = round_even(signed64((w << 31) + mu * e * v), 31)
            clips += int(raw != sat16(raw))
            new_weights.append(sat16(raw))
        self.weights = new_weights
        self.x_previous = [x] + self.x_previous[:-1]
        self.xf_previous = [xf] + self.xf_previous[:-1]
        return Step(y, xf, mu, mu != quotient, new_weights[:], xf != xf_raw, clips)


class Plant:
    """P(x) - S(DAC(y)); DAC Q1.15 and ADC Q1.11 round and saturate explicitly."""

    def __init__(self, shat, boundary=False):
        self.p = primary(boundary)
        self.s = list(shat)
        self.x = [0] * len(self.p)
        self.y = [0] * len(self.s)

    def step(self, x_code, y_acc):
        dac_raw = round_even(y_acc, 15)
        dac = sat16(dac_raw)
        self.x = [code_to_q15(x_code)] + self.x[:-1]
        self.y = [dac] + self.y[:-1]
        d = round_even(sum(a * b for a, b in zip(self.p, self.x)), 15)
        ys = round_even(sum(a * b for a, b in zip(self.s, self.y)), 15)
        residual = d - ys
        e_code, clipped = adc_encode(residual)
        return dict(e_code=e_code, d_q15=d, e_q15=residual, y_q15=dac,
                    dac_clipped=int(dac_raw != dac), adc_clipped=int(clipped))
