# PLL Assistant: release format

## The idea
Everything built so far (0.1 to 2.0.1) is the **Pre-release** era: it ran for the league while the design was still moving. The set of
features on the `beta` branch is the first real product, and it ships as **1.0** once its full feature list is done and the release checklist below passes.

## Stages and names
| Stage | Version looks like | Who can use it | Branch / deployment | Purpose |
|---|---|---|---|---|
| **Alpha** | `1.0-alpha.N` | Admins only | `beta` branch, the closed app (secret `BETA = "true"`) | Build and break things. Features still landing. |
| **Public beta** | `1.0-beta.N` | Invited players, then any league member | a second deployment, or `main` with `RELEASE_CHANNEL = "beta"` | Feature-complete. Real players, real traffic. Bugs and polish only. |
| **Release candidate** | `1.0-rc.N` | Everyone | `main` | A build we would ship as is. Only blocker fixes allowed. |
| **Release** | `1.0`, then `1.0.1` (fix), `1.1` (new feature), `2.0` (big change) | Everyone | `main`, tagged `v1.0` | The supported version. |

Rules:
- The number after `alpha`, `beta` or `rc` goes up with every push that players could notice. It restarts at 1 when the stage changes.
- Feature freeze at **Public beta**: from there on only fixes, copy and polish.
- A stage never goes backwards. If a blocker appears in a release candidate, it becomes `rc.N+1`.
- After 1.0: **fix** = third number, **feature** = second, **redesign or breaking change** = first. Fixes to a stage that is live go out as soon as they pass the checklist.
- The old series stay in the patch notes under **Pre-release 0.x, 1.x, 2.x**. Their numbers are never reused.
- Tag every release in git (`v1.0`, `v1.0-beta.3`) and copy that patch's notes into the GitHub release.

## 1.0 feature-complete list (what "full functionality" means)
Check these off before moving from Alpha to Public beta:
- [ ] Sign-in: team logins, personal logins, server-side lockout (done), password reset by admin
- [ ] Profile: race data, ballast, game link (admin-only until the privacy note below is signed off)
- [ ] Build: car planner, driver skills, loadouts, stash, dev-point check
- [ ] Knowledge: cards (with use counts), combos page (car + map), prices
- [ ] Ranked: maps, strategy, round timers banner
- [ ] Standings: league, team and pair views
- [ ] Trends (admin)
- [ ] Communication: announcements, feedback form, Discord link and alerts (this release)
- [ ] Mobile layout checked on a real phone
- [ ] Patch notes, README and OWNER_NOTES current

## Release checklist (every move up a stage)
1. `python tests/test_core.py` passes, and the stub tests in `/tmp` or `tests/` pass.
2. Secrets set on the deployment: `SESSION_SECRET`, `LINK_KEY`, passwords for every team and admin.
3. No raw error text shown to non-admins; no secrets in the repo or its history.
4. Phone check: login, Home, Build, Combos, Ranked.
5. Patch notes entry written; version bumped in `patch_notes_beta.py` (alpha) or `patch_notes.py` (after merge).
6. Merge to `main` in pieces, never one 3,000-line merge.
7. Announce in Discord `#announcements` (the app can do this for you from the Announcements page).

## Before the Public beta (open items from the review)
- Decide how a driver proves they own a profile beyond the shared team password (per-driver code or admin approval).
- Keep the game session link admin-only, or write a short privacy note and opt-in before opening it.
- Pin dependency versions in `requirements.txt` once a build is known good.
