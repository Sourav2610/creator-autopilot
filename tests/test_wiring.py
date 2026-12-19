import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Wiring(unittest.TestCase):
    def test_every_module_function_used_by_make_exists(self):
        """Catches a helper that was deleted or renamed while make.py still calls it."""
        for maker in ['youtube/make.py', 'instagram/make.py']:
            tree = ast.parse((ROOT / maker).read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                    module = {'script': 'youtube/script.py', 'research': 'youtube/research.py',
                              'cinema': 'core/cinema.py', 'host': 'core/host.py', 'media': 'core/media.py',
                              'sound': 'core/sound.py'}.get(node.value.id)
                    if not module or not (ROOT / module).exists():
                        continue
                    names = {n.name for n in ast.parse((ROOT / module).read_text(encoding='utf-8')).body
                             if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
                    names |= {t.id for n in ast.parse((ROOT / module).read_text(encoding='utf-8')).body
                              if isinstance(n, ast.Assign) for target in n.targets for t in ast.walk(target)
                              if isinstance(t, ast.Name)}
                    self.assertIn(node.attr, names, f'{maker} uses {node.value.id}.{node.attr}')
