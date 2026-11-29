"""Guard against leaking machine paths or changing submitted patch evidence."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from archive_validation_results import checked_patch, clean, save


class EvidenceSafetyTests(unittest.TestCase):
    def test_private_path_variants_are_rejected_without_rewriting_patch(self):
        for path in (b'C:\\Users\\researcher', b'C:\\\\Users\\\\researcher',
                     b'C:/Users/researcher', b'c:/users/researcher'):
            patch = b'+data = "' + path + b'"\r\n'
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, 'private-path'):
                checked_patch(patch, hashlib.sha256(patch).hexdigest())

    def test_changed_patch_is_rejected(self):
        original = b'+return x\r\n'
        with self.assertRaisesRegex(ValueError, 'digest'):
            checked_patch(original.replace(b'\r\n', b'\n'), hashlib.sha256(original).hexdigest())

    def test_safe_patch_preserves_exact_bytes(self):
        patch = b'+return x\r\n'
        self.assertEqual(checked_patch(patch, hashlib.sha256(patch).hexdigest()), patch)

    def test_clip_redaction_preserves_measurements_and_source_hashes(self):
        report = {'cases': [{'clip': r'C:\Users\researcher\frames\tractor',
                             'psnr_loss_db': -0.0002}], 'sha256': 'abc', 'passed': True}
        self.assertEqual(clean(report), {'cases': [{'clip': 'tractor', 'psnr_loss_db': -0.0002}],
                                         'sha256': 'abc', 'passed': True})

    def test_public_json_uses_stable_bytes_for_git_hash_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'report.json'
            save(path, {'passed': True})
            self.assertEqual(path.read_bytes(), b'{\n  "passed": true\n}\n')


if __name__ == '__main__':
    unittest.main()
