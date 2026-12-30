"""PalletProof TOS 7 single-package configuration. No network, no host installation."""
from dataclasses import dataclass
from pathlib import Path
import io
import json
import re
import tarfile
from urllib.parse import urlsplit

NAME = 'PalletProof'
VERSION = '1.0.1'
LOCALES = ('zh-cn zh-hk en-us ko-kr ja-jp de-de fr-fr it-it es-es hu-hu pl-pl '
           'tr-tr ru-ru pt-pt cs-cz da-dk nl-nl nb-no sv-se el-gr ro-ro th-th vi-vn id-id ar-sa he-il').split()

@dataclass(frozen=True)
class Target:
    platform: str
    arch: str
    machine: int
    app: str
    port: int

    @property
    def filename(self):
        return f'{self.app}_{self.platform}.deb'

    @property
    def root(self):
        return f'/usr/local/{self.app}'

    @property
    def url(self):
        return 'http://$' + '{ip}:' + str(self.port)


TARGETS = (Target('x86_64', 'amd64', 62, 'palletproof-x64', 18763),
           Target('aarch64', 'arm64', 183, 'palletproof-arm64', 18764))


@dataclass(frozen=True)
class Metadata:
    publisher: str = NAME
    email: str = ''
    help_url: str = ''

    @classmethod
    def read(cls, path):
        if path is None:
            return cls()
        data = json.loads(Path(path).read_text('utf-8'))
        if set(data) != {'publisher', 'email', 'help_url'}:
            raise ValueError('Metadata keys must be publisher, email and help_url')
        if not all(isinstance(v, str) and v and v == v.strip() and v.isprintable() for v in data.values()):
            raise ValueError('Each metadata field must be one non-empty printable line')
        if not re.fullmatch(r'[^<>"\\]{1,60}', data['publisher']):
            raise ValueError('Invalid publisher')
        if not re.fullmatch(r'[A-Za-z0-9_+.-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', data['email']):
            raise ValueError('Expected a valid public maintainer email')
        url = urlsplit(data['help_url'])
        if url.scheme != 'https' or not url.hostname or '.' not in url.hostname or url.username or any(ch.isspace() for ch in data['help_url']):
            raise ValueError('Expected a public HTTPS help URL')
        return cls(**data)

    def blockers(self):
        result = []
        if not self.email:
            result.append('DEBIAN/control 仅有项目名。正式包需经确认的公开维护者邮箱。')
        if not self.help_url:
            result.append('帮助入口指向随包 /help。TOS 仅明确 path 字段会替换 IP，正式包需改用真实公开文档地址。')
        return result


def config(t, meta):
    return dict(id=t.app, icon=f'/images/icons/{t.app}.svg', publisher=meta.publisher,
                path=t.url, exec=True, open_path=True, help=meta.help_url or t.url + '/help',
                version=VERSION, beta=False, low_version='7.0', category=['Utilities', 'Backup_Sync'],
                platform=t.platform, application_type='deb', system_id=t.app,
                package=t.app, user=t.app, allow_open_in_mobile=False)


def languages(t, meta):
    sections = []
    for locale in LOCALES:
        title = NAME
        desc = ('Compare two backup folders or saved lists by relative path and size. '
                'Find missing and extra files. With both folders selected, compare same-size files byte by byte.')
        note = (f'Desktop browser in English or Chinese. Use TCP {t.port} on a trusted private network only. '
                'The page does not use TOS sign-in. Files and names stay in the browser.')
        if locale == 'zh-cn':
            title = '归盘核对'
            desc = '按相对路径和大小核对两份备份目录或离线清单，找出缺失、多余和大小不同的文件。两侧都选目录时，还能逐字节核对同尺寸文件。'
            note = f'支持中英文桌面浏览器。仅在可信局域网使用 TCP {t.port}，页面不使用 TOS 登录验证。文件名和内容均留在浏览器内。'
        if locale == 'zh-hk':
            title = '歸盤核對'
            desc = '按相對路徑和大小核對兩份備份目錄或離線清單，找出缺失、多餘和大小不同的檔案。兩側都選目錄時，還能逐位元組核對相同大小的檔案。'
            note = f'支援中英文桌面瀏覽器。僅在可信內聯網使用 TCP {t.port}，頁面不使用 TOS 登入驗證。檔案名稱和內容均留在瀏覽器內。'
        sections.append(f'[{locale}]\nname = "{title}"\nauth = "{meta.publisher}"\n'
                        f'descript = "{desc}"\nrelease_note = ""\nimportant = "{note}"\n')
    return '\n'.join(sections).encode()


