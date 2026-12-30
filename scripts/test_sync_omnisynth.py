import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "sync", Path(__file__).with_name("sync-omnisynth.py"))
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)

HEAD = "a" * 40
BASE = "b" * 40
RELEASE = {"id": 17, "tag_name": "v0.2.3", "target_commitish": BASE,
           "draft": False, "prerelease": False, "assets": []}
CLI = ("1" * 64, f"{sync.RELEASE_URL}/download/v0.2.3/omnisynth-cli-0.2.3.tar.gz")
ARCHIVE = ("2" * 64, "unused")
CURRENT = {
    sync.FORMULA: (f'  url "{sync.RELEASE_URL}/download/v0.2.2/omnisynth-cli-0.2.2.tar.gz"\n'
                   f'  sha256 "{"3" * 64}"\n'),
    sync.CASK: f'  version "0.2.2"\n  sha256 "{"4" * 64}"\n',
}
PR = {
    "number": 17, "html_url": "https://github.com/omniaura/homebrew-tap/pull/17",
    "state": "open", "draft": False, "user": {"login": sync.BOT},
    "head": {"sha": HEAD, "ref": "release/omnisynth-v0.2.3-" + "3" * 16, "repo": {"full_name": sync.TAP}},
    "base": {"ref": "main"},
}


