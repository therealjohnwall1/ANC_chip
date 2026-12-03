# Consolidated existing RTL regression

Executed from the repository root:

```sh
containers/run.sh ./run.sh all
```

Source was local `main` at `dbc6d66db384fd5c2f8e34f3538fd849951c8668`.
The pinned container was `localhost/anchor-eda:campaign`, image
`ce7719db2b8e805362f8486027416b654c69763fa5066e9c4d11e73b926fc1cb`.
The command completed successfully. `all.log` retains the full output.

| Stage | Result |
| --- | --- |
| `sample_in`, `anti_noise`, `regfile`, `error_block`, `s_hat_fir` unit benches | PASS |
| Fixed-point golden layers `fmt`, `mac`, `fir`, `update`, `core`, `demo` | 6/6 completed; assertion-bearing demo checks passed |
| Full `anchor_top` integration | 8,192 outputs bit-exact vs committed golden vectors; final weights matched |

This is the repository's original regression flow on the corrected 32-tap RTL.
It does not replace the new non-power-of-two, live-feedback, gate-level or
physical verification campaigns.
