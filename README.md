# backtonature-decompiled

A matching decompilation of **Harvest Moon: Back to Nature** for the original
PlayStation (USA, `SLUS-01115`).

The C in `src/` compiles, with the game's own 1999 compiler, back into a
`SLUS_011.15` executable and all **13 code overlays in `A_FILE.BIN`** that
are byte-identical to retail. Main-executable functions are checked against
retail instructions; the executable and every overlay also have whole-file
verification gates.

> No executables, disc images, standalone game assets, reference disassembly
> or Sony SDK files are distributed here. The reconstructed overlay C includes
> its embedded program tables and text constants. You need your own legally
> obtained game and PSY-Q SDK; extracted files and build outputs stay local
> and are ignored by git.

## Status

| | |
|---|---|
| Target | `SLUS_011.15`, sha1 `07fbcffbdd96080d39939e569f84abe76b9d1039` |
| Result | byte-identical main executable and all 13 code overlays |
| Main C functions | 461 matched by the per-function gate |
| Assembly | `start` and `stup1` (Sony CRT0 bootstrap fragments that GCC 2.95 cannot emit), plus one rodata blob pulled from the split |
| Overlays | 75 C translation units; original link order, BSS layout and alignment filler preserved |
| Runtime libraries | PSY-Q code linked into the main executable remains split assembly from your copy |

The ten `src/*.c` files are unity-build entry points. Each includes its domain
modules in the original function order, which preserves the translation-unit
boundaries the matching depends on. Compile those ten files, not the modules
on their own. Overlay `.c` files are separate translation units, built in the
order recorded in `config/overlays.json`.

## Source layout

| Directory | Contents |
|---|---|
| `src/runtime/` | main loop, initialization, startup |
| `src/cd/` | archive loading, sector reads, unpacking |
| `src/graphics/` | animation, primitives, textures, frame buffers |
| `src/geometry/` | models, camera, collision, vector math |
| `src/input/` | controller input and vibration |
| `src/sound/` | sound requests, loading, sequences, voices |
| `src/text/` | dialog rendering, text layout, text bank layout |
| `src/ui/` | windows, menus, loading screens, UI text |
| `src/game/` | flags, state, tables, gameplay helpers |
| `src/overlays/farm/` | farm logic, grouped into animals, event, field, menu, people and world |
| `src/overlays/minigames/mg1/` through `mg5/` | the five minigame images |
| `src/overlays/title/`, `credits/`, `save_load/` | title screen, staff roll and save/load images |
| `src/overlays/debug/` | jump menu, PDA sample, settings and memory-card utilities |
| `include/overlays/` | overlay headers, shared types and declarations for main-executable imports |
| `include/` | shared types; `include/game/` and siblings hold domain types |
| `include/private/` | per-unit declarations, typed views, retail ABI names |
| `include/psyq_*.h` | minimal PSY-Q-compatible interface declarations (see `NOTICE.md`) |
| `asm/nonmatchings/crt0/` | the two hand-kept assembly fragments |
| `config/`, `symbols/` | splat configuration, symbol addresses, linker layout |
| `tools/`, `tests/` | build, matching, archive and text-bank tools, with their tests |
| `tools/overlays/` | overlay compiler/linker driver, PSYLINK BSS pass and pinned maspsx |
| `docker/` | the toolchain image |

Readable names map to the original linker symbols through
`include/private/retail_symbols.h` and `docs/retail-symbols.json`.
`docs/identifier-renames.json` records every rename. Unresolved fields keep
their offset names; an unknown meaning is not guessed.

## What you need

1. **The game.** A raw `.bin` (Mode 2/2352) dump of the US disc,
   *Harvest Moon: Back to Nature* (USA), `SLUS-01115`. A good dump of the
   single-track image has sha1 `cb26381fa1336bdd15f07469e59f1143ccf37b03`.
   The default build needs only the `SLUS_011.15` file on that disc, which
   must hash to the sha1 in the Status table above. Translated or patched
   copies will not match. Repacking `A_FILE.BIN` also needs the original
   `A_FILE.BIN` and `A_FILE.HDT` copied into `baserom/`.
2. **The PSY-Q 4.6 SDK**, specifically `BIN/CC1PSX.EXE` and `BIN/CPPPSX.EXE`.
   Include the SDK's `INCLUDE/` tree as well; overlays compile against those headers.
   This is the compiler the game was built with
   (`GNU C 2.95.2 19991024 BUILD 4.0.0030 (PSX)`). It is not distributed here.
