import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import build_site


class OfflineBuildTests(unittest.TestCase):
    def test_shell_contains_each_source_asset_once_including_subdirectories(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            docs, site = root / 'docs', root / 'site'
            assets = docs / 'assets'
            (assets / 'icons').mkdir(parents=True)
            (assets / 'app.mjs').write_text('export {}')
            (assets / 'icons' / 'a.svg').write_text('<svg/>')
            (docs / 'index.html').write_text('./assets/app.mjs')
            (docs / 'sw.js').write_text('__SHELL__')
            with patch.multiple(build_site, DOCS=docs, SITE=site):
                build_site.build()
            version_dir = Path((site / 'index.html').read_text()).parent
            shell = json.loads((site / 'sw.js').read_text())
            cached = [path for path in shell if path.startswith('./assets/')]
            expected = {version_dir / 'app.mjs', version_dir / 'icons/a.svg'}
            self.assertEqual(len(cached), len(expected))
            self.assertEqual(set(map(Path, cached)), expected)
            self.assertTrue(all((site / path).is_file() for path in cached))

    def test_install_script_version_matches_offline_shell(self):
        for source in ('./mgpu-install.js?v=17', './mgpu-install.js?v=19', './mgpu-install.js'):
            with self.subTest(source=source), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                docs, site = root / 'docs', root / 'site'
                (docs / 'assets').mkdir(parents=True)
                (docs / 'mgpu-install.js').write_text('/* poster */')
                (docs / 'index.html').write_text(f'<script src="{source}" defer></script>')
                (docs / 'sw.js').write_text('__SHELL__')
                with patch.multiple(build_site, DOCS=docs, SITE=site):
                    build_site.build()
                shell = json.loads((site / 'sw.js').read_text())
                scripts = [p for p in shell if p.startswith('./mgpu-install.js?v=')]
                self.assertEqual(len(scripts), 1)
                self.assertIn(f'src="{scripts[0]}"', (site / 'index.html').read_text())

    def test_exact_offline_urls_and_startup_budget(self):
        import re
        with tempfile.TemporaryDirectory() as temp:
            site = Path(temp) / 'site'
            with patch.object(build_site, 'SITE', site):
                build_site.build()
            html = (site / 'index.html').read_text()
            shell = json.loads(re.search(r'const SHELL=(.*);', (site / 'sw.js').read_text())[1])
            urls = re.findall(r'(?:href|src)="(\./assets/[^"]+)"', html)
            self.assertTrue(any(url.endswith('/styles.css') for url in urls))
            self.assertTrue(set(urls).issubset(shell))
            self.assertFalse(any('schedule.json' in url or '/schedules/' in url for url in shell))
            install = (site / 'mgpu-install.js').read_text()
            self.assertLess(len(install.encode()), 40000)
            for asset in ('install-art.svg', 'icon-512.png'):
                self.assertTrue(any(asset in url and url in install for url in shell))
