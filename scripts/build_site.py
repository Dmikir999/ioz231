"""Build immutable frontend assets; never change source or schedule data."""
from pathlib import Path
import hashlib
import json
import re
import shutil

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / 'docs'
SITE = ROOT / '_site'


def build():
    files = sorted(p for p in DOCS.rglob('*') if p.is_file() and p.name != 'schedule.json' and p.parent != DOCS / 'schedules')
    digest = hashlib.sha256()
    digest.update(Path(__file__).read_bytes())
    for path in files:
        digest.update(str(path.relative_to(DOCS)).encode())
        digest.update(b'\0')
        digest.update(path.read_bytes())
    version = digest.hexdigest()[:16]
    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(DOCS, SITE)
    # A tiny publication marker avoids downloading unchanged schedules every minute.
    published = {}
    for path in [SITE / 'schedule.json', *sorted((SITE / 'schedules').glob('*.json'))]:
        if path.is_file():
            doc = json.loads(path.read_bytes())
            published[doc['group']] = doc['checked_at']
    (SITE / 'published.json').write_text(json.dumps(published, ensure_ascii=False), encoding='utf-8')
    assets = SITE / 'assets'
    versioned = assets / version
    shutil.copytree(DOCS / 'assets', versioned)
    index = SITE / 'index.html'
    html = index.read_text(encoding='utf-8')
    html = html.replace('name="app-build" content="dev"', f'name="app-build" content="{version}"')
    # Match the exact cache key used by the offline shell, including on cold reload.
    html = re.sub(r'\./assets/styles\.css(?:\?v=[^"\s<>]+)?(?=")', f'./assets/{version}/styles.css', html)
    install = SITE / 'mgpu-install.js'
    if install.exists():
        install.write_text(install.read_text(encoding='utf-8').replace(
            './assets/install-art.svg', f'./assets/{version}/install-art.svg'), encoding='utf-8')
    # Discover the module graph while parsing the head, before the entry point arrives.
    hints = [f'<link rel="modulepreload" href="./assets/{version}/{module.name}">'
             for module in sorted(versioned.glob('*.mjs'))]
    html = html.replace('</head>', '\n'.join(hints) + '\n</head>', 1)
    html = html.replace('./assets/app.mjs', f'./assets/{version}/app.mjs')
    html = re.sub(r'\./mgpu-install\.js(?:\?v=[^"\s<>]+)?(?=")', f'./mgpu-install.js?v={version}', html)
    index.write_text(html, encoding='utf-8')
    shell=['./index.html', f'./mgpu-install.js?v={version}']
    shell.extend('./'+str(p.relative_to(SITE)) for p in sorted(versioned.rglob('*')) if p.is_file())
    icon_links = re.findall(r'href="(\./(?:manifest\.webmanifest|apple-touch-icon[^"?]*\.png|favicon[^"?]*\.(?:png|ico))\?v=[^"\s]+)"', html)
    for url in tuple(icon_links):
        if url.startswith('./manifest.webmanifest?'):
            manifest = json.loads((SITE / 'manifest.webmanifest').read_text(encoding='utf-8'))
            icon_links.append(url.replace('manifest.webmanifest', 'manifest.json', 1))
            icon_links.extend(icon['src'] for icon in manifest['icons'])
    for url in dict.fromkeys(icon_links):
        if not (SITE / url.partition('?')[0]).is_file():
            raise FileNotFoundError(f'Missing icon or manifest: {url}')
        shell.append(url)
    worker = SITE / 'sw.js'
    worker.write_text(worker.read_text(encoding='utf-8').replace('__BUILD__',version).replace('__SHELL__',json.dumps(shell)),encoding='utf-8')
    print(f'Built frontend {version}')


if __name__ == '__main__':
    build()