3. **Docker**, used to run the Linux toolchain on any host:
   - GNU binutils for `mipsel-linux-gnu` (assembler, linker, objcopy)
   - [splat](https://github.com/ethteck/splat) and spimdisasm, which split
     the retail executable into data and reference assembly
   - [maspsx](https://github.com/mkst/maspsx), pinned and patched
     (`docker/patches/`), which turns cc1 output into GNU as input the way
     the original PSY-Q assembler would
   - [wibo](https://github.com/decompals/wibo), which runs the SDK's 32-bit
     Windows `CC1PSX.EXE` on Linux
   - asm-differ, m2c, decomp-permuter and objdiff for matching work
   - mkpsxiso/dumpsxiso for the optional disc rebuild described below
4. **Python 3.10+** on the host. It is only needed for
   `tools/extract_baserom.py`. Everything else runs in the container.

## Building

### 1. Build the toolchain image

```sh
docker build -t btnx-decomp:latest docker
```

### 2. Provide your baserom

```sh
python3 tools/extract_baserom.py "path/to/Harvest Moon - Back to Nature (USA).bin"
# or, if you already copied the executable off the disc:
python3 tools/extract_baserom.py path/to/SLUS_011.15
```

This writes `baserom/SLUS_011.15`. It refuses to write anything whose hash is
not the US retail executable.

### 3. Tell the scripts where your SDK is

`PSYQ_DIR` is the folder that contains `BIN/CC1PSX.EXE`. It is mounted
read-only into the container at `/psyq`.

```powershell
$env:PSYQ_DIR = "C:\path\to\Psyq46"      # Windows PowerShell
```

```sh
export PSYQ_DIR=/path/to/Psyq46          # Linux / macOS / WSL
```

### 4. Generate the local inputs, then build and check

Use `./docker/cmd.sh` (Linux/macOS/WSL) or `.\docker\cmd.ps1` (Windows):

```sh
./docker/cmd.sh make setup    # split your baserom, extract the text bank
./docker/cmd.sh make check    # build + byte-compare + per-function gate + tests
```

`make setup` runs splat on your baserom. That produces `asm/` (the SDK library
code, data, and reference disassembly that `make match` compares against) and
extracts the game's text into `src/text/text_bank.json`. All of it is
gitignored.

| Target | What it does |
|---|---|
| `make verify` | builds and verifies the main executable and all 13 overlays |
| `make overlays` | builds `build/overlays/` images and checks each retail SHA-1 |
| `make afile` | replaces the 13 code members in your original archive; writes `build/A_FILE.BIN` and `.HDT` |
| `make match` | compiles every main unity unit and checks its C functions against retail instructions |
| `make test` | runs the Python unit tests |
| `make check` | verify + match + tests + forward-declaration and standalone-header checks |
| `make fndiff FUNC=<name>` | per-function assembly diff via asm-differ |
| `make split` | re-run splat after changing `config/` or `symbols/` |
| `make clean` / `make distclean` | remove build output / also remove the split |

On Windows, `.\build.ps1 check` (or `setup`, `verify`, `overlays`, `afile`, `match`, `test`) wraps
the same commands. CMake offers the same targets
(`cmake -S . -B build/cmake -G Ninja && cmake --build build/cmake --target check`)
but must run inside the container. It delegates to Make. A modern host
compiler is never substituted for GCC 2.95/PSY-Q.

A successful `make verify` ends with:

```
expected: 07fbcffbdd96080d39939e569f84abe76b9d1039  (baserom)
built   : 07fbcffbdd96080d39939e569f84abe76b9d1039  (build)
OK: byte-identical
```

## Overlay build and archive layout

`make verify` and `make check` include the overlays. Each image is linked at
its original load address (`0x800B7E20`, or `0x8012DDE8` for save/load and the
settings window), padded to whole 2048-byte sectors and checked against its
retail SHA-1. A mismatch fails the build. Original archive names and member
indices stay in `config/overlays.json` and `config/afile_members.txt`, independently
of the readable source directory names.

The overlay compiler uses your PSY-Q compiler and SDK headers. Header filenames
are normalized locally under `build/overlays/sdk/`. The imported declarations
under `include/overlays/main/` describe the donor's ABI; the linker resolves them
to this repository's main ELF through the retail symbol map and the explicit
aliases in `config/overlay_imports.json`. These headers are separate from the
main unity-build headers. The overlay-only maspsx version and BSS pass preserve
the donor's compiler behavior without changing the main build's compiler path.

To rebuild the archive, first copy the original `A_FILE.BIN` and `A_FILE.HDT`
from your disc into `baserom/`, then run:

```sh
./docker/cmd.sh make afile
```

This keeps all non-code members from your own archive and replaces only the 13
code overlays. For an unmodified build, both output archive files must compare
byte for byte with the originals. Embedded overlay text constants are currently
part of their C units; the main text-bank editor below handles the executable's
text bank only.

## Editing the text bank

After `make setup`, the game's built-in text bank (menu prompts, ordinals and
similar strings stored inside the executable) is in
**`src/text/text_bank.json`**, decoded from your baserom:

```json
{
  "name": "messages.promptYesNo",
  "offset": 0,
  "capacity": 9,
  "text": " Yes\n No{END}"
}
```

`\n` is a line break and `{END}` is the terminator. Named tokens keep
substitutions such as `{PLAYER_NAME}` and `{FARM_NAME}`, and controls such as
`{PAGE_MARK}` and `{CHOICE_2}`. `{FACE:0E38}` selects a portrait,
`{WAIT:3}` is a timed pause, and `{RAW:1234}` keeps an undecoded glyph
exactly. The codec handles the game's ligatures (`'s`, `'t`, …) and the
apostrophe at `0x008D`.

Each entry has a fixed capacity in glyph words. The build rejects overflow,
missing terminators, overlapping entries and unsupported characters. Only the
text-free layout (`src/text/text_bank.layout.json`, which holds names, offsets
and capacities) is committed. Changing the text deliberately changes the
executable, so `make verify` will then report a mismatch. That is expected.

## Building a playable disc image (BIN/CUE)

Disc assembly uses the `mkpsxiso` tools already installed in the image.
The steps below work with files extracted locally from your own disc:

1. **Unpack your own disc** into a working folder, outside this repository or
   under a gitignored path such as `build/`:

   ```sh
   ./docker/cmd.sh dumpsxiso -l -x build/disc -s build/disc/layout.xml "disc/Harvest Moon - Back to Nature (USA).bin"
   ```

   `layout.xml` records every file and the volume metadata. `-l` pins each file
   to its original LBA, which the game's sector-based loader relies on.
2. **Replace the executable and archive** with your builds (run `make afile`
   first for the archive):

   ```sh
   ./docker/cmd.sh cp build/SLUS_011.15 build/disc/SLUS_011.15
   ./docker/cmd.sh cp build/A_FILE.BIN build/A_FILE.HDT build/disc/
   ```

   Keep the original file sizes and sector layout. XA/STR media and the other
   files stay exactly as dumped.
3. **Rebuild the image:**

   ```sh
   ./docker/cmd.sh mkpsxiso -y -o build/btn.bin -c build/btn.cue build/disc/layout.xml
   ```

4. Boot `build/btn.cue` in an emulator such as DuckStation.

With an unmodified build, the files inside the new image are identical to the
retail files. The raw image can still differ in mastering details such as EDC/ECC
and padding, which do not affect the game. Do not share the resulting image:
it contains the game.

## Credits

- **[coalslav/hmbtn-decomp](https://github.com/coalslav/hmbtn-decomp)** (CC0
  1.0). Function implementations, type definitions, symbol names and source
  organization came from this project. All 13 overlays and their compiler
  support were imported from donor revision `a2dd23e4554154bb34a4c8a09d1a74b4039028dc`,
  then reorganized while preserving their translation units. The full list is in
  [`NOTICE.md`](NOTICE.md).
- The splat, spimdisasm, maspsx, wibo, asm-differ, m2c, decomp-permuter,
  objdiff and mkpsxiso projects, used in the toolchain image.
- The text codec follows the verified font atlas of the BTNx translation
  project.

## Legal

This is an unofficial, non-commercial preservation and research project. It is
not affiliated with or endorsed by Marvelous Inc., Natsume Inc., or Sony
Interactive Entertainment. *Harvest Moon: Back to Nature* is © Marvelous Inc.
(originally Victor Interactive Software); *Harvest Moon* is a trademark of
Natsume Inc. PlayStation and PSY-Q are trademarks of Sony Interactive
Entertainment.

No game executables, standalone assets, reference disassembly or SDK files are
included. Embedded program data and text in the reconstructed C remain subject
to the game owners' rights. See [`NOTICE.md`](NOTICE.md) for exactly what the license covers.
