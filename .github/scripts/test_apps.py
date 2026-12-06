"""Regression tests for apps.py: every app in the repo, dispatch and push matrices, tags."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import apps  # noqa: E402

ROOT = apps.ROOT


def make_app(root, name, metadata, dockerfile="FROM scratch\nARG VERSION=1.0.0\n"):
    directory = root / "apps" / name
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "Dockerfile").write_text(dockerfile)
    (directory / "metadata.yaml").write_text(metadata)
    return directory


GOOD_META = 'name: "{name}"\nversion: "{version}"\nsmoke:\n  - "true"\n'


class RepoAppsTest(unittest.TestCase):
    def test_every_repo_app_is_valid(self):
        names = apps.list_app_names(ROOT)
        self.assertTrue(names, "expected at least one app under apps/")
        for name in names:
            with self.subTest(app=name):
                self.assertEqual(apps.validate_app(ROOT, name), [])

    def test_dispatch_builds_each_app_with_its_declared_version(self):
        for name in apps.list_app_names(ROOT):
            with self.subTest(app=name):
                matrix = apps.build_matrix(ROOT, "workflow_dispatch", name, "")
                version = apps.load_metadata(ROOT, name)["version"]
                self.assertEqual(matrix, {"include": [{"app": name, "version": version}]})

    def test_dispatch_accepts_several_apps(self):
        names = apps.list_app_names(ROOT)
        matrix = apps.build_matrix(ROOT, "workflow_dispatch", " ".join(names), "")
        self.assertEqual([e["app"] for e in matrix["include"]], names)

    def test_dispatch_rejects_bad_names(self):
        for bad in ["does-not-exist", "../metadata", "apps/geyser-mc", "Geyser-MC", "a;echo", "$(id)"]:
            with self.subTest(app=bad):
                with self.assertRaises(apps.AppError):
                    apps.build_matrix(ROOT, "workflow_dispatch", bad, "")

    def test_dispatch_requires_an_app(self):
        with self.assertRaises(apps.AppError):
            apps.build_matrix(ROOT, "workflow_dispatch", "  ", "")

    def test_push_builds_changed_apps_and_skips_deleted_ones(self):
        names = apps.list_app_names(ROOT)
        changed = " ".join(["apps/" + names[0] + "/README.md", "apps/deleted-app/metadata.yaml"])
        matrix = apps.build_matrix(ROOT, "push", "", changed)
        self.assertEqual([e["app"] for e in matrix["include"]], [names[0]])

    def test_push_with_no_changed_apps_gives_empty_matrix(self):
        matrix = apps.build_matrix(ROOT, "push", "", "")
        self.assertEqual(matrix, {"include": []})

    def test_push_rejects_unsafe_changed_names(self):
        with self.assertRaises(apps.AppError):
            apps.build_matrix(ROOT, "push", "", "apps/../../etc")


class ValidationTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_valid_fixture(self):
        make_app(self.root, "demo", GOOD_META.format(name="demo", version="1.2.3"),
                 dockerfile="FROM x\nARG VERSION=1.2.3\n")
        self.assertEqual(apps.validate_app(self.root, "demo"), [])

    def test_rejects_name_mismatch(self):
        make_app(self.root, "demo", GOOD_META.format(name="other", version="1.2.3"),
                 dockerfile="ARG VERSION=1.2.3\n")
        self.assertTrue(any("must equal directory" in e for e in apps.validate_app(self.root, "demo")))

    def test_rejects_invalid_docker_tag_version(self):
        for version in ["1.0+build", "-leading", "has space", "x" * 129]:
            with self.subTest(version=version):
                make_app(self.root, "demo", GOOD_META.format(name="demo", version=version))
                errors = apps.validate_app(self.root, "demo")
                self.assertTrue(any("not a valid Docker tag" in e for e in errors), errors)

    def test_rejects_unknown_and_missing_keys(self):
        make_app(self.root, "demo", 'name: "demo"\nversion: "1.0.0"\nchannels: []\n')
        errors = apps.validate_app(self.root, "demo")
        self.assertTrue(any("unknown metadata keys: channels" in e for e in errors), errors)
        self.assertTrue(any("missing metadata keys: smoke" in e for e in errors), errors)

    def test_rejects_legacy_layouts(self):
        directory = make_app(self.root, "demo", GOOD_META.format(name="demo", version="1.0.0"),
                             dockerfile="ARG VERSION=1.0.0\n")
        (directory / "ci").mkdir()
        (directory / "metadata.json").write_text("{}")
        errors = apps.validate_app(self.root, "demo")
        self.assertTrue(any("ci/" in e for e in errors), errors)
        self.assertTrue(any("metadata.json" in e for e in errors), errors)

    def test_rejects_dockerfile_that_does_not_pin_declared_version(self):
        make_app(self.root, "demo", GOOD_META.format(name="demo", version="2.7.0-2"),
                 dockerfile="FROM x\nARG VERSION=2.6.9\n")
        errors = apps.validate_app(self.root, "demo")
        self.assertTrue(any("'2.7.0'" in e for e in errors), errors)

    def test_composite_version_requires_every_component(self):
        make_app(self.root, "demo", GOOD_META.format(name="demo", version="v0.16.0-rc.2_1.7.5_2023.9.0"),
                 dockerfile="FROM ghcr.io/x/runner:v0.16.0-rc.2\nFROM hashicorp/terraform:1.7.5\nARG BW=2023.9.0\n")
        self.assertEqual(apps.validate_app(self.root, "demo"), [])

    def test_version_component_is_not_a_prefix_match(self):
        make_app(self.root, "demo", GOOD_META.format(name="demo", version="1.7.5"),
                 dockerfile="FROM terraform:1.7.50\n")
        self.assertTrue(apps.validate_app(self.root, "demo"))

    def test_rejects_empty_or_bad_smoke(self):
        make_app(self.root, "demo", 'name: "demo"\nversion: "1.0.0"\nsmoke: []\n', dockerfile="ARG VERSION=1.0.0\n")
        self.assertTrue(any("smoke" in e for e in apps.validate_app(self.root, "demo")))

    def test_dispatch_of_invalid_app_in_fixture_fails(self):
        make_app(self.root, "demo", GOOD_META.format(name="demo", version="1.0.0"), dockerfile="ARG VERSION=9\n")
        with self.assertRaises(apps.AppError):
            apps.build_matrix(self.root, "workflow_dispatch", "demo", "")

    def test_push_with_new_directory_missing_metadata_fails(self):
        (self.root / "apps" / "newapp").mkdir(parents=True)
        (self.root / "apps" / "newapp" / "Dockerfile").write_text("FROM scratch\n")
        with self.assertRaises(apps.AppError):
            apps.build_matrix(self.root, "push", "", "newapp")

    def test_matrix_is_json_serialisable(self):
        names = apps.list_app_names(ROOT)
        json.dumps(apps.build_matrix(ROOT, "workflow_dispatch", " ".join(names), ""))


class TagTest(unittest.TestCase):
    def test_stable_semver_gets_aliases(self):
        self.assertEqual(apps.image_tags("1.6.1"), ["1.6.1", "1.6", "1", "rolling"])

    def test_revision_suffix_is_kept_and_not_aliased(self):
        # 2.7.0-2 is a prerelease in semver terms: exact tag only, never 2.7.0 or 2.7.
        self.assertEqual(apps.image_tags("2.7.0-2"), ["2.7.0-2", "rolling"])
        self.assertEqual(apps.image_tags("2023.9.0-2"), ["2023.9.0-2", "rolling"])

    def test_prerelease_gets_no_aliases(self):
        self.assertEqual(apps.image_tags("1.0.0-rc.1"), ["1.0.0-rc.1", "rolling"])

    def test_composite_version_is_not_truncated(self):
        version = "v0.16.0-rc.2_1.7.5_2023.9.0"
        self.assertEqual(apps.image_tags(version), [version, "rolling"])

    def test_v_prefixed_stable_version_gets_no_aliases(self):
        self.assertEqual(apps.image_tags("v1.2.3"), ["v1.2.3", "rolling"])

    def test_generated_tags_are_valid(self):
        for version in ["1.6.1", "2.7.0-2", "v0.16.0-rc.2_1.7.5_2023.9.0"]:
            for tag in apps.image_tags(version):
                self.assertRegex(tag, apps.DOCKER_TAG_RE.pattern)

    def test_tag_command_prints_full_references(self):
        import io
        from contextlib import redirect_stdout

        buffer = io.StringIO()
        with redirect_stdout(buffer):
            apps.main(["--root", str(ROOT), "tags", "--image", "ghcr.io/o/app", "--version", "1.6.1"])
        self.assertEqual(buffer.getvalue().split(), [
            "ghcr.io/o/app:1.6.1", "ghcr.io/o/app:1.6", "ghcr.io/o/app:1", "ghcr.io/o/app:rolling"])


if __name__ == "__main__":
    unittest.main()
