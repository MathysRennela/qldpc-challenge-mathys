"""
Generate the circuit-tier seed artifact for a rotated-surface-code board entry
(RFC 0001 Phase A, issue #505): full-distance memory circuits for both bases,
and the circuit JSON block with RIS-found witnesses.

The schedule is the standard geometric one: every plaquette couples its data
qubits in a fixed zigzag order read off the layout coordinates. Each check's
virtual plaquette center is found from the code's own X/Z parity coloring of
the dual grid (a weight-2 boundary check keeps the slots it would occupy in
its full virtual plaquette, which is what makes the layers conflict-free).
By default X and Z plaquettes are coupled in the same four CX layers, the
usual surface-code schedule: 6 layers per round, counting reset and
measurement. --sequential extracts the X checks and then the Z checks
instead, 12 layers per round. That one realizes the same d_circ, but every
data qubit idles for twice as many noisy layers and the logical error rate
is several times higher, so it is not a fair surface-code baseline.
The generator tries the 4x4 zigzag pattern pairs, keeps those whose quick RIS
bound realizes the full code distance in both bases, deep-checks the first,
and writes:

    circuits/<slug>/memory_{x,z}.stim   canonical-noise circuits
    codes/<slug>.json                   + circuit block (schema 0.2 or later)

An existing circuit block is replaced. Its measured rates (circuit.ler) go
with it, because they describe the circuit being replaced.

Usage: python research/circuit_seed.py codes/25-1-5.json [--rounds R] [--sequential]
"""

import argparse
import json
import os
import sys

import numpy as np
import stim

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "verify"))
import circuit_tools as ct
import circuit_verify as cv
from qldpc_verify import _matrix

# slot orders over plaquette offsets (dr, dc): NW, NE, SW, SE and friends
PATTERNS = {
    "z": [(-1, -1), (-1, 1), (1, -1), (1, 1)],
    "n": [(-1, -1), (1, -1), (-1, 1), (1, 1)],
}
PATTERNS.update({name + "_rev": offs[::-1] for name, offs in PATTERNS.items()})


def virtual_center(pts, parity):
    """Center of a check's (possibly virtual) full plaquette: for weight 4 the
    mean; for a weight-2 boundary pair the off-grid candidate whose dual-grid
    cell has the check type's parity ((floor r + floor c) % 2).
    """
    pts = [tuple(map(float, p)) for p in pts]
    if len(pts) == 4:
        return (sum(p[0] for p in pts) / 4, sum(p[1] for p in pts) / 4)
    (r1, c1), (r2, c2) = pts
    mid = ((r1 + r2) / 2, (c1 + c2) / 2)
    perp = (0.5, 0.0) if r1 == r2 else (0.0, 0.5)
    for s in (1, -1):
        cr, cc = mid[0] + s * perp[0], mid[1] + s * perp[1]
        if (int(np.floor(cr)) + int(np.floor(cc))) % 2 == parity:
            return (cr, cc)
    raise ValueError(f"no center with parity {parity} for {pts}")


def geometric_layers(checks, coords, pattern, parity):
    """The 4 CX layers of a zigzag schedule: check ci couples the qubit at
    plaquette offset PATTERNS[pattern][l] in layer l. Raises if any layer
    reuses a qubit or check (the schedule would not be parallel).
    """
    layers = [[] for _ in range(4)]
    for ci, sup in enumerate(checks):
        if not 2 <= len(sup) <= 4:
            raise ValueError(f"check {ci} has weight {len(sup)}: not a rotated-surface plaquette")
        cr, cc = virtual_center([coords[q] for q in sup], parity)
        for q in sup:
            off = (int(np.sign(coords[q][0] - cr)), int(np.sign(coords[q][1] - cc)))
            layers[PATTERNS[pattern].index(off)].append((ci, int(q)))
    for l, layer in enumerate(layers):
        for pos in (0, 1):
            seen = [t[pos] for t in layer]
            if len(seen) != len(set(seen)):
                raise ValueError(f"layer {l} of pattern '{pattern}' is not parallel")
    return layers


def interleaved_memory(HX, HZ, rounds, basis, lay_x, lay_z):
    """Noiseless memory skeleton with X and Z checks coupled in the same layers.

    Raises if a joint layer uses a data qubit twice. Whether the interleaving
    measures the stabilizers at all is a property of the pattern pair; when it
    does not, some detector is random and circuit_tools.derive_dem raises.
    """
    import circuit_autogen as ca  # imports this module's pattern machinery in turn

    joint = [[("X", c, q) for c, q in a] + [("Z", c, q) for c, q in b] for a, b in zip(lay_x, lay_z, strict=True)]
    if not ca.layers_parallel(joint):
        raise ValueError("X and Z plaquettes collide on a data qubit in a joint layer")
    return ca.build_memory(HX, HZ, rounds, basis, joint)


