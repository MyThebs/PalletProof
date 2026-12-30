"""Offline, deterministic single-deb builds for TOS 7. Only builds the local PalletProof sources."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from tos import NAME, VERSION, TARGETS, Metadata, assemble

SOURCE = Path(__file__).resolve().parent.parent


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources(root):
    files = [root / 'server' / 'main.go'] + [root / 'web' / x for x in ('index.html', 'icon.svg', 'icon.png')]
    for path in files:
        if not path.is_file() or path.is_symlink():
            raise ValueError(f'Missing unlinked source file: {path}')
    return {f.name: f.read_bytes() for f in files}


def compile_linux(target, files):
    go = shutil.which('go')
    if not go:
        raise RuntimeError('Installations are never performed. A local Go compiler is needed to build.')
    env = {k: v for k, v in os.environ.items() if not k.startswith(('GO', 'CGO_'))}
    env.update(GOOS='linux', GOARCH=target.arch, CGO_ENABLED='0', GO111MODULE='off',
               GOENV='off', GOWORK='off', GOTOOLCHAIN='local', GOPROXY='off', GOSUMDB='off')
    with tempfile.TemporaryDirectory(prefix='pp-compile-') as work:
        stage = Path(work)
        for name in ('main.go', 'index.html', 'icon.png'):
            (stage / name).write_bytes(files[name])

        def command(*args):
            return subprocess.check_output([go, *args], env=env, cwd=work, timeout=240)

        root = Path(command('env', 'GOROOT').decode().strip())
        goversion = command('env', 'GOVERSION').decode().strip()
        command('build', '-buildvcs=false', '-trimpath', '-ldflags=-s -w -buildid=',
                '-o', 'palletproof', 'main.go')
        program = (stage / 'palletproof').read_bytes()
        licenses = [root / 'LICENSE', root / 'PATENTS']
        licenses.extend(sorted((root / 'src' / 'vendor' / 'golang.org' / 'x').glob('*/LICENSE')))
        notices = bytearray(f'Go standard library and bundled dependencies | {goversion}\n'.encode())
        for path in licenses:
            notices.extend(b'\n----- ' + path.relative_to(root).as_posix().encode() + b' -----\n')
            notices.extend(path.read_bytes().replace(b'\r\n', b'\n'))
        return program, (SOURCE / 'LICENSE').read_bytes().replace(b'\r\n', b'\n') + b'\n' + bytes(notices), goversion


def run(out, verification, meta):
    from audit import check_sources, verify
    if verification:
        if not out.is_dir():
            raise ValueError('Missing build directory')
        previous = json.loads((out / 'audit.json').read_text('utf-8'))
    elif out.exists():
        raise ValueError('Use a new output directory. Existing paths are never overwritten.')
    resources = sources(SOURCE)
    check_sources(resources)
    report = dict(name=NAME, version=VERSION, scope='offline static checks, no TOS install or platform review',
                  source_sha256={k: digest(v) for k, v in resources.items()},
                  metadata_blockers=meta.blockers(), submission_ready=False, packages=[],
                  pending=['确认两个 App ID 可用，账户与发布名相符，已落实帮助与反馈渠道。',
                           '实际运行 TOS 官方自检并在两种架构完成安装、启动、升级、卸载和浏览器测试。',
                           '复核公开仓库 Release 下载地址、版本和文件校验值后，按架构分别申报。'])
    staged = {}
    for target in TARGETS:
        print(('Verifying ' if verification else 'Building ') + target.filename, flush=True)
        if verification:
            data = (out / target.filename).read_bytes()
            toolchain = previous['go']
        else:
            binary, notices, toolchain = compile_linux(target, resources)
            data = assemble(target, meta, resources, binary, notices)
        report['go'] = toolchain
        result = verify(data, target, meta, resources)
        fingerprint = digest(data)
        checksum = f'{fingerprint}  {target.filename}\n'.encode()
        if verification and (out / (target.filename + '.sha256')).read_bytes() != checksum:
            raise ValueError('Sidecar checksum mismatch: ' + target.filename)
        staged[target.filename] = data
        staged[target.filename + '.sha256'] = checksum
        report['packages'].append(dict(filename=target.filename, sha256=fingerprint, bytes=len(data), **result))
    if verification:
        if previous != report:
            raise ValueError('Build report does not match current sources or packages')
    else:
        staged['audit.json'] = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode()
        out.mkdir(parents=True, exist_ok=False)
        for name, value in staged.items():
            with (out / name).open('xb') as stream:
                stream.write(value)
            if (out / name).read_bytes() != value:
                raise OSError(f'Write verification failed: {name}')
    print('Local verification passed. No TOS device test or submission.')
    for message in report['metadata_blockers']:
        print('BLOCK: ' + message)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    op = parser.add_mutually_exclusive_group(required=True)
    op.add_argument('--output', type=Path, help='new output directory')
    op.add_argument('--verify', type=Path, help='verify a previous build against current inputs')
    parser.add_argument('--metadata', type=Path, help='optional confirmed public metadata JSON, same file for verification')
    args = parser.parse_args()
    try:
        run(args.output or args.verify, args.verify is not None, Metadata.read(args.metadata))
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        print('Build stopped:', exc, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())

