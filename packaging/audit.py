"""Read-only validation of the actual bytes, with no shell access or filesystem extraction."""
import bz2
import configparser
import gzip
import io
import json
from pathlib import PurePosixPath
import struct
import tarfile
import xml.etree.ElementTree as ET
import zlib

from tos import LOCALES, VERSION, config, controls, languages, unit


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_sources(files):
    text = files['index.html'].decode('utf-8')
    require('PalletProof' in text and '归盘核对' in text and 'webkitdirectory' in text
            and '<script' in text.lower() and '</html>' in text.lower(),
            'Use the completed bilingual PalletProof page with folder selection')
    source = files['main.go']
    require(all(x in source for x in (b'//go:embed', b'index.html', b'icon.png', b'"/health"', b'"/help"', b'"addr"')),
            'The server must embed the page and icon and implement -addr, /health and /help')
    png = files['icon.png']
    require(png[:8] == b'\x89PNG\r\n\x1a\n' and png[12:16] == b'IHDR' and len(png) >= 45, 'Invalid PNG')
    require(struct.unpack('>II', png[16:24]) == (256, 256), 'Expected icon.png at 256 x 256')
    i, seen = 8, []
    while i + 12 <= len(png):
        n = int.from_bytes(png[i:i+4], 'big')
        end = i + n + 12
        require(end <= len(png) and zlib.crc32(png[i+4:end-4]) == int.from_bytes(png[end-4:end], 'big'), 'Bad PNG checksum')
        seen.append(png[i+4:i+8])
        i = end
    require(i == len(png) and seen[-1] == b'IEND' and b'IDAT' in seen, 'Incomplete PNG')
    svg = files['icon.svg']
    require(0 < len(svg) <= 50000, 'SVG exceeds the TOS limit')
    try:
        xml = ET.fromstring(svg)
    except ET.ParseError as exc:
        raise ValueError('Malformed SVG') from exc
    require(xml.tag == '{http://www.w3.org/2000/svg}svg' and xml.get('viewBox') == '0 0 512 512',
            'Expected the PalletProof 512-unit SVG')
    tags = {element.tag.split('}')[-1] for element in xml.iter()}
    require('path' in tags and not tags.intersection({'image', 'script', 'foreignObject'}), 'Expected static vector artwork')


def ar(data):
    require(data.startswith(b'!<arch>\n'), 'Missing ar signature')
    pos, result = 8, {}
    while pos < len(data):
        header = data[pos:pos + 60]
        require(len(header) == 60 and header[58:] == b'\x60\n', 'Bad ar header')
        name = header[:16].strip().rstrip(b'/').decode('ascii')
        size = int(header[48:58])
        pos += 60
        require(name not in result and 0 < size <= len(data) - pos, 'Invalid ar size or duplicate')
        result[name] = data[pos:pos + size]
        pos += size
        if size % 2:
            require(data[pos:pos + 1] == b'\n', 'Missing ar padding')
            pos += 1
    require(list(result) == ['debian-binary', 'control.tar.gz', 'data.tar.gz']
            and result['debian-binary'] == b'2.0\n', 'Expected single Debian package version 2.0')
    return result


def untar(content):
    result, seen = {}, set()
    with tarfile.open(fileobj=io.BytesIO(content), mode='r:') as archive:
        for item in archive:
            # TerraMaster self-test T02 rejects USTAR/PAX headers even for short paths.
            require(content[item.offset+257:item.offset+265] == tarfile.GNU_MAGIC, "Expected GNU tar member")
            path = item.name.removeprefix('./')
            require(path not in seen and not path.startswith('/') and '..' not in PurePosixPath(path).parts,
                    'Invalid archive path')
            seen.add(path)
            require(item.uid == item.gid == 0 and item.mode in (0o644, 0o755), 'Invalid owner or permissions')
            if item.isdir():
                require(item.mode == 0o755, 'Invalid directory permissions')
                continue
            require(item.isfile() and item.name.startswith('./'), 'Only regular files are accepted')
            result[path] = (item.mode, archive.extractfile(item).read())
    return result


def elf(data, machine):
    require(len(data) >= 64 and data[:7] == b'\x7fELF\x02\x01\x01', 'Expected ELF64 little-endian')
    require(struct.unpack_from('<HH', data, 16) == (2, machine), 'Wrong Linux binary architecture or type')
    off = struct.unpack_from('<Q', data, 32)[0]
    size, count = struct.unpack_from('<HH', data, 54)
    require(size == 56 and 0 < count and off + size * count <= len(data), 'Bad ELF program table')
    kinds = {struct.unpack_from('<I', data, off + size * i)[0] for i in range(count)}
    require(1 in kinds and not kinds.intersection({2, 3}), 'Not a static Linux executable')


