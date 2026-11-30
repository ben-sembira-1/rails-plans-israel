# CLAUDE.md

Guidance for AI agents working in this repository.

- Target and requirements: [docs/TARGET.md](docs/TARGET.md). Sign-in setup: [docs/FIREBASE.md](docs/FIREBASE.md).
  Map setup: [docs/GOOGLE_MAPS.md](docs/GOOGLE_MAPS.md). City construction data (daily job, sources, mapping):
  [docs/CONSTRUCTION.md](docs/CONSTRUCTION.md).
- Stack: Vite + React + TypeScript (strictest settings), Google Maps via `@vis.gl/react-google-maps`, Firebase Auth +
  Firestore.
- Data: `src/data/network.json`, validated by `src/data/schema.ts` (tests fail on invalid data). Time values are
  decimal years (2026.75 = 2026Q4); `9999` means "no announced date".
- Keep TypeScript and ESLint strict; do not disable rules to make code pass.
- Never commit keys or other secrets (`.env.local` is git-ignored). gitleaks blocks them in pre-commit and CI; do
  not bypass it (`--no-verify`, allowlists) to get a commit through.
- Before committing: `pre-commit run --all-files`, `npm test`, `npm run build`.
- Changes reach `master` only via PRs. A PR's version comes from its label (`release:patch|minor|major`, exactly
  one): `version-check` computes it from `master` and the latest tag and commits it to the branch; don't bump
  `package.json` by hand. Merging tags the release and deploys GitHub Pages. Never force-push. See
  [docs/CI-AGENT.md](docs/CI-AGENT.md).
- Map shapes (`Polyline`, `Circle`, …) are updated with Google's merging `setOptions`, so always pass every option
  that can change (e.g. `icons: []` for a solid line), or the old value stays. When an option is only read on
  creation, change the React `key` to recreate the shape.
- **Tasks for the owner** (console settings, secrets/variables, publishing rules, anything you can't do yourself)
  go on the PR as **review comment threads** on the relevant diff lines (`gh api .../pulls/<n>/reviews` with
  `comments`), one task per thread, with the exact steps. `master` requires conversation resolution, so the PR
  can't merge until each one is resolved. Don't repeat them in the PR description.
- **Change the Claude job (`.github/workflows/pr-agent.yml`) only in its own PR**: the job and the docs that
  describe it, no app changes. The
  Claude app only runs a workflow file identical to the one on `master`; in any other PR a changed file makes the
  action fail with "Workflow validation failed", so that PR gets no `agent-verdict`. Keep the file byte-identical
  to `master` in every other PR.
- **PRs open as drafts.** The owner finishes one by adding the `agent:finish` label: CI runs the regression and
  Claude does the evaluation and description below and sets the required `agent-verdict` status
  ([docs/CI-AGENT.md](docs/CI-AGENT.md)). Working locally, do the same by hand: before marking a PR ready, run the
  regression (`npm run regression`, see
  [docs/REGRESSION.md](docs/REGRESSION.md)): every scenario in `regression/scenarios.ts`, in a desktop and a phone
  layout, compared with `master`.
  Evaluate every comparison sheet yourself, and do the **controls check** of
  [docs/REGRESSION.md](docs/REGRESSION.md#controls-check) on every full-size image: every button, control and menu
  fully visible, about 8px or more from its container's edges and from its neighbours, even when `master` has the
  same problem. Never claim the check for images you didn't open. The PR description is, in order: the new version as its top header (`# vX.Y.Z`); text; big screenshots of the
  features the PR adds (desktop and phone); a **Regression** section that starts with **one bullet list of every
  difference from `master` (and its commit), each with why it is OK and expected**, then a statement that you
  evaluated the images against `master`, then the small images (linking to full size). Keep
  `regression/scenarios.ts` up to date when UI states are added or change.
  `gh` can't upload images, so commit them to the `pr-assets` branch under `pr-<number>/` with
  `scripts/upload-pr-assets.sh <number>` (a separate orphan branch; never force-push it). Images there are stored in Git LFS (its
  `.gitattributes`), so embed them with
  `https://media.githubusercontent.com/media/ben-sembira-1/rails-plans-israel/pr-assets/pr-<number>/<file>`;
  `raw.githubusercontent.com` serves the LFS pointer, not the image.
- **Finishing your own PR: label it, run the agent, work its threads in a loop.** When the change is done:
  1. Give the PR exactly one release label: `release:patch` for fixes, docs and small changes, `release:minor` for
     new features (`release:major` only when the owner asks). Wait for `version-check`'s version commit.
  2. Add the `agent:finish` label and wait for the `PR agent` run to finish.
  3. Go through every unresolved review thread. The bot's comments can be noise or plain wrong, so **verify every
     claim before acting on it**: open the image it cites, measure, read the code, reproduce. Then either fix it
     (push, reply on the thread with the commit and what changed, resolve it) or ignore it (reply why: the claim is
     wrong, it is out of scope, or it needs the owner's product decision; resolve it).
  4. A new commit has no `agent-verdict`, so after pushing a fix add `agent:finish` again and repeat 2–4 until a run
     adds no new unresolved thread.
  5. Finish with a summary for the owner: every comment you fixed (what changed) and every comment you ignored
     (why).
