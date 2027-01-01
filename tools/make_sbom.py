"""Write the Software Bill of Materials: claude/main/sbom.cdx.json (CycloneDX 1.6) and claude/main/sbom.md.

Usage: python tools/make_sbom.py ODOO_FOLDER

Run it with the Python of an installation that has all requirements. The versions listed are those installed there.
"""
import ast
import json
import re
import sys
import uuid
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).parent.parent
TARGET = ROOT / 'claude/main'
# Called by our code, but brought by every Odoo installation.
PLATFORM = ['requests', 'pillow', 'pypdf2', 'reportlab', 'markupsafe', 'python-stdnum']
# An SPDX expression of well-known licences.
SPDX = r'(MIT|Apache-2\.0|BSD-[23]-Clause|PSF-2\.0|MPL-2\.0|ISC| OR | AND )+'
# Packages that do not state their licence as an SPDX expression.
LICENCES = {
    'chardet': 'LGPL-2.1-or-later',
    'idna': 'BSD-3-Clause',
    'pillow': 'HPND',
    'pypdf2': 'BSD-3-Clause',
    'pypdfium2': 'BSD-3-Clause AND Apache-2.0',
    'python-stdnum': 'LGPL-2.1-or-later',
    'reportlab': 'BSD-3-Clause',
    'requests': 'Apache-2.0',
    'urllib3': 'MIT',
}