def verify(data, t, meta, files):
    archive = ar(data)
    ctl = untar(gzip.decompress(archive['control.tar.gz']))
    entries = untar(gzip.decompress(archive['data.tar.gz']))
    base = t.root[1:] + '/'
    require(all(path.startswith(base) for path in entries), 'Files outside the app directory')
    installed = sum((len(v) + 1023) // 1024 for _, v in entries.values())
    require(ctl == controls(t, meta, installed), 'Debian control files or script modes changed')
    fields = {line.partition(': ')[0]: line.partition(': ')[2] for line in ctl['control'][1].decode().splitlines()
              if not line.startswith(' ')}
    require(fields['Package'] == t.app and fields['Architecture'] == t.arch and fields['Version'] == VERSION,
            'Debian metadata mismatch')
    for name in ('preinst', 'postinst', 'prerm', 'postrm'):
        mode, script = ctl[name]
        require(mode == 0o755 and script.startswith(b'#!/bin/bash\nset -e\n') and script.endswith(b'exit 0\n')
                and b'\r' not in script, 'Unexpected lifecycle script: ' + name)

    app = {path[len(base):]: item for path, item in entries.items()}
    icon, lang, service = f'images/icons/{t.app}.svg', f'{t.app}.lang', f'init.d/{t.app}.service'
    require(set(app) == {'config.ini', icon, lang, service, 'bin/palletproof', 'THIRD_PARTY_NOTICES.txt', 'webui.bz2'},
            'Unexpected TOS payload')
    require(all(mode == (0o755 if key == 'bin/palletproof' else 0o644) for key, (mode, _) in app.items()),
            'Incorrect installed file mode')
    cfg = json.loads(app['config.ini'][1])
    require(cfg == config(t, meta) and cfg['exec'] is True and cfg['open_path'] is True and 'type' not in cfg,
            'TOS metadata mismatch')
    require(cfg['id'] == cfg['user'] == cfg['package'] == cfg['system_id'] == t.app and cfg['user'] != 'root',
            'Incorrect ID, service, or runtime user')
    require(cfg['icon'] == '/' + icon and app[icon][1] == files['icon.svg'], 'Icon mismatch')
    require(8000 <= t.port <= 19999 and t.port not in (8181, 8443) and cfg['path'] == 'http://$' + '{ip}:' + str(t.port),
            'Unexpected port or TOS address')
    require(app[service][1] == unit(t), 'Unexpected unit content')
    svc = configparser.ConfigParser(interpolation=None)
    svc.read_string(app[service][1].decode())
    section = svc['Service']
    require(section['User'] == section['Group'] == t.app and section['WorkingDirectory'] == t.root
            and section['ExecStart'] == f'{t.root}/bin/palletproof -addr :{t.port}'
            and section.getboolean('NoNewPrivileges') and section.getboolean('ProtectHome')
            and section['ProtectSystem'] == 'strict' and 'Restart' not in section, 'Service mismatch')
    ini = configparser.ConfigParser(interpolation=None)
    require(app[lang][1] == languages(t, meta) and b'\r' not in app[lang][1], 'Language file mismatch')
    ini.read_string(app[lang][1].decode('utf-8'))
    require(ini.sections() == LOCALES and len(LOCALES) == 26, 'Missing locales')
    require(all(ini[s][key].strip('" ') for s in LOCALES for key in ('auth', 'name', 'descript')), 'Empty field')
    require(b'Go standard library' in app['THIRD_PARTY_NOTICES.txt'][1]
            and b'Copyright' in app['THIRD_PARTY_NOTICES.txt'][1], 'Missing dependency notices')
    program = app['bin/palletproof'][1]
    elf(program, t.machine)
    web = untar(bz2.decompress(app['webui.bz2'][1]))
    require(web == {'webui/' + f: (0o644, files[f]) for f in ('index.html', 'icon.png')}, 'Web archive differs')
    require(files['index.html'] in program and files['icon.png'] in program, 'Embedded web resources differ')
    return dict(id=t.app, platform=t.platform, architecture=t.arch, elf_machine=t.machine, static=True,
                port=t.port, language_sections=len(LOCALES), ui_languages=['zh-cn', 'en-us'],
                files=len(entries), source_assets_verified=True, service_unit_verified=True,
                lifecycle_scripts_verified=4, nginx=False, share_folders=False)

