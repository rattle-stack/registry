# How we review a release

Review the package as a user first. What can you build with it, and which mistakes do the checks actually catch?

## Who owns what

The publisher controls the upstream repository, release and package documentation. RattleStack maintains the search listing, validation rules, links and withdrawal process. Anyone can propose a correction or reproduce a build. A reviewer should make a public note of the tested version, platform, outcome and remaining uncertainty.

## Before accepting a library

1. Verify the upstream owner, release tag, version, declared license and public request. Confirm a new prefix is unambiguous. Compare later releases against the recorded source and maintainers. Resolve disputed ownership before changing a listing.
2. Compare the exact release with the catalog. Start from a trusted copy of the validator. Use `python3 scripts/check_releases.py --root /path/to/candidate --module MODULE`. This checks bytes without installing them. Review the build files and license separately.
3. Read the example and the public guarantees. Check that the evidence matches this version. A clean build, data-only inspection and a tested proof are different claims. Make the scope visible.
4. Confirm the CLI can find and lock the export. Review any changes to a dependency graph, known naming conflicts and the effect on existing pins. Test an upgrade separately from a new project.
5. If a trusted native test is appropriate, use an isolated runner with no secrets or shared writeable caches. Require a passing example and a failing control with the intended diagnostic. Record the exact target and toolchain. The [rebuild workflow](https://github.com/rattle-stack/registry/actions/workflows/rebuild.yml) builds every library of one listed release, with its proofs, from a clean project on such a runner. Start it on the submission's branch before merging and link the run as evidence.
6. After release, check the live listing, direct upstream URL, versioned metadata and a fresh consumer. Do not replace published bytes.

## Grow the maintainer group

A useful first review can be reproducing someone else's example and explaining the result in the existing issue. Reviewers can take responsibility for a library family after contributing fixes or repeatable evidence. Record the scope and a second contact in the repository before handing off responsibility. Authors keep their upstream rights and release process.

## When something goes wrong

Withdraw a broken version with a clear explanation. Keep its original metadata addressable. Repair instructions and article links can be corrected separately. For an incident involving more than one package, identify the affected versions first and verify at least one clean recovery path. See [SECURITY.md](SECURITY.md).
