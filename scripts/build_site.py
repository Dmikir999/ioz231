"""Build immutable frontend assets; never change source or schedule data."""
from pathlib import Path
import hashlib
import shutil

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / 'docs'
SITE = ROOT / '_site'


def build():
    files = sorted(p for p in DOCS.rglob('*') if p.is_file() and p.name != 'schedule.json')
    digest = hashlib.sha256()
    for path in files:
        digest.update(str(path.relative_to(DOCS)).encode())
        digest.update(b'\0')
        digest.update(path.read_bytes())
    version = digest.hexdigest()[:16]
    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(DOCS, SITE)
    assets = SITE / 'assets'
    versioned = assets / version
    versioned.mkdir()
    for item in list(assets.iterdir()):
        if item != versioned:
            item.rename(versioned / item.name)
    index = SITE / 'index.html'
    html = index.read_text(encoding='utf-8')
    html = html.replace('name="app-build" content="dev"', f'name="app-build" content="{version}"')
    html = html.replace('./assets/styles.css', f'./assets/{version}/styles.css')
    html = html.replace('./assets/app.mjs', f'./assets/{version}/app.mjs')
    index.write_text(html, encoding='utf-8')
    print(f'Built frontend {version}')


if __name__ == '__main__':
    build()
