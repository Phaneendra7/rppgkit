#!/usr/bin/env bash
# Inside the evaluation container: overlay a submission on the kit, then evaluate it.
#
# Do not run this yourself. Run scripts/evaluate_submission.sh on the workstation:
# it starts the container (docker/Dockerfile), which runs this script.
#
# The container (notes/challenge-sandbox-design.md) mounts:
#   /kit         the lab's kit, a git checkout of the release   (read-only)
#   /submission  the unzipped submission: code/ and run/        (read-only)
#   /data        the dataset                                    (read-only)
#   /caches      the caches, shared by all runs                 (read-write)
#   /out         this run's folder, empty at the start          (read-write)
#
# Arguments (passed by evaluate_submission.sh): <dataset> [hydra overrides for
# predict.py...]

# Stop at the first failing command, unset variable or failing pipe.
set -euo pipefail

# Need at least the dataset name; print the usage and stop otherwise.
if [[ $# -lt 1 ]]; then
  echo "usage: $0 <dataset> [hydra overrides...]" >&2
  exit 2
fi
# The dataset's config name (configs/dataset/<name>.yaml).
dataset=$1
# Drop it from the arguments; the rest are passed on to predict.py.
shift
# Where the kit with the team's code on top goes; kept with the results.
code=/out/code

# --- Overlay: a clone of the kit's committed release, the team's src/ copied on top.
# Refuse a reused /out, so files of an earlier run cannot mix in.
if [[ -e $code ]]; then
  echo "error: $code exists; give each run an empty /out" >&2
  exit 1
fi
# Copy the kit's committed files only (no network needed). safe.directory: trust
# /kit for this command even if another user owns it.
git -c safe.directory=/kit clone --quiet /kit "$code"
# Copy the team's files over the kit: changed files replace, new files are added.
cp -r /submission/code/src/. "$code/src/"

# --- Diff: what the team changed (M) or added (??) compared with the release.
# Record the release commit the diff is against.
git -C "$code" rev-parse HEAD > /out/kit_commit.txt
# Show which commit in the log.
echo "== overlay on kit $(cat /out/kit_commit.txt)"
# One line per changed or added file; shown in the log and saved.
git -C "$code" status --short | tee /out/overlay_status.txt
# Mark added files so their content also appears in the diff (commits nothing).
git -C "$code" add --intent-to-add --all
# Every changed line, for review.
git -C "$code" diff > /out/overlay.diff
# The one-line total, e.g. "3 files changed, 120 insertions(+), 2 deletions(-)".
git -C "$code" diff --stat | tail -n 1

# --- Evaluate: the lab's predict.py with the team's run, on the overlaid code.
# PYTHONPATH: import rppgkit from the overlaid copy (the image installs none).
# run: the team's config and checkpoint. dataset, dataset.root: the dataset to
# evaluate on, from /data. cache_root: existing caches are reused, missing ones
# built. hydra.run.dir: metrics.json, hr_per_video.csv and the log.
PYTHONPATH="$code/src" python "$code/scripts/predict.py" \
  run=/submission/run \
  dataset="$dataset" \
  dataset.root=/data \
  cache_root=/caches \
  hydra.run.dir=/out/results \
  "$@"
