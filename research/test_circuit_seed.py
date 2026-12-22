"""Tests for research/circuit_seed.py: the interleaved and sequential rotated-patch schedules."""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "verify")]

import circuit_seed as cs  # noqa: E402
import circuit_tools as ct  # noqa: E402
from qldpc_verify import _matrix  # noqa: E402


def patch(pattern_x, pattern_z):
    """Return the [[25,1,5]] check matrices and the CX layers of one pattern pair."""
    with open(os.path.join(ROOT, "codes", "25-1-5.json")) as f:
        doc = json.load(f)
    coords = doc["locality"]["coordinates"]
    HX, HZ = (_matrix(doc["checks"][s], 25) for s in "XZ")
    lay_x = cs.geometric_layers(doc["checks"]["X"], coords, pattern_x, 0)
    lay_z = cs.geometric_layers(doc["checks"]["Z"], coords, pattern_z, 1)
    return HX, HZ, lay_x, lay_z


@pytest.mark.parametrize("basis", ["X", "Z"])
def test_interleaving_halves_the_layers_and_keeps_the_distance(basis):
    """Both schedules have the same detectors and graphlike distance 5; only the depth differs."""
    HX, HZ, lay_x, lay_z = patch("n", "z")
    depth = {}
    for sequential in (False, True):
        noisy, dem, _ = cs.dem_pair(HX, HZ, 5, basis, lay_x, lay_z, 25, sequential)
        assert dem.num_detectors == 120
        assert len(noisy.shortest_graphlike_error()) == 5
        depth[sequential] = ct.schedule_depth(ct.strip_noise(noisy))["layers"]
    assert depth == {False: 5 * 6 + 2, True: 5 * 12 + 2}


def test_a_pattern_pair_that_does_not_commute_is_refused():
    """X 'n' with Z 'z_rev' measures no stabilizers when interleaved, so a detector is random."""
    HX, HZ, lay_x, lay_z = patch("n", "z_rev")
    with pytest.raises(ValueError):
        cs.dem_pair(HX, HZ, 5, "Z", lay_x, lay_z, 25)
