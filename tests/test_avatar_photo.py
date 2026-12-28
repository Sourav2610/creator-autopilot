"""The daily photo: a flagged scene is tried again, a spent quota stops the run, a wrong face is never used."""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from core import avatar_photo as ap


class Faces:
    def feature(self, image):
        return image

    def same(self, a, b):
        return b


def run(replies):
    """scene() with fake pictures: each reply is a face score, or an error text."""
    asked = []

    def cloudflare(model, pictures, prompt, *rest):
        asked.append(prompt)
        reply = replies[len(asked) - 1]
        if isinstance(reply, str):
            raise RuntimeError(reply)
        return str(reply).encode()
    cv2 = types.SimpleNamespace(imread=lambda path: float(Path(path).read_text()))
    quality = types.SimpleNamespace(_Faces=Faces)
    with tempfile.TemporaryDirectory() as folder, mock.patch.dict(sys.modules, {'cv2': cv2, 'core.quality': quality}), \
            mock.patch('core.quality', quality, create=True), mock.patch.object(ap, '_cloudflare', cloudflare), \
            mock.patch.object(ap, 'refine', lambda image, *rest: (image, image)), \
            mock.patch.object(ap, 'closeups', lambda faces: ([b'x'], [1])):
        out = Path(folder) / 'photo.jpg'
        result = ap.scene('a shirt', 'a park', 'He smiles.', out, 5, log=lambda text: None, tries=min(3, len(replies)))
        return result, out.read_text(), asked


class Photo(unittest.TestCase):
    def test_best_face_wins(self):
        self.assertEqual(run([0.70])[0][2], 0.70)
        self.assertEqual(run([0.65, 0.64])[1], '0.65')

    def test_reference_photos_most_like_the_others_are_chosen(self):
        photos = [(200, v, str(v)) for v in (10, 11, 12, 13, 40)] + [(90, 11.5, 'small')]
        chosen = ap.choose(photos, lambda a, b: -abs(a - b), 3)
        self.assertEqual({p[2] for p in chosen}, {'11', '12', '13'} if chosen[0][1] != 10 else {'10', '11', '12'})
        self.assertNotIn('40', [p[2] for p in chosen])

    def test_flagged_scene_is_asked_again_without_the_pose(self):
        result, _, asked = run(['Your output has been flagged', 0.66])
        self.assertEqual(result[2], 0.66)
        self.assertIn('He smiles.', asked[0])
        self.assertNotIn('He smiles.', asked[1])

    def test_wrong_face_and_spent_quota(self):
        with self.assertRaises(RuntimeError) as caught:
            run([0.4, 0.5, 0.45])
        self.assertNotIsInstance(caught.exception, ap.Spent)
        with self.assertRaises(ap.Spent):
            run(['HTTP 429: daily free allocation used'])
        self.assertEqual(run([0.65, 'HTTP 429'])[0][2], 0.65)


if __name__ == '__main__':
    unittest.main()
