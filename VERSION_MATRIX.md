# Capability profiles and releases

The selector adapts the available pages in the current build. Use tags to load the exact original code. Dates below are actual release dates in Asia/Kolkata.

| Profile | Release | Date | Commit | Release tests | Example | Scope |
| --- | --- | --- | --- | ---: | --- | --- |
| V1.0 Basic | `v1.0.0` | 2026-12-04 | `e37c3f5` | 70 | Synthetic 24-hour day | Battery and AC energy accounting |
| V2.0 Advanced | `v2.0.0` | 2026-12-04 | `9593d82` | 92 | Normal | Degradation and perfect-foresight dispatch |
| V3.0 Ultra Advanced | `v3.0.0` | 2026-12-04 | `d59d6c5` | 111 | Limited import | Uncertainty and adaptive scheduling |
| V4.0 Pro Max | `v4.0.0` | 2026-12-04 | `6a1d7b4` | 130 | Zero export | Robust dispatch and experimental cell ML/hybrid research |
| V5.0 Ultra Pro Max | `v5.0.0` | 2026-12-04 | Tag target | 144 | Reduced SOH in Experiment Studio | Workstation, reproducible experiments and technical reports |

The compact control labels are Basic, Advanced, Ultra, Pro and Pro Max, in the order of the technical profiles above.

Run `git worktree add --detach ../bess-v2-original v2.0.0` from the repository, then use that worktree's README and requirements. Replace `v2.0.0` with the desired existing tag. A source export without Git metadata can set the deployed build identifier as described in [Deployment guide](DEPLOYMENT_GUIDE.md).

Run `git rev-parse --short 'v5.0.0^{commit}'` to resolve the V5 release commit. Version History displays the resolved tag and the documented test count. The Pro Max edition shows development status before the release tag can be confirmed.