def normalize(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def direct_requirements():
    lines = (ROOT / 'requirements.txt').read_text().splitlines()
    return [normalize(re.match(r'[\w.-]+', line)[0]) for line in lines if line and not line.startswith('#')]


def collect(names):
    """Return the installed packages with everything they need: name -> (version, licence, needed packages)."""
    result = {}
    queue = list(names)
    while queue:
        name = queue.pop()
        if name in result:
            continue
        distribution = metadata.distribution(name)
        needed = []
        for requirement in distribution.requires or []:
            needed_name = normalize(re.match(r'[\w.-]+', requirement)[0])
            if 'extra ==' in requirement:
                continue
            try:
                metadata.distribution(needed_name)
            except metadata.PackageNotFoundError:
                continue
            needed.append(needed_name)
        stated = distribution.metadata.get('License-Expression') or distribution.metadata.get('License') or ''
        licence = LICENCES.get(name) or (stated if re.fullmatch(SPDX, stated) else None)
        if not licence:
            sys.exit(f"The licence of {name} is unknown. Look it up and add it to LICENCES.")
        result[name] = (distribution.version, licence, sorted(set(needed)))
        queue += needed
    return result


def read_modules():
    for path in sorted(ROOT.glob('krafikov_*/__manifest__.py')):
        yield path.parent.name, ast.literal_eval(path.read_text())


def library(name, version, licence, scope):
    purl = f'pkg:pypi/{name}@{version}'
    return {
        'type': 'library', 'bom-ref': purl, 'name': name, 'version': version, 'scope': 'required',
        'licenses': [{'expression': licence}], 'purl': purl,
        'properties': [{'name': 'krafikov:origin', 'value': scope}],
    }


def main(odoo):
    added = collect(direct_requirements())
    platform = {name: value for name, value in collect(PLATFORM).items() if name not in added}
    release = re.search(r'version_info = \((\d+), (\d+)', (odoo / 'odoo/release.py').read_text())
    odoo_ref = f'pkg:github/odoo/odoo@{release[1]}.{release[2]}'
    modules = dict(read_modules())
    product_ref = 'krafikov-odoo-modules'
    components = [
        {
            'type': 'application', 'bom-ref': name, 'name': name, 'version': manifest['version'],
            'description': manifest['summary'], 'licenses': [{'license': {'name': 'Proprietary, see LICENSE'}}],
            'properties': [{'name': 'krafikov:origin', 'value': 'own code'}],
        } for name, manifest in modules.items()
    ]
    components.append({
        'type': 'framework', 'bom-ref': odoo_ref, 'name': 'Odoo Community', 'version': f'{release[1]}.{release[2]}',
        'scope': 'required', 'licenses': [{'expression': 'LGPL-3.0-only'}], 'purl': odoo_ref,
        'properties': [{'name': 'krafikov:origin', 'value': 'platform'}],
    })
    for packages, scope in ((added, 'added'), (platform, 'platform')):
        components += [library(name, *values[:2], scope) for name, values in sorted(packages.items())]
    references = {name: f'pkg:pypi/{name}@{values[0]}' for name, values in (added | platform).items()}
    dependencies = [{'ref': product_ref, 'dependsOn': list(modules)}]
    dependencies += [{
        'ref': name,
        'dependsOn': [
            *(other for other in manifest['depends'] if other in modules), odoo_ref,
            *(references[normalize(library_name)]
              for library_name in manifest.get('external_dependencies', {}).get('python', [])),
        ],
    } for name, manifest in modules.items()]
    dependencies.append({'ref': odoo_ref, 'dependsOn': [references[name] for name in PLATFORM]})
    dependencies += [
        {'ref': references[name], 'dependsOn': [references[other] for other in values[2]]}
        for name, values in sorted((added | platform).items())
    ]
    now = datetime.now(UTC)
    bom = {
        '$schema': 'http://cyclonedx.org/schema/bom-1.6.schema.json',
        'bomFormat': 'CycloneDX', 'specVersion': '1.6', 'serialNumber': f'urn:uuid:{uuid.uuid4()}', 'version': 1,
        'metadata': {
            'timestamp': now.strftime('%Y-%m-%dT%H:%M:%SZ'),
            'component': {
                'type': 'application', 'bom-ref': product_ref, 'name': product_ref,
                'version': modules['krafikov_account_bill_agent']['version'],
            },
        },
        'components': components, 'dependencies': dependencies,
    }
    (TARGET / 'sbom.cdx.json').write_text(json.dumps(bom, indent=2, ensure_ascii=False) + '\n')

    def table(packages):
        rows = [f'| `{name}` | {version} | {licence} |' for name, (version, licence, _needs) in sorted(packages.items())]
        return '\n'.join(['| Library | Version | Licence |', '|---|---|---|', *rows])

    (TARGET / 'sbom.md').write_text(f"""# Software Bill of Materials

Generated on {now:%Y-%m-%d} by `tools/make_sbom.py`; do not edit by hand. The machine-readable version in the CycloneDX 1.6 format is [sbom.cdx.json](sbom.cdx.json).

The versions are those of the installation in which the tests ran (Python {sys.version_info.major}.{sys.version_info.minor}). Another installation can have other versions within the ranges of `requirements.txt`.

## Own code

| Module | Version | Licence |
|---|---|---|
{chr(10).join(f"| `{name}` | {manifest['version']} | Proprietary, see `LICENSE` |" for name, manifest in modules.items())}

No code of others is included. The libraries below are installed separately.

## Libraries added to Odoo

Required directly: {', '.join(f'`{name}`' for name in direct_requirements())}. The others are needed by these. `pypdfium2` contains PDFium (BSD-3-Clause and Apache-2.0) with its own components under permissive licences, listed in the `licenses` folder of the package.

{table(added)}

## Platform

Odoo Community {release[1]}.{release[2]} (LGPL-3.0), and these libraries of every Odoo installation that our code calls, with what they need. Odoo itself needs more; see its `requirements.txt`.

{table(platform)}

The libraries under LGPL are used unmodified and are not distributed with the modules. See [origin of code and libraries](../decisions/code-origin-and-licences.md).

## External services

| Service | When |
|---|---|
| Anthropic API | Only if an administrator selects an external Claude connection and enters a key |
| Any server with the OpenAI-compatible format, including local ones | Only if an administrator enters its address |
| NOWPayments API | Only if the payout module is installed and an administrator tests the connection or switches it to live |
""")


if __name__ == '__main__':
    main(Path(sys.argv[1]))
