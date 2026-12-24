#!/usr/bin/env bash
# Opens (or updates) the pull request of the data-update job (#205, #210, ADR-026). Never pushes to main.
#   data_update_pr.sh <pr-body.md>     run in a full clone of main after python.analytics.refresh --pr-body <pr-body.md>
# No body file = nothing new = no PR. The branch belongs to the job: it is rebuilt from main on every change, unless
# somebody else has committed to it while its PR is open. gh and git push authenticate with GH_TOKEN.
set -euo pipefail

body=$1
branch=data-update
data=(web/public/data python/analytics/regulations.json python/analytics/regulation_flags.json
  python/analytics/regulation_rules web/src/app/pages/method/regulation-rules.json)     # what refresh writes
bot_name="github-actions[bot]"
bot_email="41898282+github-actions[bot]@users.noreply.github.com"
title="Data update: Smogon usage, rules, regulations"
# the token goes from the environment to git through gh: never in a URL, a git config file or a command line
auth=(-c credential.helper= -c "credential.helper=!gh auth git-credential")

if [ ! -f "$body" ]; then
  echo "Nothing new: no pull request."
  exit 0
fi

git add -- "${data[@]}"
git -c user.name="$bot_name" -c user.email="$bot_email" commit --quiet -m "$title"

# a fork can have a branch of the same name: only a PR from this repository counts
pr=$(gh pr list --head "$branch" --base main --state open --json number,isCrossRepository \
  --jq 'map(select(.isCrossRepository | not))[0].number // empty')
remote_tip=$(git "${auth[@]}" ls-remote origin "refs/heads/$branch" | cut -f1)

if [ -n "$pr" ] && [ -n "$remote_tip" ]; then
  git "${auth[@]}" fetch --quiet origin "$remote_tip"
  if git diff --quiet "$remote_tip" HEAD -- "${data[@]}"; then
    echo "Pull request #$pr already has these files: nothing to do."
    exit 0
  fi
  authors=$(git log --format=%ae "HEAD^..$remote_tip")     # merges too: one can hold a conflict solved by hand
  others=$(grep -vxF "$bot_email" <<< "$authors" || true)
  if [ -n "$others" ]; then
    echo "::error::Pull request #$pr has commits the job did not make; merge or close it, then run the job again."
    exit 1
  fi
fi

# the lease: fail instead of overwriting a commit pushed since `remote_tip` was read
git "${auth[@]}" push --quiet --force-with-lease="refs/heads/$branch:$remote_tip" origin "HEAD:refs/heads/$branch"
if [ -n "$pr" ]; then
  # not `gh pr edit`: it also reads organization and project data, which a fine-grained token cannot
  gh api --silent --method PATCH "repos/{owner}/{repo}/pulls/$pr" -F "body=@$body"
else
  gh pr create --base main --head "$branch" --title "$title" --body-file "$body"
fi
