"""Report passages that our files share with the source code of Odoo.

Usage: python tools/check_originality.py ODOO_FOLDER

Four equal lines in a row are reported, without regard to indentation. Short lines and imports do not count.
"""
import collections
import sys
from pathlib import Path

SUFFIXES = {'.py', '.js', '.xml', '.css', '.scss', '.toml', '.csv'}
LENGTH = 4
ROOT = Path(__file__).parent.parent
# Declarations that Odoo requires in exactly this form.
DECLARATIONS = ('import ', 'from ', '<?xml', '<field name="model">', '<field name="arch"', '<field name="inherit_id"')


def passages(path):
    lines = [
        (number, ' '.join(line.split()))
        for number, line in enumerate(path.read_text(errors='ignore').splitlines(), start=1)
        if len(line.strip()) > 12 and not line.strip().startswith(DECLARATIONS)
    ]
    for index in range(len(lines) - LENGTH + 1):
        yield lines[index][0], tuple(line for _number, line in lines[index:index + LENGTH])


def find_files(folder):
    return (path for path in folder.rglob('*') if path.suffix in SUFFIXES and path.is_file())


def main(odoo):
    ours = collections.defaultdict(list)
    for folder in [*ROOT.glob('krafikov_*'), ROOT / 'tools']:
        for path in find_files(folder):
            for number, passage in passages(path):
                ours[passage].append(f'{path.relative_to(ROOT)}:{number}')
    found = {
        place: path
        for path in find_files(odoo)
        for _number, passage in passages(path) if passage in ours
        for place in ours[passage]
    }
    for place, path in sorted(found.items()):
        print(f'{place} equals a passage of {path}')
    print(f'{len(found)} passages found')
    return bool(found)


if __name__ == '__main__':
    sys.exit(main(Path(sys.argv[1])))
