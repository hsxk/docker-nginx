#!/usr/bin/env python3
"""Fast offline tests for the scheduled NGINX mainline version watcher."""
import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / ".github/scripts/check_nginx_updates.py"
SPEC = importlib.util.spec_from_file_location("check_nginx_updates", SCRIPT)
WATCH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WATCH)


class NginxVersionWatchTests(unittest.TestCase):
    def test_pinned_version_from_real_dockerfile(self):
        dockerfile = (Path(__file__).resolve().parents[1] / "mainline/alpine/Dockerfile").read_text()
        import re

        # The independently pinned official image must match the source version.
        base = re.search(r"^ARG NGINX_FROM_IMAGE=nginx:(\d+)\.(\d+)\.(\d+)-alpine[\d.]+-slim$", dockerfile, re.MULTILINE)
        self.assertIsNotNone(base, "Missing versioned official Alpine slim image")
        self.assertEqual(WATCH.current_version(dockerfile), tuple(map(int, base.groups())))

    def test_parses_single_and_double_digit_patch_versions(self):
        for version, expected in [("1.31.9", (1, 31, 9)), ("1.31.10", (1, 31, 10)), ("1.33.0", (1, 33, 0))]:
            with self.subTest(version=version):
                self.assertEqual(WATCH.current_version(f"ARG NGINX_VERSION={version}\n"), expected)

    def test_mainline_versions_are_ordered_numerically(self):
        releases = [{"tag_name": "release-1.31.9"}, {"tag_name": "release-1.31.10"}]
        self.assertEqual(WATCH.latest_mainline(releases), (1, 31, 10))

    def test_fail_closed_if_version_missing(self):
        with self.assertRaises(ValueError):
            WATCH.current_version("FROM nginx:latest\n")

    def test_ignores_stable_draft_and_prerelease(self):
        releases = [
            {"tag_name": "release-1.30.99"},
            {"tag_name": "release-1.31.9", "prerelease": True},
            {"tag_name": "release-1.33.0", "draft": True},
            {"tag_name": "release-1.31.8"},
            {"tag_name": "not-an-nginx-release"},
        ]
        self.assertEqual(WATCH.latest_mainline(releases), (1, 31, 8))

    def test_newer_mainline_is_detected(self):
        releases = [{"tag_name": "release-1.31.8"}, {"tag_name": "release-1.33.1"}]
        self.assertEqual(WATCH.latest_mainline(releases), (1, 33, 1))

    def test_real_ip_snippet_has_loopback_only_as_default_trust(self):
        import re

        conf = (Path(__file__).resolve().parents[1] /
                "mainline/alpine/files/snippets/real-ip.conf").read_text()
        sources = re.findall(r"^set_real_ip_from\s+([^;]+);", conf, flags=re.MULTILINE)
        self.assertEqual(sources, ["127.0.0.1", "::1"])

    def test_release_can_dispatch_at_tag_and_verify_published_manifest(self):
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/docker-build.yml").read_text()
        self.assertIn("github.event_name == 'workflow_dispatch'", workflow)
        self.assertIn("startsWith(github.ref, 'refs/tags/')", workflow)
        self.assertIn("github.ref == 'refs/heads/main'", workflow)
        self.assertIn("git diff --exit-code", workflow)
        self.assertIn("docker buildx imagetools inspect --raw", workflow)
        self.assertIn('index("amd64") != null and index("arm64") != null', workflow)
        self.assertIn("needs: ci-success", workflow)

    def test_errors_when_upstream_api_has_no_mainline_releases(self):
        with self.assertRaises(ValueError):
            WATCH.latest_mainline([{"tag_name": "release-1.30.8"}])


if __name__ == "__main__":
    unittest.main()
