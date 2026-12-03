# ORFS FEOL-enabled DRC experiment

Run `python3 -m unittest discover -s tests -p test_full_drc.py -v`, then
`python3 scripts/full_drc.py --output runs/full-drc/<new-run-name>`. The output
directory must not already exist. Podman must have the locally cached image
`ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb`;
the script resolves its image ID and refuses mismatches. All containers have
network disabled, two CPUs and 6 GiB memory. KLayout's deck requests four
threads, but the container CPU quota remains two. The original deck is read
from the image and both original and minimally modified copies are retained.

The exact single-line FEOL option change is hash-checked against both known
digests. Deterministic control GDS contains a 0.1 µm nwell, 0.1 µm M1 and
diffusion with vertices 1 nm off the 5 nm grid. The original deck must miss
`nwell.1`, the changed deck must find it, and both must find identical `m1.1`
and `diff_OFFGRID` marker geometry. A failure is retained, not waived. The
modified deck then runs on the packaged 16 kHz GDS, not on a fresh layout.
The compressed input and decompressed GDS are hashed, and the run's frozen
input inventory is checked against its manifest. The report database is
archived in full as compressed XML; counts include all items. Container logs,
control databases and a JSON result are retained. A nonzero exit also covers
real DRC markers or blockers; completion alone is not a clean result.

This is not foundry signoff. The deck itself documents many unimplemented
rules, named-cell exceptions and apparent assignment conditionals; none are
fixed or hidden by this experiment. The controls only test the selected rules
and cannot establish comprehensive FEOL coverage or correctness. LVS,
electrical, antenna, timing, and functional verification require separate
evidence; do not upgrade the acceptance gate based on this result.

The archived deck retains its original GNU GPLv3 notice in full. Both copies
are derived from the GPLv3-declared ORFS deck; redistribution of either copy
must comply with GPLv3, including providing the corresponding source and the
GPLv3 license text. See https://www.gnu.org/licenses/gpl-3.0.html. No proprietary
foundry deck is supplied or implied.
