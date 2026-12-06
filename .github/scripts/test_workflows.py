"""Lint checks for the GitHub workflows: no shell/script interpolation and scoped write permissions."""

import glob
import os
import re
import sys
import unittest

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOWS = os.path.join(HERE, "..", "workflows")
EXPRESSION = re.compile(r"\$\{\{.*?\}\}", re.S)
WRITE_SCOPES = ("packages", "id-token")


def load_workflows():
    result = {}
    for path in sorted(glob.glob(os.path.join(WORKFLOWS, "*.y*ml"))):
        with open(path) as handle:
            result[os.path.basename(path)] = yaml.safe_load(handle)
    return result


def script_bodies(workflow):
    """Yield (job, step_name, text) for every block that runs as shell or JavaScript."""
    for job_name, job in (workflow.get("jobs") or {}).items():
        for step in job.get("steps") or []:
            name = step.get("name", step.get("uses", "?"))
            if "run" in step:
                yield job_name, name, step["run"]
            if "script" in (step.get("with") or {}):
                yield job_name, name, step["with"]["script"]


class WorkflowLintTest(unittest.TestCase):
    def setUp(self):
        self.workflows = load_workflows()

    def test_workflows_are_present(self):
        self.assertIn("release.yaml", self.workflows)
        self.assertIn("image-build-action.yaml", self.workflows)
        self.assertIn("image-publish-action.yaml", self.workflows)

    def test_no_expressions_inside_shell_or_script(self):
        # Values from dispatch inputs, changed files, app names or versions must reach
        # scripts through env: and be quoted there, never interpolated into the script text.
        for filename, workflow in self.workflows.items():
            for job, step, text in script_bodies(workflow):
                with self.subTest(workflow=filename, job=job, step=step):
                    self.assertIsNone(EXPRESSION.search(text), f"expression in script: {text[:120]!r}")

    def test_write_permissions_only_on_publish_jobs(self):
        for filename, workflow in self.workflows.items():
            for job_name, job in (workflow.get("jobs") or {}).items():
                perms = job.get("permissions") or {}
                if not isinstance(perms, dict):
                    continue
                for scope in WRITE_SCOPES:
                    if perms.get(scope) == "write":
                        with self.subTest(workflow=filename, job=job_name):
                            self.assertIn(job_name, ("publish", "push", "manifest"),
                                          f"{scope}: write granted to {job_name}")

    def test_top_level_permissions_are_read_only(self):
        for filename in ("release.yaml", "image-build-action.yaml", "image-publish-action.yaml"):
            with self.subTest(workflow=filename):
                perms = self.workflows[filename].get("permissions")
                self.assertIsInstance(perms, dict, "workflow must declare top-level permissions")
                self.assertNotIn("write", perms.values())

    def test_status_job_depends_on_metadata_and_publish(self):
        needs = self.workflows["release.yaml"]["jobs"]["status"]["needs"]
        for job in ("changed", "build", "publish"):
            self.assertIn(job, needs)

    def test_scripts_referenced_by_workflows_exist(self):
        for filename, workflow in self.workflows.items():
            for job, step, text in script_bodies(workflow):
                for match in re.finditer(r"\.github/scripts/([\w.-]+)", text):
                    with self.subTest(workflow=filename, step=step):
                        self.assertTrue(os.path.exists(os.path.join(HERE, match.group(1))))


if __name__ == "__main__":
    unittest.main()