def unit(t):
    # The two optional paths do not exist for this stateless app. No writable paths are created.
    return f"""[Unit]
Description=PalletProof browser-based backup comparison
After=network.target

[Service]
Type=simple
User={t.app}
Group={t.app}
WorkingDirectory={t.root}
ExecStart={t.root}/bin/palletproof -addr :{t.port}
TimeoutStartSec=30
TimeoutStopSec=10
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
LockPersonality=true
CapabilityBoundingSet=
ReadWritePaths=-{t.root}/data -{t.root}/logs
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
""".encode()


def controls(t, meta, installed):
    maintainer = meta.publisher + (f' <{meta.email}>' if meta.email else '')
    fields = f"""Package: {t.app}
Version: {VERSION}
Architecture: {t.arch}
Section: utils
Priority: optional
Maintainer: {maintainer}
Installed-Size: {installed}
Depends: systemd, bash
Description: Compare backup folders or saved file lists in a desktop browser
 Compare paths and sizes, or match equal-sized files byte by byte.
 The service only supplies static resources on a trusted private network.
 The browser reads selected files locally, without uploading them.
"""
    # Use an absolute unit path when enabling a unit outside the default systemd search path.
    # TOS owns the account. dpkg owns all files. There is no data migration or purge task.
    actions = {
        'preinst': '# TOS provisions the account and chooses the application volume.\n',
        'postinst': f"""case "$1" in
  configure|abort-upgrade|abort-remove|abort-deconfigure)
    systemctl daemon-reload
    systemctl enable "{t.root}/init.d/{t.app}.service"
    systemctl restart "{t.app}.service"
    ;;
esac
""",
        'prerm': f"""case "$1" in
  remove|deconfigure)
    systemctl stop "{t.app}.service"
    systemctl disable "{t.app}.service"
    ;;
  upgrade)
    systemctl stop "{t.app}.service"
    ;;
esac
""",
        'postrm': """case "$1" in
  remove|purge|abort-install|disappear)
    systemctl daemon-reload
    ;;
esac
""",
    }
    control = {'control': (0o644, fields.encode())}
    for name, body in actions.items():
        control[name] = (0o755, ('#!/bin/bash\nset -e\n' + body + 'exit 0\n').encode())
    return control


def tar(entries):
    """Fixed metadata and deterministic GNU tar. Include parent directory entries explicitly."""
    buf = io.BytesIO()
    names = {'.'}
    for path in entries:
        names.update('/'.join(path.split('/')[:i]) for i in range(1, len(path.split('/'))))
    with tarfile.open(fileobj=buf, mode='w', format=tarfile.GNU_FORMAT) as stream:
        for path in sorted(names | set(entries)):
            item = tarfile.TarInfo('.' if path == '.' else './' + path)
            item.uname = item.gname = 'root'
            item.uid = item.gid = item.mtime = 0
            if path in names:
                item.type, item.mode = tarfile.DIRTYPE, 0o755
                stream.addfile(item)
            else:
                item.mode, content = entries[path]
                item.size = len(content)
                stream.addfile(item, io.BytesIO(content))
    return buf.getvalue()


def ar(entries):
    result = bytearray(b'!<arch>\n')
    for name, content in entries:
        header = f'{name:<16}{0:<12}{0:<6}{0:<6}{"100644":<8}{len(content):<10}' + chr(96) + '\n'
        if len(header) != 60:
            raise ValueError('Invalid ar header')
        result.extend(header.encode('ascii'))
        result.extend(content)
        if len(content) % 2:
            result.extend(b'\n')
    return bytes(result)


def assemble(t, meta, resources, executable, notices):
    import bz2
    import gzip
    # The active UI is compiled into the executable. Also ship the web archive per §8.8.
    static = {'webui/' + f: (0o644, resources[f]) for f in ('index.html', 'icon.png')}
    payload = {
        'config.ini': (0o644, (json.dumps(config(t, meta), ensure_ascii=False, indent=2) + '\n').encode()),
        f'{t.app}.lang': (0o644, languages(t, meta)),
        f'images/icons/{t.app}.svg': (0o644, resources['icon.svg']),
        f'init.d/{t.app}.service': (0o644, unit(t)),
        'bin/palletproof': (0o755, executable),
        'THIRD_PARTY_NOTICES.txt': (0o644, notices),
        'webui.bz2': (0o644, bz2.compress(tar(static))),
    }
    payload = {t.root[1:] + '/' + k: v for k, v in payload.items()}
    installed = sum((len(data) + 1023) // 1024 for _, data in payload.values())
    ctl = controls(t, meta, installed)
    return ar([('debian-binary', b'2.0\n'),
               ('control.tar.gz', gzip.compress(tar(ctl), mtime=0)),
               ('data.tar.gz', gzip.compress(tar(payload), mtime=0))])

