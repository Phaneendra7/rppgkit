# How to make a challenge submission

This guide shows you how to prepare your code for review, pack one finished run into a
submission zip and check the zip before you hand it in. Each team has three
submissions during the challenge.

## Place your changes in new files

Add your method, model, ROI extraction or preprocessing step as a new file in the
matching folder of `src/rppgkit/`, rather than editing a file of the kit:

| You add | Folder |
|---|---|
| a method | `src/rppgkit/methods/` |
| a network used by a method | `src/rppgkit/models/` |
| an ROI extractor | `src/rppgkit/roi/` |
| a preprocessing step | `src/rppgkit/preprocessing/` |

To change the behaviour of an existing class, copy its file under a new name, change
the copy, and select the copy in your configuration. Files of the kit that you leave
unchanged do not appear in the review, so the review shows only your work.

Import every module that your code uses at the top of the file. Imports inside a
function body are not detected when the submission is packed, and the module is then
missing from the zip.

## Choose the run

A submission contains exactly one finished run of `scripts/train.py` or
`scripts/evaluate.py`. The run folder is `outputs/<date>/<time>/` for a local run and
`multirun/<date>/<time>/<n>/` for a run submitted with `-m`, where `<n>` is the number
of the job.

A run is finished when its folder contains `metrics.json` and `hr_per_video.csv`. For
a run of `scripts/train.py`, the folder also contains the checkpoint named in
`metrics.json`, for example `checkpoints/best_val.pt`.

## Pack the run

Choose a team name of lower-case letters, with words separated by a single underscore,
for example `red_fox`. Use the same name for all three submissions.

From the repository folder, run:

```bash
uv run python scripts/make_submission.py --team red_fox --run multirun/2026-12-03/14-22-10/0
```

The script needs neither a GPU nor a cache. It writes
`submissions/<team>_<date>_submission.zip`. A second run on the same day replaces the
zip of that day.

The script stops with an error in these cases:

- `run folder not found`: the path given with `--run` does not exist.
- `is not a finished run of evaluate.py or train.py: missing [...]`: the run has not
  finished, or the path points to the folder of a whole `-m` sweep instead of one job.
- `metrics.json names the checkpoint ..., which is not in ...`: the checkpoint was
  moved or deleted after the run.

## Check the zip

List the contents of the zip:

```bash
unzip -l submissions/red_fox_2026-12-14_submission.zip
```

All files are in one folder named after the team:

- `SUBMISSION.yaml`: the team name, the date, the metrics of the run and a SHA-256
  hash of every file in the zip.
- `code/`: the files of `src/rppgkit/` that the run uses, `pyproject.toml` and
  `uv.lock`.
- `run/`: the configuration of the run (`.hydra/`), `metrics.json`,
  `hr_per_video.csv` and, for a trained method, the checkpoint.

Check that `code/` contains each file you added. Configuration files are not packed:
the complete configuration of the run is stored in `run/.hydra/config.yaml`.

## Hand in the zip

Hand in the zip file as it was written by `scripts/make_submission.py`. Do not unzip,
edit or repack it: the hashes in `SUBMISSION.yaml` must match the files.

## How a submission is evaluated

Only these parts of the zip are used: the configuration in `run/.hydra/config.yaml`,
the checkpoint, and the code in `code/`. The code is placed over the released version
of the kit, and each file that differs from the release is reviewed. The run is then
repeated on datasets that are not distributed for the challenge, with the ROI
extraction, preprocessing and method of your configuration, and evaluated with the
evaluation code and settings of the kit, which are the same for every team. The
evaluation runs without network access.
