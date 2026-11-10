"""Build and verify A_FILE's 13 code overlays with GCC 2.95/PSY-Q.

The manifest preserves object order, load addresses and original linker filler.
Main-executable imports resolve through its freshly linked ELF and the existing
retail-name map. No reference overlay bytes are used to build the images.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'build/overlays'
CROSS = 'mipsel-linux-gnu-'


def run(command, **kwargs):
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, **kwargs)
    if result.returncode:
        raise RuntimeError(' '.join(map(str, command)) + '\n' +
                           result.stderr.decode(errors='replace'))
    return result.stdout


def sdk_headers(sdk: Path) -> Path:
    """Normalize only the user's SDK header names for its lower-case includes."""
    target = OUT / 'sdk'
    for source in (sdk / 'INCLUDE').rglob('*'):
        if source.is_file():
            output = target / source.relative_to(sdk / 'INCLUDE').as_posix().lower()
            output.parent.mkdir(parents=True, exist_ok=True)
            data = source.read_bytes().replace(b'\r\n', b'\n')
            if not output.exists() or output.read_bytes() != data:
                output.write_bytes(data)
    return target


def compile_unit(job):
    source, own_commons, sdk, headers, stamp = job
    obj = OUT / source.with_suffix('.o')
    obj.parent.mkdir(parents=True, exist_ok=True)
    if obj.exists() and obj.stat().st_mtime_ns >= max(
            source.stat().st_mtime_ns, stamp):
        return obj
    print('CC ' + str(source), flush=True)
    intermediate, raw = obj.with_suffix('.i'), obj.with_suffix('.s')
    run(['wibo', str(sdk / 'BIN/CPPPSX.EXE'), '-lang-c',
         '-D_LANGUAGE_C', '-D__CHAR_UNSIGNED__', '-Iinclude', '-I' + str(headers),
         str(source), str(intermediate)])
    run(['wibo', str(sdk / 'BIN/CC1PSX.EXE'), '-quiet', '-O2', '-gcoff', '-G0',
         str(intermediate), '-o', str(raw)])
    assembly = run([sys.executable, 'tools/overlays/maspsx/maspsx.py',
                    '--use-comm-section', '--aspsx-version=2.86', '-G0', str(raw)])
    flags = ['--own-commons'] if own_commons else []
    assembly = run([sys.executable, 'tools/overlays/bss.py', *flags, str(source)],
                   input=assembly)
    run([CROSS + 'as', '-EL', '-march=r3000', '-mtune=r3000', '-no-pad-sections',
         '-G0', '-o', str(obj)], input=assembly)
    run([CROSS + 'objcopy', '--set-section-alignment', '.text=1', str(obj)])
    return obj


def main_symbols(elf: Path, aliases: dict) -> str:
    symbols = {}
    for line in run([CROSS + 'nm', '-g', '--defined-only', str(elf)]).decode().splitlines():
        address, kind, name = line.split()
        symbols[name] = int(address, 16)
    # Imported names are declarations only; their values come from the main link.
    symbols.update({name: symbols[retail] for name, retail in aliases.items()
                    if retail in symbols})
    imports = json.loads((ROOT / 'config/overlay_imports.json').read_text())
    for name, entry in imports.items():
        symbols[name] = symbols[entry['symbol']] + entry['offset']
    return ''.join(f'{name} = 0x{address:08X};\n' for name, address in sorted(symbols.items()))


def linker_script(manifest: list, imports: str) -> str:
    lines = [imports, 'overlay_low = 0x800B7E20;\noverlay_high = 0x8012DDE8;']
    for address in dict.fromkeys(m['address'] for m in manifest):
        members = ['.' + m['name'] for m in manifest if m['address'] == address]
        lines.append('NOCROSSREFS(' + ' '.join(members) + ')')
    lines.append('SECTIONS {')
    for image in manifest:
        base = Path('build/overlays/src/overlays') / image['directory']
        objects = {s: (base / Path(s).with_suffix('.o')).as_posix()
                   for s in image['sources']}
        lines.append(f'.{image["name"]} {image["address"]} : SUBALIGN(4) {{')
        lines.append(f'{objects[image["sources"][0]]}(.data);')
        for section in ('.rodata', '.text', '.data', '.bss'):
            if section == '.bss' and image['own_commons']:
                lines.append('. = ALIGN(8);')
            for source, obj in objects.items():
                lines.append(f'{obj}({section});')
                for gap in image['gaps']:
                    if gap['source'] == source and gap['section'] == section:
                        lines.extend(f'BYTE(0x{byte:02X});' for byte in gap['bytes'])
        lines.append('. = ALIGN(., 0x800);\n}')
    lines.append('/DISCARD/ : { *(*); }\n}')
    return '\n'.join(lines) + '\n'


def verify(manifest: list, directory: Path) -> None:
    failed = []
    for image in manifest:
        path = directory / image['file']
        digest = hashlib.sha1(path.read_bytes()).hexdigest()
        passed = digest == image['sha1']
        print(f'{"OK" if passed else "MISMATCH"}: {image["file"]} {digest}')
        if not passed:
            failed.append(image['file'])
    if failed:
        raise RuntimeError('overlay SHA-1 mismatch: ' + ', '.join(failed))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--sdk', type=Path, default=Path('/psyq'))
    parser.add_argument('--main-elf', type=Path, default=Path('build/slus_011.15.elf'))
    parser.add_argument('--jobs', type=int, default=4)
    args = parser.parse_args(argv)
    manifest = json.loads((ROOT / 'config/overlays.json').read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    headers = sdk_headers(args.sdk)
    dependencies = [*ROOT.joinpath('include/overlays').rglob('*.h'),
                    *headers.rglob('*'), *ROOT.joinpath('tools/overlays').rglob('*.py'),
                    args.sdk / 'BIN/CPPPSX.EXE', args.sdk / 'BIN/CC1PSX.EXE',
                    ROOT / 'config/overlays.json']
    stamp = max(p.stat().st_mtime_ns for p in dependencies if p.is_file())
    jobs = [(Path('src/overlays') / m['directory'] / s, m['own_commons'],
             args.sdk, headers, stamp) for m in manifest for s in m['sources']]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        objects = list(pool.map(compile_unit, jobs))
    aliases = json.loads((ROOT / 'docs/retail-symbols.json').read_text())
    script = OUT / 'program.ld'
    script.write_text(linker_script(manifest, main_symbols(args.main_elf, aliases)))
    elf = OUT / 'program.elf'
    run([CROSS + 'ld', '-EL', '--no-check-sections', '-nostdlib',
         '-T', str(script), '-Map', str(OUT / 'program.map'), '-o', str(elf),
         *(p.relative_to(ROOT).as_posix() for p in objects)])
    for image in manifest:
        run([CROSS + 'objcopy', '-O', 'binary', '--only-section=.' + image['name'],
             str(elf), str(OUT / image['file'])])
    verify(manifest, OUT)
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (RuntimeError, OSError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1)
