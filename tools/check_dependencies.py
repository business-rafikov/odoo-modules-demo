"""Check that every module names in its manifest each module that it uses directly.

Usage: python tools/check_dependencies.py

Found are imports and references to records. A module that is only needed by another one need not be named.
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
USES = re.compile(r"""odoo\.addons\.(\w+)|(?:\bref=|\bref\(|\bgroups=|has_group\(\s*)["'](\w+)\.""")


def find_missing(module):
    """Return pairs (used module, file) that the manifest does not cover. ``base`` is always there."""
    declared = {module.name, 'base', *ast.literal_eval((module / '__manifest__.py').read_text())['depends']}
    for path in sorted(module.rglob('*')):
        # Tests may also use what comes with the dependencies, such as the messages of Odoo.
        if path.suffix in ('.py', '.xml') and 'tests' not in path.relative_to(module).parts:
            for names in USES.findall(path.read_text()):
                name = ''.join(names)
                if name not in declared:
                    yield name, path.relative_to(ROOT)


def main():
    missing = {
        (module.name, *use)
        for module in ROOT.glob('krafikov_*') if (module / '__manifest__.py').exists()
        for use in find_missing(module)
    }
    for module, name, path in sorted(missing):
        print(f'{module} does not name {name}, used in {path}')
    print(f'{len(missing)} missing dependencies')
    return bool(missing)


if __name__ == '__main__':
    sys.exit(main())
