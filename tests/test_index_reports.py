import unittest

from bot.progress import Progress


class IndexReports(unittest.TestCase):
    def setUp(self):
        self.report = Progress(dict(id=2, channel_id=-1000000000001), "", [])

    def test_all_skipped(self):
        for i in range(5399, 0, -1):
            self.report.record(i, dict(status="skipped_protected", media_type="video"))
        self.report.complete()
        text = self.report.text()
        self.assertIn("Protected 5399", text)
        self.assertIn("Detected 5399 videos", text)
        self.assertIn("No files indexed", text)
        self.assertNotIn("Completed", text)

    def test_mixed(self):
        self.report.record(4, None)
        self.report.record(3, dict(status="skipped_unsupported"))
        self.report.record(2, dict(status="duplicate_skipped", media_type="pdf"))
        self.report.complete()
        self.assertEqual(self.report.status, "Already indexed")
        self.assertIn("No attachment 1", self.report.text())
        self.assertIn("Unsupported format 1", self.report.text())
        self.report.record(1, dict(status="indexed_and_notified", media_type="photo", copied=True))
        self.report.complete()
        self.assertEqual(self.report.status, "Completed")
        self.assertEqual(self.report.copied, 1)
        self.assertEqual(self.report.counts["photo"], 1)