class TapSyncTest(unittest.TestCase):
    def test_updates_only_release_fields_and_never_downgrades(self):
        updates = sync.package_updates(CURRENT, "0.2.3", CLI, ARCHIVE)
        self.assertEqual({sync.FORMULA, sync.CASK}, set(updates))
        self.assertIn(f'url "{CLI[1]}"', updates[sync.FORMULA])
        self.assertIn(f'sha256 "{CLI[0]}"', updates[sync.FORMULA])
        self.assertIn('version "0.2.3"', updates[sync.CASK])
        self.assertIn(f'sha256 "{ARCHIVE[0]}"', updates[sync.CASK])
        self.assertEqual({}, sync.package_updates(updates, "0.2.3", CLI, ARCHIVE))
        self.assertEqual({}, sync.package_updates(updates, "0.2.2", CLI, ARCHIVE))
        partial = {**CURRENT, sync.FORMULA: updates[sync.FORMULA].replace("0.2.3", "0.2.4")}
        self.assertEqual({sync.CASK: updates[sync.CASK]}, sync.package_updates(partial, "0.2.3", CLI, ARCHIVE))
        with self.assertRaisesRegex(ValueError, "Assets changed for the existing version"):
            sync.package_updates(updates, "0.2.3", ("0" * 64, CLI[1]), ARCHIVE)

    def test_only_current_ditto_verdict_counts(self):
        review = {"state": "APPROVED", "user": {"login": sync.DITTO}, "commit_id": HEAD,
                  "body": f"<!-- ditto-review-verdict:v1:APPROVE:{HEAD} -->"}
        cases = [
            ([review], True),
            ([{**review, "commit_id": BASE}], False),
            ([{**review, "user": {"login": "another-login"}}], False),
            ([{**review, "user": None}], False),
            ([{**review, "body": "Looks good"}], False),
            ([{**review, "body": None}], False),
            ([review, {**review, "state": "CHANGES_REQUESTED"}], False),
            ([{**review, "state": "DISMISSED"}], False),
        ]
        for reviews, expected in cases:
            with self.subTest(reviews=reviews), patch.object(sync, "api", return_value=[reviews]):
                self.assertEqual(expected, sync.has_approval(17, HEAD))

    def test_retries_open_once_and_merge_only_after_approval(self):
        for matches, merge_state, newer, write in [
            ([], False, False, None),
            ([PR], False, False, None),
            ([PR], "CLEAN", True, None),
            ([PR], "CLEAN", False, ("merge", {"sha": HEAD, "merge_method": "squash"})),
            ([PR], "BEHIND", False, ("update-branch", {"expected_head_sha": HEAD})),
        ]:
            with self.subTest(matches=matches, merge_state=merge_state, newer=newer):
                later_release = {**RELEASE, "id": 18} if newer else RELEASE
                responses = [RELEASE, [matches], later_release,
                             {"object": {"sha": BASE}}, {"merged": True, "sha": HEAD}]
                with (
                    patch.object(sync, "api", side_effect=responses) as api,
                    patch.object(sync, "run", return_value=BASE),
                    patch.object(Path, "read_text", lambda path: CURRENT[str(path)]),
                    patch.object(sync, "release_data", return_value=("0.2.3", CLI, ARCHIVE)),
                    patch.object(sync, "verify_head") as verify_head,
                    patch.object(sync, "reviewed_merge_state", return_value=merge_state),
                    patch.object(sync, "open_update", return_value=PR) as open_update,
                ):
                    sync.reconcile(dry_run=False)
                    if matches:
                        verify_head.assert_called_once()
                        open_update.assert_not_called()
                    else:
                        open_update.assert_called_once()
                    writes = [call for call in api.call_args_list if call.kwargs.get("method") == "PUT"]
                    if write:
                        endpoint, data = write
                        self.assertEqual(1, len(writes))
                        self.assertTrue(writes[0].args[0].endswith(f"/{endpoint}"))
                        self.assertEqual(data, writes[0].kwargs["data"])
                    else:
                        self.assertEqual([], writes)

    def test_open_pr_with_no_author_is_ineligible(self):
        with (
            patch.object(sync, "api", side_effect=[RELEASE, [[{**PR, "user": None}]]]),
            patch.object(sync, "run", return_value=BASE),
            patch.object(sync, "release_data", return_value=("0.2.3", CLI, ARCHIVE)),
            patch.object(Path, "read_text", lambda path: CURRENT[str(path)]),
        ):
            with self.assertRaisesRegex(ValueError, "Only automation's same-repository release PR"):
                sync.reconcile(dry_run=False)

    def test_changed_update_uses_a_new_branch_after_an_interrupted_push(self):
        with (
            patch.object(sync, "api", side_effect=[RELEASE, [[]], RELEASE, [[]], RELEASE, [[]]]),
            patch.object(sync, "run", return_value=BASE),
            patch.object(Path, "read_text", lambda path: CURRENT[str(path)]),
            patch.object(sync, "open_update", return_value=PR) as open_update,
        ):
            first = ("0.2.3", CLI, ARCHIVE)
            changed = ("0.2.3", ("5" * 64, CLI[1]), ARCHIVE)
            with patch.object(sync, "release_data", side_effect=[first, first, changed]):
                for _ in range(3):
                    sync.reconcile(dry_run=False)
            branches = [call.args[0] for call in open_update.call_args_list]
            self.assertEqual(branches[0], branches[1])
            self.assertNotEqual(branches[1], branches[2])

    def test_waits_for_the_review_from_a_fresh_main_and_then_stops(self):
        for steps, slept in [([True, True, None], 2), ([None], 0)]:
            with (
                self.subTest(steps=steps),
                patch.object(sync, "reconcile", side_effect=steps) as reconcile,
                patch.object(sync, "run") as run,
                patch.object(sync.time, "sleep") as sleep,
            ):
                sync.sync(dry_run=False)
                self.assertEqual(len(steps), reconcile.call_count)
                self.assertEqual(slept, sleep.call_count)
                self.assertEqual(slept, sum("reset" in call.args for call in run.call_args_list))

    def test_gives_up_waiting_at_the_deadline(self):
        with (
            patch.object(sync, "reconcile", return_value=True) as reconcile,
            patch.object(sync, "run"),
            patch.object(sync.time, "sleep"),
            patch.object(sync.time, "monotonic", side_effect=[0, 1, sync.WAIT_SECONDS]),
        ):
            sync.sync(dry_run=False)
            self.assertEqual(2, reconcile.call_count)


if __name__ == "__main__":
    unittest.main()
