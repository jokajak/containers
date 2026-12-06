#!/usr/bin/env python3
"""Helpers shared by the image workflows.

Every app lives in apps/<name>/ and declares the same metadata.yaml schema:

    name: <directory name>        required, must equal the directory name
    version: <declared version>   required, must be a valid Docker tag
    smoke: [<argv>, ...]          required, command run inside the image

Dockerfile pins must contain every component of the declared version (a
trailing "-<digits>" image revision is ignored), so the declared version and
the Dockerfile inputs cannot drift apart.

Subcommands:
    validate [--app NAME] [--version V]   validate one or all apps
    matrix                                build the release matrix from env
                                          (EVENT_NAME, APP_INPUT, CHANGED_APPS)
    tags --image REF --version V         print full image references
    smoke --app NAME --image REF --platform linux/amd64
                                          run the smoke command in the image
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]

APP_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
DOCKER_TAG_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")
STABLE_SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
REVISION_SUFFIX_RE = re.compile(r"-\d+$")
ALLOWED_KEYS = {"name", "version", "smoke"}
PLATFORM_RE = re.compile(r"^linux/(amd64|arm64)$")


class AppError(Exception):
    pass


def list_app_names(root=ROOT):
    apps = root / "apps"
    if not apps.is_dir():
        return []
    return sorted(p.name for p in apps.iterdir() if p.is_dir())


def app_dir(root, name):
    # The name is checked before it is joined to a path, so "../" cannot escape apps/.
    if not isinstance(name, str) or not APP_NAME_RE.match(name):
        raise AppError(f"invalid app name {name!r}")
    return root / "apps" / name


def load_metadata(root, name):
    path = app_dir(root, name) / "metadata.yaml"
    if not path.is_file():
        raise AppError(f"{name}: missing apps/{name}/metadata.yaml")
    try:
        data = yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        raise AppError(f"{name}: invalid YAML in metadata.yaml: {exc}")
    if not isinstance(data, dict):
        raise AppError(f"{name}: metadata.yaml must be a mapping")
    return data


def pinned_components(version):
    """Split a declared version into the upstream pieces the Dockerfile must pin."""
    return [REVISION_SUFFIX_RE.sub("", part) for part in version.split("_")]


def _mentions(text, token):
    return (
        re.search(r"(?<![\w.])" + re.escape(token) + r"(?![\w.]*\w)", text)
        is not None
    )


def validate_app(root, name):
    """Return a list of human readable problems; an empty list means the app is valid."""
    try:
        directory = app_dir(root, name)
    except AppError as exc:
        return [str(exc)]
    if not directory.is_dir():
        return [f"{name}: no such app directory"]

    errors = []
    if (directory / "metadata.json").exists():
        errors.append("metadata.json is not supported; use metadata.yaml")
    if (directory / "ci").exists():
        errors.append("ci/ scripts are not supported; declare the version in metadata.yaml")
    dockerfile = directory / "Dockerfile"
    if not dockerfile.is_file():
        errors.append("missing Dockerfile")

    try:
        meta = load_metadata(root, name)
    except AppError as exc:
        return errors + [str(exc)]

    unknown = sorted(set(meta) - ALLOWED_KEYS)
    missing = sorted(ALLOWED_KEYS - set(meta))
    if unknown:
        errors.append(f"unknown metadata keys: {', '.join(unknown)}")
    if missing:
        errors.append(f"missing metadata keys: {', '.join(missing)}")

    if meta.get("name") != name:
        errors.append(f"name {meta.get('name')!r} must equal directory name {name!r}")

    version = meta.get("version")
    version_ok = isinstance(version, str) and DOCKER_TAG_RE.match(version) is not None
    if not version_ok:
        errors.append(f"version {version!r} is not a valid Docker tag")

    smoke = meta.get("smoke")
    if not (
        isinstance(smoke, list)
        and smoke
        and all(isinstance(arg, str) and arg for arg in smoke)
    ):
        errors.append("smoke must be a non-empty list of non-empty strings")

    if version_ok and dockerfile.is_file():
        text = dockerfile.read_text()
        for token in pinned_components(version):
            if not _mentions(text, token):
                errors.append(f"Dockerfile does not pin version component {token!r}")
    return errors


def check_app(root, name):
    errors = validate_app(root, name)
    if errors:
        raise AppError(f"{name}: " + "; ".join(errors))


def image_tags(version):
    """Tags for a version: the exact version, plus major/minor aliases for stable semver only."""
    tags = [version]
    match = STABLE_SEMVER_RE.match(version)
    if match:
        major, minor, _patch = match.groups()
        tags += [f"{major}.{minor}", major]
    tags.append("rolling")
    for tag in tags:
        if not DOCKER_TAG_RE.match(tag):
            raise AppError(f"generated tag {tag!r} is not a valid Docker tag")
    return list(dict.fromkeys(tags))


def build_matrix(root, event, app_input, changed):
    names = []
    if event == "workflow_dispatch":
        names = [n for n in (app_input or "").split() if n]
        if not names:
            raise AppError("no app selected")
        for name in names:
            if not (app_dir(root, name)).is_dir():
                raise AppError(f"unknown app {name!r}")
    else:
        for token in (changed or "").split():
            name = token.removeprefix("apps/").split("/")[0]
            if not APP_NAME_RE.match(name):
                raise AppError(f"changed path {token!r} is not an app")
            if not (root / "apps" / name).is_dir():
                print(f"::notice::{name} was deleted; nothing to build", file=sys.stderr)
                continue
            if name not in names:
                names.append(name)

    include = []
    for name in names:
        check_app(root, name)
        include.append({"app": name, "version": load_metadata(root, name)["version"]})
    return {"include": include}


def write_output(key, value):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as handle:
            handle.write(f"{key}={value}\n")
    else:
        print(f"{key}={value}")


def run_smoke(root, app, image, platform):
    if not PLATFORM_RE.match(platform):
        raise AppError(f"unsupported platform {platform!r}")
    check_app(root, app)
    argv = load_metadata(root, app)["smoke"]

    inspect = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Os}}/{{.Architecture}}", image],
        capture_output=True,
        text=True,
        check=True,
    )
    actual = inspect.stdout.strip()
    if actual != platform:
        raise AppError(f"image is {actual}, expected {platform}")

    subprocess.run(
        ["docker", "run", "--rm", "--pull", "never", "--platform", platform,
         "--entrypoint", "", image, *argv],
        check=True,
        timeout=300,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("validate")
    p.add_argument("--app")
    p.add_argument("--version")

    sub.add_parser("matrix")

    p = sub.add_parser("tags")
    p.add_argument("--image", required=True)
    p.add_argument("--version", required=True)

    p = sub.add_parser("smoke")
    p.add_argument("--app", required=True)
    p.add_argument("--image", required=True)
    p.add_argument("--platform", required=True)

    args = parser.parse_args(argv)
    root = args.root

    try:
        if args.command == "validate":
            names = [args.app] if args.app else list_app_names(root)
            if not names:
                raise AppError("no apps found")
            problems = []
            for name in names:
                problems += validate_app(root, name)
                if args.version and not problems:
                    if load_metadata(root, name).get("version") != args.version:
                        problems.append(f"{name}: requested version {args.version!r} does not match metadata.yaml")
            if problems:
                raise AppError("\n".join(problems))
            print(f"validated {len(names)} app(s)")

        elif args.command == "matrix":
            import json

            matrix = build_matrix(
                root,
                os.environ.get("EVENT_NAME", ""),
                os.environ.get("APP_INPUT", ""),
                os.environ.get("CHANGED_APPS", ""),
            )
            write_output("matrix", json.dumps(matrix, separators=(",", ":")))
            write_output("count", len(matrix["include"]))

        elif args.command == "tags":
            for tag in image_tags(args.version):
                print(f"{args.image}:{tag}")

        elif args.command == "smoke":
            run_smoke(root, args.app, args.image, args.platform)

    except (AppError, subprocess.SubprocessError) as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
