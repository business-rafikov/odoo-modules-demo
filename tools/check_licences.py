"""Check that every library we add to Odoo may be used by closed-source, commercial software.

Usage: python tools/check_licences.py

Reads requirements.txt and the installed packages, with everything they depend on. An unknown licence is an error.
"""
import re
import sys
from importlib import metadata
from pathlib import Path

ALLOWED = re.compile(r'\b(MIT|BSD|Apache|PSF|ISC|HPND|MPL)\b', re.IGNORECASE)
REFUSED = re.compile(r'\b(A?GPL|LGPL|GNU|SSPL|BUSL|non-?commercial)\b', re.IGNORECASE)


def get_licence(distribution):
    info = distribution.metadata
    classifiers = [value for value in info.get_all('Classifier', []) if value.startswith('License')]
    return ' '.join([info.get('License-Expression') or '', (info.get('License') or '')[:100], *classifiers]).strip()


def main():
    requirements = (Path(__file__).parent.parent / 'requirements.txt').read_text().splitlines()
    queue = [line for line in requirements if line and not line.startswith('#')]
    seen = {}
    while queue:
        requirement = queue.pop()
        name = re.match(r'[\w.-]+', requirement)[0].lower().replace('_', '-')
        if name in seen or 'extra ==' in requirement:
            continue
        try:
            distribution = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            # Only needed on other systems or Python versions.
            if ';' not in requirement:
                seen[name] = 'NOT INSTALLED'
            continue
        seen[name] = get_licence(distribution)
        queue += distribution.requires or []
    bad = [name for name, licence in seen.items() if not ALLOWED.search(licence) or REFUSED.search(licence)]
    for name, licence in sorted(seen.items()):
        print('NOT ALLOWED' if name in bad else 'ok', name, licence, sep=' | ')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
