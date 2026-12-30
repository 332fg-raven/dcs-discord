import unittest

import release_notes


def pull(number, title="Title", body=None, labels=(), merged="2027-01-01T00:00:00Z"):
    return {"number": number, "title": title, "body": body, "merged_at": merged,
            "labels": [{"name": name} for name in labels], "user": {"login": "someone"}}


class SummaryTest(unittest.TestCase):
    def test_release_note_section(self):
        body = "Why.\n\n## Release note\n<!-- hint -->\nSetup asks for\nthe folder.\n\n## Testing\nBy hand."
        self.assertEqual(release_notes.summaries(pull(1, body=body)), ["Setup asks for the folder."])

    def test_list_gives_several_entries(self):
        body = "## Release notes\r\n- One\r\n- Two\r\n"
        self.assertEqual(release_notes.summaries(pull(1, body=body)), ["One", "Two"])

    def test_title_if_there_is_no_note(self):
        for body in (None, "Text only", "## Release note\n<!-- nothing written -->\n"):
            self.assertEqual(release_notes.summaries(pull(1, "The title", body)), ["The title"], body)


class NotesTest(unittest.TestCase):
    def test_sections_skips_and_direct_commits(self):
        pulls = {
            "a" * 40: [pull(1, "Fix", labels=["bug"])],
            "b" * 40: [pull(2, "New", labels=["enhancement"])],
            "c" * 40: [pull(2, "New", labels=["enhancement"])],  # listed once
            "d" * 40: [pull(3, "Hidden", labels=["skip-changelog"])],
            "e" * 40: [pull(4, "Still open", merged=None)],
        }
        commits = [(commit, "subject") for commit in pulls]
        self.assertEqual(release_notes.notes(commits, pulls.get),
                         "### Added\n\n- New (#2, @someone)\n\n"
                         "### Fixed\n\n- Fix (#1, @someone)\n\n"
                         "### Other commits\n\n- subject (eeeeeee)")