def dem_pair(HX, HZ, rounds, basis, lay_x, lay_z, n, sequential=False):
    """Return the noisy circuit, its DEM, and the DEM's matrices for one basis."""
    if sequential:
        skel = ct.build_css_memory(HX, HZ, rounds, basis=basis, layers_x=lay_x, layers_z=lay_z)
    else:
        skel = interleaved_memory(HX, HZ, rounds, basis, lay_x, lay_z)
    noisy = ct.apply_noise(skel, n)
    dem = ct.derive_dem(noisy)
    return noisy, dem, ct.dem_matrices(dem)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("code_json")
    ap.add_argument("--rounds", type=int, default=None, help="extraction rounds (default: the code distance d)")
    ap.add_argument("--quick-trials", type=int, default=60)
    ap.add_argument("--deep-trials", type=int, default=1500)
    ap.add_argument("--deep-seeds", type=int, default=3)
    ap.add_argument(
        "--pattern-x",
        choices=sorted(PATTERNS),
        default=None,
        help="pin the X-plaquette zigzag pattern (skip the scan); "
        "the geometry is family-wide, so a pair that is "
        "full-distance at one d transfers to the others",
    )
    ap.add_argument("--pattern-z", choices=sorted(PATTERNS), default=None)
    ap.add_argument(
        "--sequential",
        action="store_true",
        help="extract X checks, then Z checks (12 layers per round instead of 6)",
    )
    args = ap.parse_args()

    doc = json.load(open(args.code_json))
    n, d = doc["n"], doc["distance"]["d"]
    rounds = args.rounds or d
    HX = _matrix(doc["checks"]["X"], n)
    HZ = _matrix(doc["checks"]["Z"], n)
    coords = doc["locality"]["coordinates"]
    # which dual-grid parity is X: read it off any weight-4 X plaquette
    full = next(s for s in doc["checks"]["X"] if len(s) == 4)
    cr = sum(coords[q][0] for q in full) / 4
    cc = sum(coords[q][1] for q in full) / 4
    parity_x = (int(np.floor(cr)) + int(np.floor(cc))) % 2

    print(f"{args.code_json}: n={n} d={d} rounds={rounds} X-plaquette parity {parity_x}")
    candidates = []
    if args.pattern_x and args.pattern_z:
        lay_x = geometric_layers(doc["checks"]["X"], coords, args.pattern_x, parity_x)
        lay_z = geometric_layers(doc["checks"]["Z"], coords, args.pattern_z, 1 - parity_x)
        candidates.append((args.pattern_x, args.pattern_z, lay_x, lay_z))
    for px in [] if candidates else sorted(PATTERNS):
        for pz in sorted(PATTERNS):
            lay_x = geometric_layers(doc["checks"]["X"], coords, px, parity_x)
            lay_z = geometric_layers(doc["checks"]["Z"], coords, pz, 1 - parity_x)
            ok = True
            for basis in ("Z", "X"):
                try:
                    _, _, (H, L) = dem_pair(HX, HZ, rounds, basis, lay_x, lay_z, n, args.sequential)
                except ValueError as e:  # a pattern pair that cannot be interleaved
                    ok, w = False, f"invalid: {str(e).splitlines()[0]}"
                    break
                w, _ = ct.ris_dem(H, L, trials=args.quick_trials, seed=11)
                if w != d:
                    ok = False
                    break
            print(f"  X:{px:6s} Z:{pz:6s} -> {'full distance' if ok else f'd_circ<{d} ({basis}={w})'}")
            if ok:
                candidates.append((px, pz, lay_x, lay_z))
        if candidates:
            break  # deterministic: first surviving px

    if not candidates:
        sys.exit("no zigzag pattern pair realizes full distance; this layout needs a bespoke schedule")
    px, pz, lay_x, lay_z = candidates[0]
    print(f"deep-checking X:{px} Z:{pz} ({args.deep_seeds} x {args.deep_trials} trials per basis)")

    block = {
        "d_circ": {},
        "rounds": rounds,
        "stim_version": stim.__version__,
        "notes": f"{'sequential' if args.sequential else 'interleaved'} geometric zigzag schedule (X pattern '{px}', "
        f"Z pattern '{pz}') derived from the 2D layout, "
        f"{'X checks then Z checks, 12' if args.sequential else 'X and Z checks in the same CX layers, 6'} "
        f"layers per round; "
        f"generated by research/circuit_seed.py",
    }
    slug = os.path.splitext(os.path.basename(args.code_json))[0]
    outdir = os.path.join(ROOT, "circuits", slug)
    os.makedirs(outdir, exist_ok=True)
    for basis in ("Z", "X"):
        noisy, dem, (H, L) = dem_pair(HX, HZ, rounds, basis, lay_x, lay_z, n, args.sequential)
        best, wit = None, None
        for s in range(args.deep_seeds):
            w, wt = ct.ris_dem(H, L, trials=args.deep_trials, seed=100 + s)
            if best is None or w < best:
                best, wit = w, wt
        print(f"  {basis}-memory: {dem.num_detectors} detectors, {dem.num_errors} mechanisms, d_circ <= {best}")
        if best != d:
            sys.exit(f"deep search dropped below d ({best} < {d}); pattern pair is not full-distance after all")
        stem = os.path.join(outdir, f"memory_{basis.lower()}")
        open(stem + ".stim", "w").write(str(noisy) + "\n")
        # .dem is derived from the .stim; no longer committed (PR: drop derived DEMs)
        block["d_circ"][basis] = {"value": best, "confidence": "upper_bound", "witness": wit}

    if (doc.get("circuit") or {}).get("ler"):
        print("dropping circuit.ler: it was measured on the circuit being replaced; re-measure it")
    doc["schema_version"] = max(doc.get("schema_version", "0.2"), "0.2")
    doc["circuit"] = block
    json.dump(doc, open(args.code_json, "w"), indent=1)
    open(args.code_json, "a").write("\n")
    print(f"wrote {outdir}/memory_{{x,z}}.{{stim,dem}} and updated {args.code_json}")

    report = cv.verify_circuit(doc, outdir)
    print("circuit_verify:", "ok" if report["ok"] else json.dumps(report, indent=2))
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
