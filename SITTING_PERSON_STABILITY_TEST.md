
# PeopleSense Milestone 2.1 — Sitting Person Stability Test (REQUIRED)

This protocol is a mandatory acceptance test for tracker stabilization, targeting retail, lobby, waiting room, office, and customer areas with seated occupants.

## Test scenarios
A. Seated, unobstructed, stationary: one person seated for 5–10 minutes.
B. Seated with partial desk/monitor occlusion: person stays seated for 5 minutes.
C. Sit-to-stand-to-sit: repeat at least 10 times without leaving the camera view.
D. Multiple seated people: 4–5 people sit in view for 5–10 minutes, at different positions.
E. Brief occlusion: each person is partially occluded (e.g., passes behind furniture) for 1–3 seconds when safely possible.
F. Entry/exit while seated occupants remain: one person enters/exits; existing seated IDs should remain stable.

## Record for every test
- Video duration and processing FPS
- Number of distinct people physically present (ground truth, manually recorded)
- IDs generated (diagnostic only)
- ID switches (when one ID jumps to another person)
- ID fragmentation (one person receives multiple IDs)
- Detection dropout durations
- Active track count time series
- CPU/GPU mode and model name
- Camera angle, distance, lighting, and occlusion notes

## Metric definitions
- ID fragmentation: number of times a single ground-truth person is assigned a new track ID after an earlier ID was assigned.
- ID switch: a track ID changes association to a different ground-truth person.
- Detection dropout: consecutive frames/time during which the person is not detected.
- Track retention: fraction of time a ground-truth person has a correctly associated active ID, during visible periods.
- ID generated/session counter is not a visitor count.

## Proposed acceptance targets (engineering targets, not guarantees)
- Test A: no ID fragmentation for a continuously visible seated person in a 5-minute clip.
- Test B/E: preserve the same ID through brief occlusion up to 2 seconds if visual evidence allows; record failures.
- Test C: at least 9/10 transitions retain the same ID where the person remains in the camera view.
- Test D: no ID swaps in the 5-minute clip; all visible occupants have correct individual IDs for at least 95% of visible time.
- Test F: entry/exit events must not reset existing seated occupants' track identities.
- Overall: diagnostics must never be labelled or used as visitor count/occupancy truth.

Targets are initial engineering criteria and should be revised based on camera placement, frame rate, and real footage. They are not a guaranteed performance claim.

## Run/test worksheet
Use a separate row for each clip:
| Clip | Scenario | Ground-truth people | Duration | FPS | ID fragments | ID switches | Dropouts (max sec) | Track retention % | Notes |
|---|---|---:|---:|---:|---:|---:|---:|---|
| | | | | | | | | |

## Pass/fail
A scenario passes only if the observed metrics meet its target and manual review confirms IDs correspond to the correct people. Do not declare tracker stable based solely on the number of generated IDs.
