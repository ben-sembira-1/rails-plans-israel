#!/usr/bin/env bash
# Uploads the regression screenshots to the pr-assets branch (Git LFS) under pr-<n>/regression/.
# Each upload resets pr-assets to a fresh orphan commit holding only README.md, .gitattributes
# and this PR screenshots, dropping older PR uploads so LFS objects cannot accumulate.
# It force-pushes pr-assets only (with a lease on the fetched tip), never any other branch.
#
#   scripts/upload-pr-assets.sh <pr-number>
#
# The images are then at
#   https://media.githubusercontent.com/media/ben-sembira-1/rails-plans-israel/pr-assets/pr-<n>/regression/<file>
set -euo pipefail

pr="${1:?usage: scripts/upload-pr-assets.sh <pr-number>}"
[[ "$pr" =~ ^[0-9]+$ ]] || { echo "PR number must be numeric: $pr" >&2; exit 2; }

root="$(git rev-parse --show-toplevel)"
out="$root/regression-output"
[ -d "$out/current" ] && [ -d "$out/compare" ] || { echo "Run npm run regression first" >&2; exit 1; }

worktree="$(mktemp -d)/pr-assets"
cleanup() { git -C "$root" worktree remove --force "$worktree" 2>/dev/null || true; }
trap cleanup EXIT

git -C "$root" fetch --quiet origin pr-assets
git -C "$root" worktree add --quiet --detach "$worktree" origin/pr-assets
cd "$worktree"
git lfs install --local --skip-smudge > /dev/null
old="$(git rev-parse HEAD)"
for f in README.md .gitattributes; do
  [ -f "$f" ] || { echo "pr-assets is missing $f; refusing to reset it" >&2; exit 1; }
done
# Fresh orphan commit: no parent, so older PR screenshots leave the history.
git checkout --quiet --orphan pr-assets-upload
git rm -r --quiet --cached .
find . -mindepth 1 -maxdepth 1 ! -name .git ! -name README.md ! -name .gitattributes -exec rm -rf {} +

dest="pr-$pr/regression"
rm -rf "$dest"
mkdir -p "$dest/compare"
cp "$out"/current/*.png "$dest/"
cp "$out"/compare/*.png "$dest/compare/"
git add README.md .gitattributes "pr-$pr"
# Safety: the staged tree may contain only the scaffolding + current PR.
while IFS= read -r path; do
  case "$path" in
    README.md|.gitattributes|"pr-$pr"/*) ;;
    *) echo "unexpected file in upload: $path" >&2; exit 1 ;;
  esac
done < <(git diff --cached --name-only)

git -c user.name="${GIT_AUTHOR_NAME:-github-actions[bot]}" \
  -c user.email="${GIT_AUTHOR_EMAIL:-41898282+github-actions[bot]@users.noreply.github.com}" \
  commit --quiet --no-verify -m "PR #$pr regression screenshots"
git push --quiet --force-with-lease="refs/heads/pr-assets:$old" origin HEAD:refs/heads/pr-assets
echo "Uploaded $(git show --stat --format= HEAD | tail -1) to pr-assets/$dest"
