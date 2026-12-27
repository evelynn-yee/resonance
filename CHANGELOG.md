# Change log

## Distillery 0.7.1 and Forge 0.2.1 · release candidates

- First standalone Resonance bundles with registry Compose overrides.
- Upgrade Forge workers, controller and training image together for protocol 0.2.1.

## Observatory 0.5.1

- First standalone Observatory bundle with a registry Compose override.
- Fixed Compose startup with only the new password variable set.
- See [release notes](apps/observatory/RELEASE.md) for upgrade precautions.

## Unreleased · Resonance import

- Brought the research and three independent applications together. Previous
  application versions identify the source baselines, not new published releases.
- Renamed Asterkeep 0.5.0 to Observatory. See [migration notes](apps/observatory/README.md)
  for Compose, client headers, database paths and the generic human origin.
- Renamed Distillery 0.7.0's fictional exercise to Night Shift to avoid confusing
  it with the upstream application.
- Kept Forge 0.2.0 controller, agent, training and standalone recovery together.
- Added a shared test entry point, optional combined Compose project, and
  disabled-by-default Gitea image publishing.
