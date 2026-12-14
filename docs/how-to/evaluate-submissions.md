# How to evaluate challenge submissions

This guide shows you how to set up the evaluation workstation, evaluate a submission
zip on a dataset, review the changes the team made to the kit and read the results.
Submissions are made as described in
[How to make a challenge submission](make-a-submission.md).

Each evaluation runs in a Docker container without network access. The container can
read the kit, the submission and the dataset, and can write only to the shared cache
folder and to the run folder of the evaluation.

## Prerequisites

- A workstation with an NVIDIA GPU, Docker and the
  [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/index.html),
  which gives containers access to the GPU.
- The files of each dataset to evaluate on, in one folder per dataset.
- Membership of the `docker` group, or another permission to run Docker. This
  permission is equivalent to root access on the workstation and should be given to
  lab staff only.

## Set up the workstation

1. Clone the repository. The clone is the kit that every submission is placed over:

   ```bash
   git clone https://github.com/mbp-lab/rppgkit.git /lab/kit
   cd /lab/kit
   ```

2. Set the folders and limits at the top of `scripts/evaluate_submission.sh`:

   | Variable | Content |
   |---|---|
   | `kit` | the clone from step 1 |
   | `intake` | the unzipped submissions, one folder per zip |
   | `caches` | the caches, shared by all evaluations |
   | `runs` | the results, one folder per zip and dataset |
   | `image` | the name of the image built in step 3 |
   | `gpu` | the index of the GPU that the container uses |

   The `docker run` command at the end of the script also sets `--memory` and
   `--cpus`; set them to the RAM and CPU cores that one evaluation may use.

3. Build the image. It contains Python and the dependencies locked in `uv.lock`, but
   no code of the kit:

   ```bash
   docker build -f docker/Dockerfile -t rppgkit-runner:2026-12 .
   ```

4. Check that a container can use the GPU:

   ```bash
   docker run --rm --gpus '"device=0"' rppgkit-runner:2026-12 \
     python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"
   ```

   The output is `2.14.0+cu126 True` followed by the name of the GPU.

## Add a dataset

Each dataset needs a reader class in `src/rppgkit/datasets/` with a `version`, and a
configuration file `configs/dataset/<name>.yaml` with `_target_` (the reader class),
`name` and `root`. The value of `root` is replaced by the dataset folder given to the
evaluation.

Commit both files to the kit. The container uses only committed files.

## Update the kit

Before a series of evaluations, update the kit to the current release:

```bash
git -C /lab/kit pull
```

If `pyproject.toml` or `uv.lock` changed, build the image again as in step 3 of the
setup.

## Evaluate a submission

From the kit folder, run:

```bash
scripts/evaluate_submission.sh <submission zip> <dataset> <dataset folder>
```

For example:

```bash
scripts/evaluate_submission.sh ~/submissions/red_fox_2026-12-14_submission.zip ubfc_rppg /data/ubfc_rppg
```

The script unzips the submission into the `intake` folder, creates the run folder
`<runs>/<zip name>/<dataset>/` and starts the container. In the container, the
submitted code is placed over the kit, and `scripts/predict.py` then builds the ROI
and preprocessing caches of the submitted configuration, runs the method and computes
the metrics. Caches that already exist in the `caches` folder are reused.

Run one evaluation at a time.

To evaluate the same submission on another dataset, run the script again with the
other dataset. The submission is unzipped only once.

## Review the changes

The run folder contains three files that describe the submitted code:

- `overlay_status.txt`: one line per file that the submission changes, with `M` for a
  file of the kit that the team changed and `??` for a file that the team added.
- `overlay.diff`: every changed and added line.
- `kit_commit.txt`: the commit of the kit that the changes are compared with.

The folder `code/` contains the code that was run: the kit with the submitted files
placed over it.

## Read the results

The results are written to `results/` in the run folder:

- `metrics.json`: the metrics, and the cache keys and settings that produced them.
- `hr_per_video.csv`: the predicted and reference heart rate of each video or window.
- `predict.log`: the log of `scripts/predict.py`.

The complete output of the container, including the overlay summary, is in
`container.log`.

## Evaluate a submission again

The script does not replace an existing run folder. To repeat an evaluation, move or
delete `<runs>/<zip name>/<dataset>/` and run the script again.
