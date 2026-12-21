# Releasing OneSheet

The owner does these steps. Displays are only offered a new version when a tag is pushed.

## Once

1. On GitHub, open **Settings**, then **Pages**, and choose **Source: GitHub Actions**.
2. Make sure two-step verification is on for the account that can push tags.

## Make a release

The version is written once, in `pyproject.toml`. Before tagging:

1. Change `version` in `pyproject.toml` to the new version.
2. Add a section for the same version to `CHANGELOG.md`. Write it for the people who use OneSheet: what changes for them, in plain words.
3. Commit the change and push it to `main`.
4. Tag that commit on `main` and push the tag. For example, for version 1.0.0:

```sh
git tag v1.0.0
git push origin v1.0.0
```

For a trial release, use a tag with a suffix, such as `v1.0.0-rc1`. GitHub marks it as a trial, so displays are never offered it.

The release workflow checks the tag, runs every check and the ARM install tests, builds `onesheet-1.0.0-arm64.tar.gz` and `release.json`, and then publishes the release with the notes from `CHANGELOG.md`. If any step fails, no release is published. Only the last job can write to the repository.

## Take back a bad release

Displays are never offered an older version, so publish a higher one. Do not move or delete a tag that was already used, and do not replace an archive in place.

For example, if 1.0.0 is bad:

1. Fix the problem.
2. Set the version in `pyproject.toml` to 1.0.1 and add a `CHANGELOG.md` section for 1.0.1.
3. Commit and push to `main`, then tag and push `v1.0.1`.

Installations on 1.0.0 will see 1.0.1 on the Updates page. Anyone who hasn't installed yet gets 1.0.1 from the guide. You can also mark the bad release on GitHub so people know not to use it, but keep its tag and its notes.
