"""Test the method of a finished run on every recording of another dataset.

Usage: uv run python scripts/predict.py run=<run folder> dataset=<name>

The run gives the method, its ROI and its preprocessing; the dataset, the cache root
and the evaluation settings come from configs/predict.yaml, so every run tested on a
dataset is scored the same way. Builds the ROI and preprocessing caches for the
recordings they do not hold yet, then writes hr_per_video.csv and metrics.json into
the Hydra run folder, like evaluate.py.
"""

import hashlib
import json
import logging
from pathlib import Path

import hydra
from hydra.core.hydra_config import HydraConfig
from hydra.utils import instantiate
from omegaconf import DictConfig, OmegaConf

from rppgkit.cache import StageCache, preprocessing_caches_from_config
from rppgkit.experiment import (
    compute_experiment_key,
    predict_and_evaluate,
    write_results,
)

log = logging.getLogger(__name__)


@hydra.main(config_path="../configs", config_name="predict", version_base=None)
def main(cfg: DictConfig) -> None:
    """Predicts and evaluates every recording of a dataset with the run's method.

    Args:
        cfg: The composed Hydra config (configs/predict.yaml), with command-line overrides.
    """
    # --- Run: the method, roi and preprocessing it was trained and tested with, on
    # this dataset and cache root.
    run_dir = Path(cfg.run).resolve()
    # Its split.path (${hydra:...}) is never read, so it needs no resolving.
    run_cfg = OmegaConf.load(run_dir / ".hydra/config.yaml")
    run_cfg.dataset = cfg.dataset
    run_cfg.cache_root = cfg.cache_root
    log.info("run %s", run_dir)

    # --- Dataset: every recording on disk is tested.
    dataset_reader = instantiate(cfg.dataset)
    recording_keys = dataset_reader.list_recording_keys()
    log.info("dataset %s: %d recordings", dataset_reader.name, len(recording_keys))

    # --- ROI cache: of the run's roi config on this dataset, built for the
    # recordings it does not hold yet, as 1_extract_roi.py builds it.
    roi_cache = StageCache.from_config_for_roi(run_cfg)
    recordings_to_build = roi_cache.recordings_not_in_cache(recording_keys)
    log.info(
        "roi cache: %s, building %d of %d recordings",
        roi_cache.dir,
        len(recordings_to_build),
        len(recording_keys),
    )
    if recordings_to_build:
        roi_extractor = instantiate(run_cfg.roi)
        roi_cache.write_config()
        for i, recording_key in enumerate(recordings_to_build, 1):
            roi_video, boxes, detection_stats = roi_extractor(
                dataset_reader.read(recording_key)
            )
            roi_cache.write_recording(
                recording_key,
                {"frames": roi_video.frames, "ppg": roi_video.ppg, "boxes": boxes},
                {
                    "recording": str(recording_key),
                    "subject_id": recording_key.subject_id,
                    "fps": roi_video.fps,
                    "meta": roi_video.meta,
                    "stats": detection_stats,
                },
            )
            log.info("roi [%d/%d] %s: done", i, len(recordings_to_build), recording_key)
    roi_cache.check_has_recordings(recording_keys)

    # --- Preprocessing caches: the run's steps on this ROI cache, built for the
    # recordings they do not hold yet, as 2_preprocess.py builds them.
    preprocessing_caches = preprocessing_caches_from_config(run_cfg, roi_cache)
    for step_name, step_cache in preprocessing_caches.items():
        recordings_to_build = step_cache.recordings_not_in_cache(recording_keys)
        log.info(
            "%s cache: %s, building %d of %d recordings",
            step_name,
            step_cache.dir,
            len(recordings_to_build),
            len(recording_keys),
        )
        if not recordings_to_build:
            continue
        preprocessing_step = instantiate(run_cfg.preprocessing[step_name])
        step_cache.write_config()
        for i, recording_key in enumerate(recordings_to_build, 1):
            roi_arrays, roi_meta = roi_cache.read_recording(recording_key)
            step_cache.write_recording(
                recording_key,
                preprocessing_step(roi_arrays["frames"], roi_arrays["ppg"]),
                {
                    "recording": str(recording_key),
                    "subject_id": recording_key.subject_id,
                    "fps": roi_meta["fps"],
                },
            )
            log.info(
                "%s [%d/%d] %s: done",
                step_name,
                i,
                len(recordings_to_build),
                recording_key,
            )
        step_cache.check_has_recordings(recording_keys)

    # --- Method: as configured in the run, with the checkpoint its metrics.json
    # names, on the GPU (none for methods without training).
    method = instantiate(run_cfg.method)
    checkpoint_name = json.loads((run_dir / "metrics.json").read_text()).get(
        "checkpoint"
    )
    checkpoint_sha256 = None
    if checkpoint_name:
        import torch

        if not torch.cuda.is_available():
            raise RuntimeError("no GPU visible; a trained method is tested on a GPU")
        checkpoint_path = run_dir / checkpoint_name
        checkpoint_sha256 = hashlib.sha256(checkpoint_path.read_bytes()).hexdigest()
        method.to("cuda")
        method.load_state_dict(
            torch.load(checkpoint_path, map_location="cuda", weights_only=True)
        )
        log.info("checkpoint %s", checkpoint_path)
    evaluation_settings = instantiate(cfg.evaluation)

    # --- Predict and evaluate: each recording without labels, against the raw PPG
    # of the ROI cache.
    rows, metrics = predict_and_evaluate(
        method,
        recording_keys,
        roi_cache,
        preprocessing_caches,
        evaluation_settings,
    )

    # --- Results: what was tested on what, written next to the metrics. Same
    # experiment_key for the same method, weights, caches and evaluation.
    experiment_config = {
        "roi_cache_key": roi_cache.key,
        "preprocessing_cache_keys": {
            name: step_cache.key for name, step_cache in preprocessing_caches.items()
        },
        "method": run_cfg.method,
        "checkpoint_sha256": checkpoint_sha256,
        "evaluation": cfg.evaluation,
    }
    provenance = {
        "experiment_key": compute_experiment_key(experiment_config),
        **experiment_config,
        "run": str(run_dir),
        "checkpoint": checkpoint_name,
        "roi_cache": str(roi_cache.dir),
        "preprocessing_caches": {
            name: str(step_cache.dir)
            for name, step_cache in preprocessing_caches.items()
        },
    }
    log.info("experiment %s on %s", provenance["experiment_key"], cfg.dataset.name)
    write_results(Path(HydraConfig.get().runtime.output_dir), rows, metrics, provenance)


if __name__ == "__main__":
    main()
