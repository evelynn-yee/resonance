# Change log

## Unreleased · development builds

- [Observatory](apps/observatory/README.md) opens the owner notebook at `/`
  and `/notebook`. It replaces the scoring dashboard and intake API. Use fresh
  schema 22 mounts; [cold restore](docs/notebook-maintenance.md) requires the
  same build. No upgrades.
- The worker uses per-role model bindings. Requested and scheduled dreams reuse
  eligible work; request a rebuild to reassess everything. OpenClaw uses one
  `unified` connector for invented tests and authorized notebook use.
- Distillery and Forge distinguish invented from personal or mixed material.
  Distillery checks reviewed ZIPs against Forge’s import limits before export.
  [Transfer and withdrawal](contracts/README.md) remain manual.

## Distillery 0.7.1 and Forge 0.2.1 · release candidates

- First standalone Resonance bundles with registry Compose overrides.
- Upgrade Forge workers, controller and training image together for protocol 0.2.1.

## Observatory 0.5.1

- First standalone Observatory bundle with a registry Compose override.
- Fixed Compose startup with only the new password variable set.
- See the [release record](apps/observatory/RELEASE.md#published-051--first-resonance-pilot)
  and use the README shipped in that ZIP for upgrade precautions.

## Unreleased · Resonance import

- Brought the research and three independent applications together. Previous
  application versions identify the source baselines, not new published releases.
- Renamed Asterkeep 0.5.0 to Observatory. The import changed Compose,
  client headers, database paths and the generic human origin.
- Renamed Distillery 0.7.0's fictional exercise to Night Shift to avoid confusing
  it with the upstream application.
- Kept Forge 0.2.0 controller, agent, training and standalone recovery together.
- Added a shared test entry point, optional combined Compose project, and
  disabled-by-default Gitea image publishing.
