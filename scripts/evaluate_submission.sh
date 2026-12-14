#!/usr/bin/env bash
# Evaluate one challenge submission zip on one dataset. This is the command to run.
#
# Runs on the evaluation workstation and only prepares and starts the container
# (notes/challenge-sandbox-design.md): unzips the submission, makes an empty run
# folder, starts the container from docker/Dockerfile. Everything with the team's
# code (overlay, diff, evaluation) happens inside it, in docker/entrypoint.sh.
#
# Usage: scripts/evaluate_submission.sh <submission.zip> <dataset> <data folder>
#   e.g. scripts/evaluate_submission.sh teamx_2026-12-14_submission.zip ubfc_rppg /lab/data/ubfc_rppg
#
# Results: <runs>/<zip name>/<dataset>/ with results/ (metrics.json,
# hr_per_video.csv, log), overlay_status.txt, overlay.diff, kit_commit.txt, code/.

# Stop at the first failing command, unset variable or failing pipe.
set -euo pipefail

# --- SET ONCE: this workstation's folders and image.
# The kit: a git checkout of the release, updated with `git pull` before a batch.
kit=/lab/kit
# Unzipped submissions, one folder per zip.
intake=/lab/intake
# The caches shared by all runs: <caches>/<dataset>/roi/..., .../preprocessing/...
caches=/lab/caches
# One folder per zip and dataset with the results.
runs=/lab/runs
# The image built from docker/Dockerfile.
image=rppgkit-runner:2026-12
# The GPU the container may use.
gpu=0

# Need exactly the zip, the dataset name and its data folder.
if [[ $# -ne 3 ]]; then
  echo "usage: $0 <submission.zip> <dataset> <data folder>" >&2
  exit 2
fi
# The submission zip from make_submission.py.
zip_path=$(realpath "$1")
# The dataset's config name (configs/dataset/<name>.yaml in the kit).
dataset=$2
# The folder with that dataset's files, mounted read-only as /data.
data=$(realpath "$3")
# The zip's name without .zip, e.g. teamx_2026-12-14_submission.
name=$(basename "$zip_path" .zip)

# --- Submission: unzipped once; evaluating it on another dataset reuses the folder.
submission_root=$intake/$name
if [[ ! -d $submission_root ]]; then
  # Create the intake folder on the first run (unzip -d creates only the last level).
  mkdir -p "$intake"
  # Unzip into its own folder (unzip drops "../" from file names in the zip).
  unzip -q "$zip_path" -d "$submission_root"
fi
# The zip holds one folder, <team>/, with code/ and run/; find it.
team_dirs=("$submission_root"/*/)
submission=${team_dirs[0]%/}
# Stop if the zip does not have that layout.
if [[ ${#team_dirs[@]} -ne 1 || ! -d $submission/code || ! -d $submission/run ]]; then
  echo "error: $submission_root should hold one <team>/ folder with code/ and run/" >&2
  exit 1
fi

# --- Run folder: empty, one per zip and dataset; earlier results are never replaced.
out=$runs/$name/$dataset
if [[ -e $out ]]; then
  echo "error: $out exists; move or delete it to evaluate again" >&2
  exit 1
fi
# Create the run folder, and the cache folder on the first run.
mkdir -p "$out" "$caches"

# --- Evaluate: the container runs docker/entrypoint.sh; its output is also saved.
echo "== $name on $dataset -> $out"
#   --rm: remove the container afterwards.
#   --network none: nothing can be sent out or downloaded.
#   --read-only, --tmpfs /tmp: only the mounts below marked rw, and /tmp, are writable.
#   --user: the files it writes belong to you, not root.
#   --cap-drop, no-new-privileges: no extra kernel rights, and no way to gain them.
#   --pids-limit, --memory, --cpus, --gpus: limits on processes, RAM, CPUs, one GPU.
#   -v ...:ro / :rw: the kit, the submission and the data read-only; caches and
#   the run folder read-write.
docker run --rm \
  --network none \
  --read-only --tmpfs /tmp:rw,size=4g \
  --user "$(id -u):$(id -g)" \
  --cap-drop ALL --security-opt no-new-privileges \
  --pids-limit 1024 --memory 32g --cpus 8 --gpus "\"device=$gpu\"" \
  -v "$kit":/kit:ro \
  -v "$submission":/submission:ro \
  -v "$data":/data:ro \
  -v "$caches":/caches:rw \
  -v "$out":/out:rw \
  "$image" \
  bash /kit/docker/entrypoint.sh "$dataset" \
  2>&1 | tee "$out/container.log"
