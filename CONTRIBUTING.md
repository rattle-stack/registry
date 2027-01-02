# Publish a Rattle package

If people can use your library, we want to help them find it. You keep the source repository, release files and support channel. Each listing names its author and links directly to those places.

**The easiest first step is the [listing form](https://github.com/rattle-stack/registry/issues/new?template=package.yml).** Show a tiny example, a tagged release and what you tested. You can also suggest a tool through the form. Existing projects do not need to adopt our tooling to start a conversation.

## Prepare a reusable library

1. Start from the [package manifest example](https://github.com/rattle-stack/tools/blob/rattle-init-v0.21.0/init/examples/sample_data/rattle-package.json) and [author guide](https://github.com/rattle-stack/tools/blob/rattle-init-v0.21.0/init/PUBLISH.md). Include only the intended sources, build files, proofs, license and applicable notices.
2. Use the literal module name and version from your manifest in `MODULE.bazel`. The first registry format accepts modules that depend only on Rattle itself. Several exports from the same module can depend on each other. Projects can combine multiple independently published modules.
3. From the library root in a Python 3.11+ virtual environment, replace the example repository, author, prefix and license below with your own.

```sh
python3 -m pip install "rattle-init==0.21.0"
rattle-stack prepare rattle-package.json \
  --source https://github.com/OWNER/REPOSITORY \
  --author "Your team" --license Apache-2.0 --prefix packets --dry-run
```

Review the entire file list. Replace `--dry-run` with `--out ../release` to write into a new sibling folder. No files are uploaded. Your repository needs its own actual license. The license option only describes it.

4. Inspect `details.json`. Describe what a caller gets, show two or three lines of use, and link the checks for this version. Mark untested work plainly. You can supply this information at packaging time with `--details`.
5. Test the archive as a consumer. Include an edge case or a deliberately failing example that exercises the important guarantee. Attach the named ZIP and checksum to the matching GitHub release under `vX.Y.Z`. Keep the bytes of published releases stable.
6. In a fork of this registry, copy only `packages/MODULE/VERSION/` into the matching path. Open a pull request referencing your release. We do not need collaborator access or credentials.

## What goes in a listing

| File | Why |
| --- | --- |
| `MODULE.bazel` | The exact declaration from the archive for Bazel resolution |
| `catalog.json` | Release URL, checksum, source inventory, targets and dependency graph |
| `details.json` | Authors, links, license, examples and a description of test coverage |

A namespace belongs to one module and its original project. Use a descriptive prefix such as `packets` rather than a name implying official status. An export called `wire` then appears as `packets-wire`. Resolve transfers directly with the current maintainer. Contributors should supply public evidence of a transfer and keep old releases attributable.

## Review an entry

From a trusted checkout run the following. Choose a new output folder for each build.

```sh
python3 -B scripts/build.py --output public
python3 -B -m unittest discover -s tests
REGISTRY_INDEX=public/index.json node --test site/_tests/*.test.mjs
python3 -B scripts/check_releases.py --module sample_data
```

The last command fetches a release ZIP without executing it. For a pre-merge review, run the trusted copy of the checker from the base branch with `--root /path/to/proposed/tree`. Check the source, archive contents, license, build rules, names and claims before merging. Keep untrusted builds away from secrets and shared caches. A public entry records its exact test scope. It is never a general safety certification.

## Corrections and withdrawals

Fix wording in `details.json` without moving the author or changing the archive. Publish a new version for changed code. For a compromised or broken version, open a report with the package ID or use the [security guide](SECURITY.md) for sensitive details. An entry in `withdrawn.json` maps `module@version` to a plain-language reason. It prevents new selections while preserving historical metadata. Existing users can run `rattle-stack audit` to find affected pins.

## Share a listing

After merge, use **Copy link** on the package page for a stable URL. The **README badge** section offers optional Markdown for your own repository. It displays the listed version and links back to the package page. Your name, original release, source and documentation stay visible there.
