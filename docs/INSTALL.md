# Installing DRIFT Assurance

**English** · [Italiano](INSTALL.it.md) · [Practical Guide](GUIDE.md) · [Editions](../EDITIONS.md)

DRIFT Assurance (`rad-ox/drift`) is the release gate for owner-approved behaviour contracts and verifiable proofs, not Pact's Drift ([provider API drift checker, May 22, 2026](https://docs.pact.io/blog/2026/05/22/pact-open-source-update-may-2026)). The CLI command `drift`, package names, and repository URLs are unchanged.

The `drift` CLI has optional parts: an agent skill, a JUnit /
Scala MUnit bridge and Maven plugin for JVM projects, and zero-dependency
bridges for JavaScript (`drift.mjs`), Python (`drift.py`), Go (`bridges/go`), Rust (`drift_rust`),
V (`drift_v`), C++20 (`drift_cpp.hpp`), C# (`Drift.cs`), GDScript (`drift.gd`),
PHP (`Drift.php`), COBOL (`drift_cobol.py`), and legacy JUnit 4 (`DriftJUnit4.java`).
The installer puts all of them in your user account. It
needs no administrator rights, installs offline from an extracted release
archive, and one command removes everything it installed. Installation from
a clone without local binaries downloads the matching release archive.

Setting up GitHub Actions instead? The [one-page CI quickstart](workflows/github-actions.md#quickstart-choose-your-ci-mode-1-page-copy-paste) starts with the MIT verifier, which needs no local CLI installation.

## In short

| | Ubuntu and other Linux | macOS (Apple Silicon & Intel) | Windows 10 and 11 |
|---|---|---|---|
| You receive | `drift-0.15.0-linux-x64.tar.gz` | `drift-0.15.0-macos-arm64.tar.gz` or `drift-0.15.0-macos-x64.tar.gz` | `drift-0.15.0-windows-x64.zip` |
| Install | `tar -xzf drift-0.15.0-linux-x64.tar.gz`<br>`./drift-0.15.0-linux-x64/install.sh` | `tar -xzf drift-0.15.0-macos-arm64.tar.gz`<br>`./drift-0.15.0-macos-arm64/install.sh` | Extract the zip, double-click `install.cmd` |
| Check | `drift version` | `drift version` | `drift version` in a new terminal |
| Remove | `~/.local/share/drift/install.sh --uninstall` | `~/.local/share/drift/install.sh --uninstall` | Settings › Apps › DRIFT › Uninstall |

> **Installing directly from the public GitHub repository (`rad-ox/drift`) or `skills.sh`:**
> - **Repository clone**: run `./install.sh` on Linux or macOS, or `.\install.cmd` on Windows, directly from the repository root (the installer downloads the matching platform archive from GitHub Releases and fails closed on `SHA256SUMS`, the pinned `release/RELEASE_SIGNERS` OpenSSH signature, and `release/tuf/root.json` TUF metadata; set `DRIFT_ALLOW_UNVERIFIED_DOWNLOAD=1` only to opt out when local trust roots are absent).
> - **`skills.sh` (`npx skills add rad-ox/drift`)**: installs only the pure Agent Skills (`skills/drift` and `skills/drift-review`, with no bundled downloaders so the agent never installs binaries autonomously). Install the `drift` CLI separately by running `./install.sh` / `.\install.cmd` (full SHA-256 + OpenSSH + TUF verification) or the root-level `sh install-cli.sh` (Linux/macOS) / `install-cli.ps1` (Windows), which fail closed on `release/RELEASE_SIGNERS` (`SHA256SUMS.sig` via `ssh-keygen`) and the exact 64-hex `SHA256SUMS` digest (`DRIFT_ALLOW_UNVERIFIED_DOWNLOAD=1` bypasses only the OpenSSH signature check, never `SHA256SUMS`).

Obtain the archive (and `SHA256SUMS`, when distributed alongside it) through a
trusted channel; each archive also carries an internal `SHA256SUMS` covering
every packaged file. The checksum detects accidental damage, not who created
the package; for authenticity, compare its value over a separate trusted
channel.

## What you need

- **Linux**: Ubuntu 20.04 or later, or any 64-bit x86 Linux (the binary is static and needs no libraries).
- **macOS**: macOS 12+ on Apple Silicon (`macos-arm64`) or Intel (`macos-x64`).
- **Windows**: Windows 10 or 11, 64-bit (`windows-x64`).
- Only for the JUnit 5 bridge (`drift-junit`) and Maven plugin (`drift-maven-plugin`): JDK 25 LTS (17+ supported) and Maven 3.6.3 or later (for legacy Java 6–8 / JUnit 4 monoliths, use `bridges/legacy/junit4/DriftJUnit4.java`).
- Only for the JavaScript or Python bridge: Node.js 24 LTS (18+ supported) or Python 3.14 (3.11+ supported).
  `drift` itself needs nothing else.
- Only for the skill: an agent that reads skills from `~/.copilot/skills` or
  `~/.agents/skills`, such as GitHub Copilot CLI, Claude Code, Codex, or Pi.

## Ubuntu and other Linux

1. If you received `SHA256SUMS` alongside the archive, put both in one folder,
   open a terminal there and check the archive:

   ```bash
   sha256sum --ignore-missing -c SHA256SUMS
   ```

   You should see `drift-0.15.0-linux-x64.tar.gz: OK`. Anything else means a
   damaged or different file: ask for it again. (If you received only the
   `.tar.gz`, step 2 verifies the internal `SHA256SUMS` inside the archive.)
2. Extract and install:

   ```bash
   tar -xzf drift-0.15.0-linux-x64.tar.gz
   (cd drift-0.15.0-linux-x64 && sha256sum -c SHA256SUMS)
   ./drift-0.15.0-linux-x64/install.sh
   ```

   Every step prints `✓`. A line with `!` tells you what to do next, for
   example `~/.local/bin enters PATH at your next login; in this terminal
   run: . ~/.profile`.
3. Check: `drift version` prints `drift 0.15.0 (schema 0.3, digest dr2, build <id>)`,
   where `<id>` names the source the package was built from (the build field
   is omitted when unknown). Contracts and profiles use schema **`0.3`**
   with independent `dr2b` / `dr2a` seals (`.drift/config.toml` seals with `dr1`); see the [guide](GUIDE.md).

You can delete the extracted folder afterwards.

## Windows 10 and 11

1. If you received `SHA256SUMS` alongside the zip, put both in one folder, open
   PowerShell there and check the download:

   ```powershell
   (Get-FileHash .\drift-0.15.0-windows-x64.zip).Hash -eq (-split (Select-String windows-x64 .\SHA256SUMS).Line)[0]
   ```

   You should see `True`. (The extracted folder also includes an internal
   `SHA256SUMS` listing every file in the package.)
2. Right-click the zip, choose **Extract All…**, then **Extract**.
3. In the extracted folder, double-click **`install.cmd`**. A window shows
   every step and waits for Enter at the end. From a terminal, run
   `.\install.cmd` instead.
4. Open a **new** terminal, because the PATH changes only for new windows,
   and run `drift version`.

The installer adds `drift` to your user PATH and lists DRIFT in Settings ›
Apps. You can delete the extracted folder afterwards.

## What goes where

| | Linux & macOS | Windows |
|---|---|---|
| Command | `~/.local/bin/drift`, `~/.local/bin/drift-ask-ui`, `~/.local/bin/drift-map-ui` | `%LOCALAPPDATA%\Programs\drift\bin\drift.exe`, `drift-ask-ui.cmd` |
| Desktop review UI & Flow Explorer | `~/.local/share/drift/ui/` (prefs in `~/.config/drift/ui.toml`), `~/.local/share/drift/map-ui/` | `%LOCALAPPDATA%\Programs\drift\ui\` (prefs in `%APPDATA%\drift\ui.toml`), `%LOCALAPPDATA%\Programs\drift\map-ui\` |
| Guide, example, schemas, verifier, uninstaller | `~/.local/share/drift/` | `%LOCALAPPDATA%\Programs\drift\` |
| JS and Python bridges | `~/.local/share/drift/bridges/drift.mjs`, `drift.py` | `%LOCALAPPDATA%\Programs\drift\bridges\drift.mjs`, `drift.py` |
| Agent skill | `~/.copilot/skills/drift/`, `drift-review/` (and `~/.agents/skills/` when present or with `--hooks`) | `%USERPROFILE%\.copilot\skills\drift\`, `drift-review\` (and `%USERPROFILE%\.agents\skills\`) |
| Agent hooks (opt-in) | `~/.pi/agent/extensions/drift.ts`, `~/.copilot/hooks/drift.json`, `~/.codex/hooks.json`, `~/.claude/settings.json` | `%USERPROFILE%\.pi\agent\extensions\drift.ts`, `%USERPROFILE%\.copilot\hooks\drift.json` |
| JUnit bridge | `~/.m2/repository/io/github/rad-ox/drift-junit/0.15.0/` | `%USERPROFILE%\.m2\repository\io\github\rad-ox\drift-junit\0.15.0\` |
| Maven plugin | `~/.m2/repository/io/github/rad-ox/drift-maven-plugin/0.15.0/` | `%USERPROFILE%\.m2\repository\io\github\rad-ox\drift-maven-plugin\0.15.0\` |
| Settings changed | none: the installer only prints a PATH hint | user PATH and an entry in Settings › Apps |

If `~/.m2/settings.xml` sets `<localRepository>`, the bridge and the plugin
go there.
Shell profiles are never edited.

## Options

| Linux & macOS: `install.sh` | Windows: `install.cmd` | Effect |
|---|---|---|
| `--prefix DIR` | `-Prefix DIR` | install elsewhere; on Linux & macOS into `DIR/bin` and `DIR/share/drift` |
| `--skills-dir DIR` | `-SkillsDir DIR` | use another agent skills folder |
| `--no-skill` | `-NoSkill` | skip the agent skill |
| `--hooks` | `-Hooks` | install automatic hooks/extensions for detected agents (Pi, Copilot, Claude, Codex, Cursor, Gemini) |
| `--no-hooks` | `-NoHooks` | skip automatic hooks without prompting |
| `--update-check` | `-UpdateCheck` | install hooks with the optional session-start GitHub release check |
| `--no-update-check` | `-NoUpdateCheck` | omit or remove only the release-check component |
| `--hooks-dir DIR` | `-HooksDir DIR` | install the automatic hook file into `DIR/drift.json` |
| `--maven-repo DIR` | `-MavenRepo DIR` | use another local Maven repository |
| `--no-maven` | `-NoMaven` | skip the JUnit bridge and the Maven plugin |
| | `-NoPath` | leave the user PATH alone |
| `--dry-run` | `-DryRun` | show the steps and change nothing |
| `--uninstall` | `-Uninstall` | remove what was installed |
| `--lang en` or `--lang it` | `-Lang en` or `-Lang it` | message language; the default follows the system |
| `--help` | `-Help` | list every option |

`DRIFT_LANG=it` also selects Italian, and `NO_COLOR=1` turns colours off.

With hooks enabled, interactive installation asks separately whether to install
release checks (default **Yes**). Unattended installation without a choice
keeps an existing selection; a fresh unattended installation omits the component.
Installation from an extracted archive stays offline; a clone may bootstrap
its binary from GitHub Releases. A selected component checks `rad-ox/drift`
at session start/resume in DRIFT areas and only reports newer stable releases:
it never downloads or installs an update. Failures do not block the session.
Use `DRIFT_UPDATE_CHECK=0` to disable requests temporarily. The installed
`hooks/release/release-policy.json` declares the repository and deadlines
(2 seconds for the request, 3 seconds total). Source installation uses the
same optional prompt; `make install UPDATE_CHECK=0` omits it explicitly.
Declining removes the component without removing ordinary DRIFT hooks.
The POSIX component requires Python 3; Windows uses its native PowerShell.

## First steps

The installer leaves a small example next to this guide (plus a runnable live HTTP Hello Gate in `example/hello-js`):

```bash
drift check ~/.local/share/drift/example/.drift                                    # prints: ok: 3 file(s)
drift review ~/.local/share/drift/example/.drift --brief                           # deterministic review packet
drift show ~/.local/share/drift/example/.drift/contracts/item-get.toml --as json   # resolved view for tests
cp -R ~/.local/share/drift/example/hello-js /tmp/hello-js && (cd /tmp/hello-js && drift run --events ./ev --gate -- node --test)
drift help
drift explain DR-E601
```

On Windows the example is in `$env:LOCALAPPDATA\Programs\drift\example\.drift`.
An agent that reads `~/.copilot/skills` finds `drift` for the contract
lifecycle and `drift-review` for owner review when it next starts.

## Maven and Scala / sbt projects (JUnit / MUnit bridge and plugin)

Add the test dependency and the plugin to the project's `pom.xml`. The
installed skill explains how to tag tests, in `references/jvm-bridge.md`.

```xml
<dependency>
  <groupId>io.github.rad-ox</groupId>
  <artifactId>drift-junit</artifactId>
  <version>0.15.0</version>
  <scope>test</scope>
</dependency>
```

```xml
<plugin>
  <groupId>io.github.rad-ox</groupId>
  <artifactId>drift-maven-plugin</artifactId>
  <version>0.15.0</version>
  <executions>
    <execution>
      <goals>
        <goal>prepare</goal>
        <goal>gate</goal>
      </goals>
    </execution>
  </executions>
</plugin>
```

Then one command, the same on Linux and Windows, exports the contracts, runs
the tests and asks the gate:

```bash
mvn verify
```

In **Scala 3 / sbt** projects (such as MUnit `FunSuite`), resolve `drift-junit`
from the local Maven repository in `build.sbt`:

```scala
scalaVersion := "3.9.0"
resolvers += Resolver.mavenLocal
libraryDependencies += "io.github.rad-ox" % "drift-junit" % "0.15.0" % Test
Test / fork := true
Test / javaOptions ++= Seq(
  s"-Ddrift.resolved=${baseDirectory.value}/target/drift/resolved",
  s"-Ddrift.events=${baseDirectory.value}/target/drift/events"
)
```

Then export the views, run `sbt test` (calling `Drift.expect(contract, caseId, level)`
and `c.verify(...)` inside each test), and check the gate:

```bash
drift show .drift/contracts --as json --out target/drift/resolved
sbt test
drift gate .drift/contracts --events target/drift/events
```

- The build fails when a contract is not green and prints why. A test run
  again replaces its earlier result; `mvn clean verify` starts over.
- The plugin runs the installed `drift`; `-Ddrift.skip` turns it off.
- If the surefire configuration sets its own `<argLine>`, put `@{argLine}`
  in it.
- The first build downloads JUnit and the Maven plugins like any Maven
  build, so it needs network access or a mirror.

Without the plugin, on Linux:

```bash
drift show .drift/contracts --as json --out target/drift/resolved
mvn test -Ddrift.resolved="$PWD/target/drift/resolved" -Ddrift.events="$PWD/target/drift/events.jsonl"
drift gate .drift/contracts --events target/drift/events.jsonl
```

On Windows, in PowerShell:

```powershell
drift show .drift\contracts --as json --out target\drift\resolved
mvn test "-Ddrift.resolved=$PWD\target\drift\resolved" "-Ddrift.events=$PWD\target\drift\events.jsonl"
drift gate .drift\contracts --events target\drift\events.jsonl
```

In PowerShell, quote every `-D...` argument; without quotes PowerShell
splits it at the dot.

## JavaScript and Python projects (`drift.mjs` and `drift.py`)

The installer places the zero-dependency JavaScript and Python 3 bridges in
`~/.local/share/drift/bridges/` on Linux and
`%LOCALAPPDATA%\Programs\drift\bridges\` on Windows (also at `bridges/drift.mjs`,
`bridges/drift-bridge-0.15.0.tgz`, and `bridges/drift.py` inside the extracted
package). Never copy `drift.mjs` or `drift.py` alone without their sibling
modules:
- **JavaScript / TypeScript**: install from npm with `npm i -D @rad-ox/drift-bridge`,
  or for offline repositories copy `bridges/drift-bridge-0.15.0.tgz` into your
  repository's `vendor/` folder and run `npm install -D ./vendor/drift-bridge-0.15.0.tgz`
  so `package-lock.json` stays portable across clones and offline CI (`npm ci --offline`),
  or import directly from `~/.local/share/drift/bridges/drift.mjs` in local throwaway
  checks (Node ESM ignores `NODE_PATH`).
- **Python 3**: install the standalone MIT test bridge from PyPI with
  `pip install rad-ox-drift-bridge` (supports `from drift_bridge import run_drift_case`
  and `import drift`), or for offline checkouts pass
  `PYTHONPATH="$HOME/.local/share/drift/bridges"` (on Windows PowerShell:
  `$env:PYTHONPATH = "$env:LOCALAPPDATA\Programs\drift\bridges"`). For
  zero-binary CI proof verification without the native CLI, install
  `pip install rad-ox-drift-verify`.

In **JavaScript / TypeScript** (`node --test`, Vitest or Jest):

```js
import { test } from 'node:test';
import { runDriftCase } from '@rad-ox/drift-bridge';

test('returns item', async (t) => {
  await runDriftCase({ contract: 'item-get', t, cases: ['found'], level: 'http' }, async (d) => {
    const res = await send(d.when('found', 'request'));
    await d.check('found', { status: res.status, name: res.body.name });
  });
});
```

Under Vitest or Jest, pass `test: 'ItemTest#returns_item'` instead of the
`node:test` context `t`.

In **Python 3** (`pytest` or `python3 -m unittest`, via `pip install rad-ox-drift-bridge` or offline `PYTHONPATH`):

```python
from drift import run_drift_case  # or: from drift_bridge import run_drift_case (PyPI wheel)

def test_found():
    def verify(d):
        res = send(d.when("found", "request"))
        d.check("found", {"status": res.status, "name": res.name})

    run_drift_case(
        contract="item-get",
        test="test_items.py#test_found",
        cases=["found"],
        level="http",
        fn=verify,
    )
```

Export the resolved views, run the test suite and check the gate:

```bash
drift show .drift/contracts --as json --out .drift/resolved
DRIFT_RESOLVED=.drift/resolved DRIFT_EVENTS=.drift/events node --test   # or npx vitest run, npx jest, pytest
drift gate .drift/contracts --events .drift/events
```

When `DRIFT_RESOLVED` and `DRIFT_EVENTS` are unset and `drift` is on `PATH`,
both bridges auto-resolve `.drift/contracts` (or `.drift/resolved` /
`.drift-work/resolved`) and write events to `.drift/events` (or
`.drift-work/events`), so running `node --test` or `pytest` followed by
`drift gate` also works directly from the area root. Use
`drift select --changed <file>... --files` (or `selectFiles` / `select_files`)
to pass only the affected test files to `node --test` or `pytest`.

| Environment variable | Purpose |
|---|---|
| `DRIFT_RESOLVED` | Directory or `.json` file of exported contract views (auto-resolved from `.drift/` or `.drift-work/resolved` when unset) |
| `DRIFT_EVENTS` | Output file or directory for `.jsonl` proof events and `.meta.json` inventories (defaults to `.drift/events` or `.drift-work/events`) |
| `DRIFT_CLI` | Path to the `drift` executable used when auto-resolving `.drift/contracts` (when `drift` is not on `PATH`) |
| `DRIFT_SNAPSHOT` | Git tree OID recorded in `.meta.json` sidecars for snapshot-backed reuse |

## Update

Run the installer of the newer package. It replaces `drift` and the skills and
adds the new bridge and plugin versions. Older versions stay, because
projects may still use them.

## Uninstall

- Linux & macOS: `~/.local/share/drift/install.sh --uninstall`. If you installed with
  `--prefix DIR`, run `DIR/share/drift/install.sh --uninstall`.
- Windows: Settings › Apps › Installed apps › DRIFT › Uninstall, or run
  `%LOCALAPPDATA%\Programs\drift\uninstall.cmd`.

Uninstall removes exactly what the installer recorded in its manifest. Your
contracts and projects are not touched.

## Troubleshooting

**`drift: command not found` on Linux.** Run `. ~/.profile` or log in again.
If that does not help, add the line the installer printed, such as
`export PATH="$HOME/.local/bin:$PATH"`, to `~/.bashrc`.

**`drift` is not recognized on Windows.** Open a new terminal. A terminal
started from a window that was open before the install keeps the old PATH;
sign out and back in if needed. With `-NoPath`, call `drift.exe` by its full
path.

**"Running scripts is disabled on this system".** Start `install.cmd`, not
`install.ps1`: it allows the script for this run only. If your organisation
enforces a policy, ask IT, or copy `bin\drift.exe` to a folder on your PATH
and the bundled directories under `skill\` to `%USERPROFILE%\.copilot\skills\` by hand.

**Windows asks whether to run `install.cmd`, or blocks `drift.exe`.** The
files are not signed and came from another computer. Choose **Run**; to avoid
the question, unblock the zip before extracting it: right-click › Properties ›
Unblock, or `Unblock-File .\drift-0.15.0-windows-x64.zip`. If company rules
block programs in `%LOCALAPPDATA%`, install with `-Prefix` into an allowed
folder or ask IT.

**Maven: `Could not find artifact io.github.rad-ox:drift-junit:jar:0.15.0`** (or
`drift-maven-plugin`). Maven uses a different local repository than the
installer did, for example through `-Dmaven.repo.local` or a settings file in
another place. Run the installer again with `--maven-repo DIR` or
`-MavenRepo DIR` pointing to it.

**Maven: "... is drift X, the plugin is Y".** The `drift` on PATH and the
plugin come from different versions. Install the package of the plugin's
version, or point the plugin to a matching `drift` with `-Ddrift.cli=PATH`.

**Odd characters in exported JSON on Windows.** Export with `--out`, or with
the plugin: `drift` then writes the files itself. A view redirected with `>`
needs `[Console]::OutputEncoding = [Text.Encoding]::UTF8` first in Windows
PowerShell 5.1 and PowerShell 7.0 to 7.3. The bridge reads UTF-8 and UTF-16
files, with or without a byte order mark.

**Line endings.** Contracts with Windows line endings (CRLF) check, format
and approve the same as with LF; `drift fmt` writes LF.

**Proxy.** Installation from an extracted release archive is offline. Clone
bootstrap downloads use HTTPS; configure your proxy for `curl` or `wget`.
Maven dependency downloads use Maven's own proxy settings; configure
its proxy in `~/.m2/settings.xml`.

**macOS Gatekeeper quarantine.** If macOS blocks the unsigned binary downloaded
from a browser, clear the quarantine attribute on the extracted folder before
running `install.sh`: `xattr -dr com.apple.quarantine ./drift-0.15.0-macos-*`.
