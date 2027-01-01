<a href="https://rattle-stack.github.io/registry/"><img src=".github/brand/banner.png" width="100%" alt="RattleStack Registry · Find a Rattle package and see who built it"></a>

# RattleStack Registry

[![Check and publish](https://github.com/rattle-stack/registry/actions/workflows/registry.yml/badge.svg)](https://github.com/rattle-stack/registry/actions/workflows/registry.yml)
[![Live install and proof checks](https://github.com/rattle-stack/registry/actions/workflows/consumer.yml/badge.svg)](https://github.com/rattle-stack/registry/actions/workflows/consumer.yml)

[**Browse packages**](https://rattle-stack.github.io/registry/) · [Submit a library](CONTRIBUTING.md) · [Community](https://github.com/rattle-stack/registry/discussions) · [Understand a check](SECURITY.md) · [Report a problem](https://github.com/rattle-stack/registry/issues)

Find Rattle libraries, choose a release and see who maintains it. The registry publishes metadata. **Library downloads come directly from each author's GitHub release.** Every library page shows its source, dependencies, license, release digest and the scope of available checks.

**Start here** · [Packet reader](https://rattle-stack.github.io/registry/packages/core-binary/) · [Command-line tools](https://rattle-stack.github.io/registry/packages/rattle-init/) · [Project roadmap](https://github.com/rattle-stack/core/issues/9)

## Try one package

In a Python 3.11+ virtual environment, try a packet reader without installing a compiler.

```sh
python3 -m pip install "rattle-init==0.17.0"
rattle-stack search packet
rattle-stack show core-binary
rattle-stack new packets --with core-binary@0.18.0
cd packets
rattle-stack why bytes
rattle-stack audit
rattle-stack check --dry-run
```

The packet reader depends on the byte library. The other Core targets stay outside the build. The last command previews what a Linux build would run. See the [CLI guide](https://github.com/rattle-stack/tools/blob/main/init/REGISTRY.md) or [compare two independent packet readers](examples/packet/) in a real Rattle program.

## Try a game replay

With the installer above, one command replays a game that pays a reward twice.

```sh
rattle-stack demo
```

It reads four recorded moves from two versions of [Mothlight Vault](https://github.com/rattle-stack/tools/blob/rattle-init-v0.17.0/init/MACHINE.md) and shows the shortest replay of the second payment. Compare the recorded turns with the intended rules, then inspect the generated Rattle model. The check covers those turns and rules. No game code, compiler or model runs.

To let a coding assistant read a project you have chosen, see the [MCP guide](https://github.com/rattle-stack/tools/blob/rattle-init-v0.17.0/init/MCP.md). It offers ten read-only tools over stdio after `python3 -m pip install "rattle-init[mcp]==0.10.0"`.

## Search offline

For a complete walkthrough without a network connection, get the [offline starter kit](https://github.com/rattle-stack/tools/releases/download/rattle-init-v0.17.0/RattleStack-Starter-0.17.0.zip) and [its checksum](https://github.com/rattle-stack/tools/releases/download/rattle-init-v0.17.0/RattleStack-Starter-0.17.0.zip.sha256). It includes the released Python packages, the game replay, a working two-module example, a saved copy of this registry and the VS Code extension. The [0.5.0 kit](https://github.com/rattle-stack/tools/releases/download/rattle-init-v0.5.0/RattleStack-Starter-0.5.0.zip) remains available.

Download the [index snapshot](https://rattle-stack.github.io/registry/registry-snapshot.zip) and its [checksum](https://rattle-stack.github.io/registry/registry-snapshot.zip.sha256). Check the digest before unpacking it. From the directory where you unpacked it, run the following.

```sh
rattle-stack --index registry/index.json search packet
rattle-stack --index registry/index.json show core-binary
```

The ZIP contains only JSON metadata. It has no compiler or library source files. Save the checksum with your snapshot. A snapshot reflects withdrawals known when it was generated. Run an online audit before upgrading.

## Use Bazel directly

If you already have a trusted Rattle project with a working toolchain, put these lines in its `.bazelrc`.

```text
common --registry=https://rattle-stack.github.io/registry
common --registry=https://bcr.bazel.build
```

Keep your existing Rattle toolchain override. Add this dependency to the root `MODULE.bazel`.

```starlark
bazel_dep(name = "rattlestack_core", version = "0.21.0")
```

Then add `"@rattlestack_core//binary:stack_binary"` to your target's `deps`. Review the [pinned inputs](https://rattle-stack.github.io/registry/modules/rattlestack_core/0.21.0/source.json) before building, and commit the resulting Bazel lock. The Rattle compiler has its own [setup requirements](https://github.com/rattle-stack/core#build-and-check).

## How the registry works

Each release lives in `packages/MODULE/VERSION/`. Its three files describe the original archive, exact module declaration and listing. The generator builds a [Bazel index](https://bazel.build/external/registry) and the [search catalog](https://rattle-stack.github.io/registry/index.json) from the same files. Link to a package by its stable ID, such as [core-binary](https://rattle-stack.github.io/registry/packages/core-binary/).

Copy the full selector from a library row to pin the exact version. Direct dependencies are the targets the author lists. Indirect dependencies are the additional targets those imports need. The reverse links show other exports in the same release that use this one.

Coding agents can read the whole directory as plain text in [llms.txt](https://rattle-stack.github.io/registry/llms.txt), or with every install and usage snippet in [llms-full.txt](https://rattle-stack.github.io/registry/llms-full.txt).

[Contributing](CONTRIBUTING.md) explains publishing, corrections and withdrawals. The [review guide](MAINTAINERS.md) explains what maintainers check and how to help. Read the [design notes](DESIGN.md) for how both installation paths work, what gets pinned and what remains outside this release.

## Build a local copy

Use Python 3.11+ and Node 22+ from a trusted checkout. Choose a new output directory.

```sh
python3 -B scripts/build.py --output public
python3 -B -m unittest discover -s tests
REGISTRY_INDEX=public/index.json node --test site/_tests/*.test.mjs
python3 -B scripts/check_client.py public/index.json
python3 -m http.server --bind 127.0.0.1 --directory public 8080
```

The fourth command requires the installed RattleStack CLI. Open [the local directory](http://127.0.0.1:8080/). To see how a client works offline, run `rattle-stack --index public/index.json search` in another terminal.

The client check creates a temporary project for every active version of every listed export. It checks the exact archive digest and the full dependency tree against that version's catalog. No submitted package gets compiled.

After deployment, `python3 -B scripts/check_live.py` compares the public site, package pages, catalog records and offline ZIP with a fresh build of the same commit. Use the deployed commit for this check. The [standalone consumer](examples/packet/) separately builds two reviewed packages from the live registry and repeats the build with a frozen lock.

RattleStack is an independent project. [Rattle](https://github.com/anthropics/rattle) is an unaudited research preview. Registry code is [Apache-2.0](LICENSE). Authors retain their own licenses and control of their releases.
