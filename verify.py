"""Clean Windows verification. Never install into the working tree or use its .env."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent


def stage(root):
    files = ["index.html", "package.json", "package-lock.json", "tsconfig.json", "vite.config.ts",
             "pyproject.toml", "requirements.txt", "launch_demo.py",
             "evaluation/provisional_marathi_dataset.jsonl", "evaluation/fictional_example.jsonl",
             "evaluation/pilot_scripts.csv", "evaluation/pilot.schema.json"]
    for folder, patterns in {"src": ("*.ts", "*.tsx", "*.css"), "app": ("*.py",),
                             "evaluation": ("*.py",), "tests": ("*.py", "*.cjs")}.items():
        for pattern in patterns:
            files.extend(p.relative_to(ROOT) for p in (ROOT/folder).glob(pattern))
    for name in files:
        source = ROOT/name
        if source.is_symlink() or not source.resolve().is_relative_to(ROOT):
            raise ValueError("Refusing linked input")
        (root/name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source, root/name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline-wheels", type=Path, help="Use local wheels and npm cache only")
    args = parser.parse_args()
    if os.name != "nt" or not (3, 12) <= sys.version_info[:2] <= (3, 14):
        parser.error("Use Windows with Python 3.12–3.14")
    for name in ("node", "npm.cmd", "ffmpeg"):
        if not shutil.which(name):
            parser.error(f"{name} required on PATH")
    with tempfile.TemporaryDirectory(prefix="mr8-") as tmp:
        root = Path(tmp)
        stage(root)
        env = {k:v for k,v in os.environ.items() if not k.upper().startswith(
            ("MEDISCRIBE_", "HF_", "VITE_", "MR_", "PHASE", "PYTHON", "NODE_PATH", "VIRTUAL_ENV"))}
        env.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", VITE_API_URL="http://127.0.0.1:8000",
                   PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", PIP_DISABLE_PIP_VERSION_CHECK="1",
                   MEDISCRIBE_DEVICE="cpu", MEDISCRIBE_DEMO_MODE="true")
        def run(*command):
            print("+", Path(command[0]).name, *command[1:], flush=True)
            subprocess.run(command, cwd=root, env=env, check=True)

        run(sys.executable, "-m", "venv", ".venv")
        py = root/".venv/Scripts/python.exe"
        npm = shutil.which("npm.cmd")
        run(py, "--version")
        run("node", "--version")
        run(npm, "--version")
        wheels = ["--no-index", "--find-links", str(args.offline_wheels.resolve())] if args.offline_wheels else []
        run(py, "-m", "pip", "install", "--only-binary=:all:", *wheels, "-r", "requirements.txt")
        run(py, "-m", "pip", "check")
        run(npm, "ci", "--offline" if wheels else "--prefer-offline", "--no-audit", "--no-fund")
        run(npm, "run", "build")
        run(py, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider")
        run(py, "-m", "tests.benchmark_demo")
        run(py, "tests/browser_phase6.py")
        print("Clean verification passed.", flush=True)


if __name__ == "__main__":
    main()
