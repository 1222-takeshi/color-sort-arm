import unittest
from pathlib import Path

SEEDS = Path(__file__).parent / "data" / "scene_pack_seeds.txt"


class ScenePackTest(unittest.TestCase):
    def test_seed_list_is_fixed(self):
        # Changing the pack makes earlier batch reports incomparable.
        self.assertEqual(SEEDS.read_text(encoding="utf-8"),
                         "1000\n1002\n1004\n1006\n1008\n")


if __name__ == "__main__":
    unittest.main()
