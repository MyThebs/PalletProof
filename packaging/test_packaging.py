"""Local tests. Synthetic fixtures are created in a temporary tree only; no deployment."""
from contextlib import redirect_stdout
import gzip
from io import StringIO
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zlib

import audit
import build
import tos


def test_fixture():
    def chunk(tag, content):
        return struct.pack('>I', len(content)) + tag + content + struct.pack('>I', zlib.crc32(tag + content))

    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 256, 256, 8, 0, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(bytes(257 * 256))) + chunk(b'IEND', b''))
    return {'index.html': '<html>TEST ONLY PalletProof 归盘核对 <input webkitdirectory><script></script></html>'.encode(),
            'icon.png': png, 'icon.svg': (build.SOURCE / 'web' / 'icon.svg').read_bytes(),
            'main.go': (build.SOURCE / 'server' / 'main.go').read_bytes()}


def find_bash():
    if shutil.which('git'):
        base = Path(shutil.which('git')).resolve()
        path = base.parent.parent / 'bin' / 'bash.exe'
        if path.is_file():
            return str(path)
    return shutil.which('bash') if Path('/bin/bash').exists() else None


class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory(prefix='pp-unit-')
        cls.addClassCleanup(cls.folder.cleanup)
        cls.root = Path(cls.folder.name)
        cls.files = test_fixture()
        shutil.copy2(build.SOURCE / 'LICENSE', cls.root / 'LICENSE')
        for folder in ('web', 'server'):
            (cls.root / folder).mkdir()
        for name, data in cls.files.items():
            (cls.root / ('server' if name == 'main.go' else 'web') / name).write_bytes(data)
        cls.out = cls.root / 'test-output'
        cls.meta = tos.Metadata()
        with patch.object(build, 'SOURCE', cls.root), redirect_stdout(StringIO()):
            cls.report = build.run(cls.out, False, cls.meta)
        cls.packages = {t: (cls.out / t.filename).read_bytes() for t in tos.TARGETS}

    def test_static_verification(self):
        with patch.object(build, 'SOURCE', self.root), redirect_stdout(StringIO()):
            self.assertEqual(self.report, build.run(self.out, True, self.meta))
        self.assertEqual(len(self.report['metadata_blockers']), 2)
        self.assertFalse(self.report['submission_ready'])
        self.assertEqual({x['elf_machine'] for x in self.report['packages']}, {62, 183})
        self.assertEqual(len({x['port'] for x in self.report['packages']}), 2)

    def test_rebuild(self):
        with patch.object(build, 'SOURCE', self.root), redirect_stdout(StringIO()):
            repeated = build.run(self.root / 'build-again', False, self.meta)
        self.assertEqual(repeated, self.report)

    def test_existing_output(self):
        with self.assertRaises(ValueError):
            build.run(self.out, False, self.meta)

    def test_source_mismatch(self):
        new = dict(self.files)
        new['index.html'] += b' '
        for t, data in self.packages.items():
            with self.assertRaises(ValueError):
                audit.verify(data, t, self.meta, new)

    def test_incomplete_page(self):
        with self.assertRaises(ValueError):
            audit.check_sources(dict(self.files, **{'index.html': b'<html>draft</html>'}))

    def test_image_checks(self):
        for key in ('icon.svg', 'icon.png'):
            with self.assertRaises(ValueError):
                audit.check_sources(dict(self.files, **{key: self.files[key][:43]}))

    def test_invalid_archive(self):
        for data in self.packages.values():
            for corrupt in (b'', data[8:], data[:-12]):
                with self.assertRaises(ValueError):
                    audit.ar(corrupt)

    def test_platform_swap(self):
        for t, data in self.packages.items():
            other = next(v for v in tos.TARGETS if v != t)
            with self.assertRaises(ValueError):
                audit.verify(data, other, self.meta, self.files)
            archive = audit.ar(data)
            files = audit.untar(gzip.decompress(archive['data.tar.gz']))
            with self.assertRaises(ValueError):
                audit.elf(files[t.root[1:] + '/bin/palletproof'][1], other.machine)

    def test_reject_ustar(self):
        import tarfile
        import io
        for fmt in [tarfile.USTAR_FORMAT, tarfile.PAX_FORMAT]:
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode='w', format=fmt) as tf:
                item = tarfile.TarInfo('./test')
                item.mode = 0o644
                tf.addfile(item)
            with self.assertRaisesRegex(ValueError, 'GNU tar'):
                audit.untar(stream.getvalue())

    def test_bad_permissions(self):
        with self.assertRaises(ValueError):
            audit.untar(tos.tar({'test': (0o777, b'')}))

    def test_reject_invalid_metadata(self):
        metadata_path = self.root / 'invalid.json'
        for contents in ['{}', '{"publisher":"", "email":"", "help_url":""}']:
            metadata_path.write_text(contents, 'utf8')
            with self.assertRaises(ValueError):
                tos.Metadata.read(metadata_path)

    @unittest.skipUnless(find_bash(), 'Bash unavailable')
    def test_lifecycle_with_simulated_systemctl(self):
        bash = find_bash()
        # Never invoke the host system manager. Only Bash builtins are reachable.
        prologue = 'PATH=/no-tools\nsystemctl() { printf "%s\\n" "$*"; }\n'
        for t in tos.TARGETS:
            scripts = tos.controls(t, self.meta, 0)
            for key in ('preinst', 'postinst', 'prerm', 'postrm'):
                subprocess.run([bash, '--noprofile', '--norc', '-n'], input=scripts[key][1], check=True)
            def commands(key, *args):
                content = prologue.encode() + scripts[key][1]
                return subprocess.check_output([bash, '--noprofile', '--norc', '-s', '--', *args], input=content).decode().splitlines()
            service = t.app + '.service'
            enabled = ['daemon-reload', f'enable {t.root}/init.d/{service}', 'restart ' + service]
            self.assertEqual(commands('preinst', 'install'), [])
            self.assertEqual(commands('postinst', 'configure'), enabled)
            self.assertEqual(commands('postinst', 'configure', '0.9.0'), enabled)
            self.assertEqual(commands('prerm', 'upgrade'), ['stop ' + service])
            self.assertEqual(commands('prerm', 'remove'), ['stop ' + service, 'disable ' + service])
            self.assertEqual(commands('postrm', 'purge'), ['daemon-reload'])

    @unittest.skipUnless(shutil.which('tar') and 'bsdtar' in subprocess.getoutput('tar --version').lower(),
                         'libarchive tar unavailable')
    def test_independent_tar_reader(self):
        tar = shutil.which('tar')
        for t, data in self.packages.items():
            names = subprocess.check_output([tar, '-tf', '-'], input=data).decode().splitlines()
            self.assertEqual(names, ['debian-binary', 'control.tar.gz', 'data.tar.gz'])
            archive = audit.ar(data)
            names = subprocess.check_output([tar, '-tf', '-'], input=archive['data.tar.gz']).decode().splitlines()
            self.assertIn('./' + t.root[1:] + '/config.ini', names)


if __name__ == '__main__':
    unittest.main(verbosity=2)


