"""Pack one finished run into a challenge submission zip.

Usage: uv run python scripts/make_submission.py --team teamx --run outputs/2026-12-03/14-22-10

The run folder is one run of evaluate.py or train.py: `.hydra/`, `metrics.json`,
`hr_per_video.csv` and, for a trained method, the checkpoint named in `metrics.json`.
Nothing is predicted or checked against the data, so no GPU or cache is needed.
"""

import argparse
import hashlib
import json
import logging
import platform
import re
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from hydra.utils import get_object
from omegaconf import OmegaConf

import rppgkit

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = Path(rppgkit.__file__).resolve().parent

RUN_FILES = (
    ".hydra/config.yaml",
    ".hydra/hydra.yaml",
    ".hydra/overrides.yaml",
    "metrics.json",
    "hr_per_video.csv",
)


def find_targets(node: object) -> set[str]:
    """Returns every `_target_` in a plain config, at any depth.

    Args:
        node: A plain config (dicts, lists and values), unresolved.

    Returns:
        The dotted paths of the classes and functions the config instantiates.
    """
    targets = set()
    if isinstance(node, dict):
        if "_target_" in node:
            targets.add(node["_target_"])
        children = node.values()
    elif isinstance(node, list):
        children = node
    else:
        children = []
    for child in children:
        targets |= find_targets(child)
    return targets


def main() -> None:
    """Packs one run into `submissions/<team>_<date>_submission.zip`."""
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--team", required=True, help="team name: lower-case words joined by _"
    )
    parser.add_argument("--run", required=True, type=Path, help="the run folder")
    parser.add_argument(
        "--out",
        type=Path,
        help="zip to write (default: submissions/<team>_<date>_submission.zip)",
    )
    args = parser.parse_args()

    # --- Run folder: every file a submission needs, before anything is packed.
    if not re.fullmatch(r"[a-z]+(_[a-z]+)*", args.team):
        raise ValueError(
            f"team name {args.team!r}: use lower-case letters, words separated by a "
            f"single _ (e.g. red_fox)"
        )
    run_dir = args.run.resolve()
    if not run_dir.is_dir():
        raise FileNotFoundError(f"run folder not found: {run_dir}")
    if missing := [name for name in RUN_FILES if not (run_dir / name).is_file()]:
        raise FileNotFoundError(
            f"{run_dir} is not a finished run of evaluate.py or train.py: "
            f"missing {missing}"
        )
    # Unresolved: only split.path has a ${hydra:...} interpolation, and it is not read.
    cfg = OmegaConf.load(run_dir / ".hydra/config.yaml")
    run_metrics = json.loads((run_dir / "metrics.json").read_text())
    checkpoint_name = run_metrics.get("checkpoint")
    if checkpoint_name and not (run_dir / checkpoint_name).is_file():
        raise FileNotFoundError(
            f"metrics.json names the checkpoint {checkpoint_name}, which is not in "
            f"{run_dir}"
        )
    created = datetime.now(UTC)
    out_path = (
        args.out
        or Path("submissions") / f"{args.team}_{created:%Y-%m-%d}_submission.zip"
    ).resolve()
    log.info("run %s, checkpoint %s", run_dir, checkpoint_name or "none")

    # --- Code: the files of src/rppgkit/ imported by the run's `_target_`s and their
    # imports. Classes are imported, not built, so no data or GPU is touched; an
    # import inside a function body is not seen.
    targets = find_targets(OmegaConf.to_container(cfg, resolve=False))
    for target in sorted(targets):
        get_object(target)
    code_paths = set()
    for module in list(sys.modules.values()):
        module_file = getattr(module, "__file__", None)
        if module_file is None:
            continue
        path = Path(module_file).resolve()
        if path.is_relative_to(PACKAGE_DIR):
            code_paths.add(path)
    log.info(
        "%d targets import %d files of src/rppgkit/", len(targets), len(code_paths)
    )

    # --- Files: archive name -> source; code under code/, the run under run/.
    sources = {}
    for path in sorted(code_paths):
        sources[f"code/{path.relative_to(REPO_ROOT)}"] = path
    sources["code/pyproject.toml"] = REPO_ROOT / "pyproject.toml"
    sources["code/uv.lock"] = REPO_ROOT / "uv.lock"
    for name in RUN_FILES:
        sources[f"run/{name}"] = run_dir / name
    if checkpoint_name:
        sources[f"run/{checkpoint_name}"] = run_dir / checkpoint_name

    # --- Manifest: what the lab needs to check and run the submission.
    file_hashes = {}
    for name, path in sources.items():
        file_hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = {
        "team": args.team,
        "created": created.isoformat(timespec="seconds"),
        "run": str(run_dir),
        "checkpoint": checkpoint_name,
        "python": platform.python_version(),
        "metrics": run_metrics["metrics"],
        "files": file_hashes,
    }

    # --- Results: the zip, everything under <team>/; written to a temporary file
    # first, so an interrupted run leaves no half-written zip. Overwrites a zip of
    # the same team and day.
    out_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = out_path.with_name(f"{out_path.name}.tmp")
    with zipfile.ZipFile(temp_path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{args.team}/SUBMISSION.yaml", OmegaConf.to_yaml(manifest))
        for name, path in sources.items():
            archive.write(path, f"{args.team}/{name}")
    temp_path.replace(out_path)
    log.info("submission written: %s (%d files)", out_path, len(sources) + 1)


if __name__ == "__main__":
    main()
