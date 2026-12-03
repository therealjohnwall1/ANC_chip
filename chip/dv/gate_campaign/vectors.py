#!/usr/bin/env python3
"""Generate pin-only read/write contracts, including the existing 8192 vectors."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("gate_reference", ROOT / "chip/dv/campaign/reference.py")
ref = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = ref
spec.loader.exec_module(ref)


class Commands:
    def __init__(self):
        self.lines = []
        self.samples = self.y_checks = self.weight_checks = 0

    def emit(self, op, address=0, data=0, expected=0):
        self.lines.append(f"{op} {address:x} {data:x} {expected & 65535:04x}")

    def write(self, address, data):
        self.emit(0, address, data & 65535)

    def read(self, address, expected):
        self.emit(1, address, 0, expected)

    def status(self, mask, expected):
        self.emit(2, 1, mask, expected)

    def weights(self, weights):
        for k, value in enumerate(weights):
            self.write(0x20, k)
            self.read(0x21, value)
            self.weight_checks += 1

    def y(self, expected):
        for word in range(4):
            self.read(4 + word, expected >> (16 * word))
        self.y_checks += 1

    def reset(self, taps, ena=False):
        self.emit(4 if ena else 3)
        self.read(1, 0)
        # Early error must not begin an update with uninitialized history.
        self.write(3, 4095)
        self.read(1, 0)
        self.weights([0] * taps)

    def load(self, shat):
        self.write(0x10, 0)
        for coefficient in shat:
            self.write(0x11, coefficient)
        self.read(0x11, shat[0])  # auto-increment wraps at N, not 2**ceil(log2N)
        for k, coefficient in enumerate(shat):
            self.write(0x10, k)
            self.read(0x11, coefficient)
        for invalid in (len(shat), 127, 0x8000, 0xffff):
            self.write(0x10, invalid)
            self.write(0x11, 0xdead)
            self.read(0x11, 0)
            self.write(0x20, invalid)
            self.read(0x21, 0)
        # Prove invalid writes did not alias any actual coefficient.
        for k, coefficient in enumerate(shat):
            self.write(0x10, k)
            self.read(0x11, coefficient)
        self.write(0x10, len(shat) - 1)
        self.write(0x11, shat[-1])
        self.read(0x11, shat[0])

    def prime(self, codes, model):
        for index, code in enumerate(codes):
            self.write(0, 16)
            self.write(2, code)
            self.status(0x29, 9)
            # A completed y_n_ready|x_f_ready poll proves S_ROUND completed,
            # so the level x_f_valid is already 1 on every following read.
            self.read(1, 0x0d)
            step = model.step(code, 2048)
            self.y(step.y_acc)

    def sample(self, code, error, model, check_weights=False):
        step = model.step(code, error)
        self.write(0, 16)
        self.write(2, code)
        self.status(0x2d, 0x0d)
        self.y(step.y_acc)
        self.write(3, error)
        self.status(0x2f, 0x0f)
        # The arithmetic mu flag is a real readback, not an ignored debug pin.
        self.read(1, 0x0f | (int(step.mu_saturated) << 4))
        if check_weights:
            self.weights(step.weights)
        self.samples += 1


def seeded(taps, seed, quick=False):
    rng = random.Random(seed)
    c = Commands()
    epoch_summaries = []
    for epoch in range(2):
        c.reset(taps, ena=bool(epoch))
        # First load deliberately bit-rich values to catch SPI bit order/LSB
        # errors before replacing them with the arithmetic fixture.
        patterns = [0x0001, 0x8000, 0xffff, 0xaaaa, 0x5555, 0x8001, 0x7fff]
        c.load([patterns[k % len(patterns)] for k in range(taps)])
        shat = [rng.randrange(-512, 513) for _ in range(taps)]
        shat[0], shat[1], shat[-1] = 16385, -4097, -37
        c.load(shat)
        model = ref.Reference(shat)
        prime = ref.prime_stimulus(taps, seed + epoch)
        c.prime(prime, model)
        count = 8 if quick else 2 * (1 << taps.bit_length()) + 17
        clips = 0
        nonzero = 0
        for n in range(count):
            # Seeded noise, silence, rails, impulses, and amplitude changes;
            # old-weight output/window alignment crosses raw history wraps.
            if n < 8:
                x = (0, 4095, 2048, 2049, 2047, 1, 4094, 2048)[n]
            elif n % 43 < 7:
                x = 2048
            elif n % 31 == 0:
                x = 4095 if n % 2 else 0
            else:
                amplitude = 511 if n < count // 2 else 1535
                x = 2048 + rng.randrange(-amplitude, amplitude + 1)
            error = rng.choice((0, 4095, 2048, 2049, 2047)) if n % 7 == 0 else rng.randrange(512, 3584)
            c.sample(x, error, model, check_weights=(n % taps == 0 or n == count - 1))
            nonzero += int(any(model.weights))
            clips += sum(abs(w) >= 32767 for w in model.weights)
        # Start another real sample, then assert the next epoch's reset while
        # a live SPI frame is not needed. Idle/nonzero-state reset is explicit;
        # this does NOT claim an in-flight divider reset test.
        epoch_summaries.append(dict(epoch=epoch, samples=count, nonzero_weight_steps=nonzero,
                                    saturated_weight_observations=clips))
        c.emit(6, data=epoch)
    c.emit(7)
    return c, dict(kind="seeded-pin-contract", seed=seed, epochs=epoch_summaries,
                   closed_loop=False, quick=quick)


def golden():
    def values(name):
        return [int(v, 16) for v in (ROOT / "chip/dv" / name).read_text().split()]
    x, e, y, w, shat = [values(f"anc_{name}.mem") for name in ("x", "e", "y", "w", "shat")]
    assert len(e) == len(y) == 8192 and len(w) == len(shat) == 32 and len(x) == 8224
    c = Commands()
    c.reset(32)
    c.load(shat)
    model = ref.Reference(shat)
    c.prime(x[:32], model)
    for n, (code, error, expected) in enumerate(zip(x[32:], e, y)):
        # Existing golden output, not regenerated expected data, is the final
        # contract. Cross-checking the independent model catches vector misuse.
        step = model.step(code, error)
        assert step.y_acc & ((1 << 64) - 1) == expected, n
        c.write(0, 16)
        c.write(2, code)
        c.status(0x2d, 0x0d)
        c.y(expected)
        c.write(3, error)
        c.status(0x2f, 0x0f)
        c.samples += 1
        if n % 512 == 511:
            c.emit(6, data=n + 1)
    assert [v & 65535 for v in model.weights] == w
    c.weights(w)
    c.emit(7)
    return c, dict(kind="existing-golden-8192", closed_loop=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--taps", type=int, choices=ref.TAPS, default=32)
    parser.add_argument("--seed", type=int, default=0xA6C2026)
    parser.add_argument("--golden", action="store_true")
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    c, summary = golden() if args.golden else seeded(args.taps, args.seed, args.quick)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(c.lines) + "\n")
    summary.update(taps=32 if args.golden else args.taps, samples=c.samples,
                   accumulator_checks=c.y_checks, coefficient_checks=c.weight_checks,
                   command_lines=len(c.lines),
                   command_sha256=hashlib.sha256(args.out.read_bytes()).hexdigest())
    args.out.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
