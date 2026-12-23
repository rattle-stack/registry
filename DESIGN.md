# A registry that gives authors the download

## One source of record

A library owner publishes an exact release archive in their own repository. RattleStack checks and lists its metadata, directs users to the original release and records evidence separately. The original author controls their work, gets the traffic to their release and answers support questions in their own project. RattleStack owns the directory and the installation experience.

This follows the [Bazel registry model](https://bazel.build/external/registry). A registry can publish the module declaration and fetch instructions while an upstream project serves the files. RattleStack adds a searchable index, a page per export and a catalog the CLI can check. Both installation paths use the same SHA-256 digest.

## What happens when I install something?

1. `rattle-stack search` reads the public index. It accepts an offline copy for disconnected work.
2. `show` checks the selected release's catalog against its recorded hash, source and exported target. The CLI does not execute code from listings or download instructions.
3. `new` creates a project with an exact version. `add` previews an edit unless the user chooses `--apply`. Project files record the original release URL, expected digest and selected libraries.
4. A full build runs the toolchain on a trusted host. Bazel fetches the release file and checks the digest. `rattle-stack check --locked` checks both project and build locks. The idea is similar to [uv's locked mode](https://docs.astral.sh/uv/concepts/projects/sync/#automatic-lock-and-sync). A stale lock should be visible.
5. `audit` shows when a locked entry has changed or been withdrawn. `why` explains the dependency that brought a library into the project.

## Release rules

A module and version identify immutable bytes. Following [npm's version policy](https://docs.npmjs.com/cli/v11/commands/npm-publish/) the registry preserves published versions. [Cargo's index](https://doc.rust-lang.org/cargo/reference/registry-index.html) is a useful model for separating checksums from withdrawal state. An old project can still identify its source after we stop recommending a version.

A library can leave the newest release of a module. Its last active version stays available for explicit pinning. Existing pins are never silently upgraded. Changing descriptive text or a link does not require republishing code. Moving ownership requires review.

## How a package earns trust

Packaging checks cover the archive, file list, declared graph and identities. A useful library review also runs an example from another project, as [Cargo does during packaging](https://doc.rust-lang.org/cargo/commands/cargo-package.html). The Rattle-specific step is to ask what the contracts actually guarantee. A negative control should demonstrate the exact mistake the checker is expected to catch.

The [packet example](examples/packet/) builds an independent client from two modules. In the wrong version, reversing two arguments still gives an in-range result. The proof has to detect that the two decoders disagree.

## What we support today

- Public GitHub release ZIPs prepared with Rattle Init, versioned module declarations, target selection inside a module, and projects containing several explicitly pinned modules.
- Author-hosted releases, pull request review, static hosting, downloadable metadata and transparent per-version checks.
- The CLI accepts numeric `X.Y.Z` pins. The initial format supports an external dependency on Rattle itself. General transitive version solving between unrelated modules, private registry credentials and automatic proof review for untrusted code are outside this release.

## What would change the design

The first missing feature to prioritize is the one blocking a real package author. Include a minimal example and their desired outcome, then record what changed in [the tracker](https://github.com/rattle-stack/registry/issues). When a package family has regular outside contributors, give it clear maintainership and a review guide. The [Linux maintainer handbooks](https://docs.kernel.org/process/maintainer-handbooks.html) illustrate how a large community documents expectations per area rather than requiring everyone to know every subsystem.
