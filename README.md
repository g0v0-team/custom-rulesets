# custom-rulesets

This project produces patched rulesets to add ruleset id for [g0v0-server](https://github.com/GooGuTeam/g0v0-server)

## Rulesets

| Ruleset   | Repository                                                      | Short Name | Legacy ID |
|-----------|-----------------------------------------------------------------|------------|-----------|
| Sentakki  | [LumpBloom7/sentakki](https://github.com/LumpBloom7/sentakki)   | Sentakki   | 10        |
| tau       | [taulazer/tau](https://github.com/taulazer/tau)                 | tau        | 11        |
| Rush!     | [Beamographic/rush](https://github.com/Beamographic/rush)       | rush       | 12        |
| hishigata | [LumpBloom7/hishigata](https://github.com/LumpBloom7/hishigata) | hishigata  | 13        |
| soyokaze! | [goodtrailer/soyokaze](https://github.com/goodtrailer/soyokaze) | soyokaze   | 14        |

## Patches

Each ruleset has its own patch directory under `patches/<ruleset>/`. Patch files are named with a
zero-padded numeric prefix and applied in lexicographical order (`0001-...`, `0002-...`, ...), so
new patches can be added without modifying existing ones. Dependency version bumps (for example
`0002-osu-game-2026.1204.0.patch`) and API compatibility fixes are kept as patches in the same
directory.

## Releases

Pushing a tag (for example `2026.912.1`) builds every ruleset and publishes the DLLs as a GitHub release.
If a ruleset fails to apply its patches or fails to build, it is skipped with a GitHub annotation
and only the successfully built rulesets are published and registered in the server definitions.

The tag is stamped into the built assemblies, so `Assembly.GetName().Version` returns `{tag}.0`
(for example `2026.912.1.0`) and `AssemblyInformationalVersion` returns `{tag}+{upstream commit}`.
Builds which are not triggered by a tag (scheduled runs and pushes touching `patches/**`) are stamped
with the date-based version of the day instead (for example `2026.912.0`) and are not released.

### Embedded localized resources

Each built ruleset is published as a single `osu.Game.Rulesets.<Name>.dll`. Localized satellite assemblies
produced by the build (`<culture>/osu.Game.Rulesets.<Name>.resources.dll`) are embedded into the main
assembly as manifest resources named `osu.Game.Rulesets.<Name>.satellites.<culture>` by
`tools/EmbedSatellites` (Mono.Cecil) before upload. The client resolves these embedded satellites on
demand through `RulesetStore`, so only the main DLL is downloaded and installed and no culture directories
are shipped next to it.

### Release manifest

Every release publishes a `manifest.json` asset describing the downloadable DLL for each built ruleset.
The manifest is keyed by ruleset short name and records the SHA-256 checksum, file name and size of the
published DLL (including the embedded satellites). The special `$version` key marks the release version
the entries were built for:

```json
{
  "$version": "2026.1219.0",
  "Sentakki": {
    "sha256sum": "<sha256 hex digest>",
    "filename": "osu.Game.Rulesets.Sentakki.dll",
    "size": 123456
  },
  "tau": {
    "sha256sum": "<sha256 hex digest>",
    "filename": "osu.Game.Rulesets.Tau.dll",
    "size": 234567
  }
}
```

The manifest is generated after the localized resources have been embedded, and rulesets that failed to
build are omitted from it. The server reads these release manifests periodically to merge new versions
into its ruleset version table, so `custom_ruleset_version_hash.json` is no longer generated in the server
repository.

## Use CustomRulesetMetadataGenerator to generate metadata for rulesets

Run

```bash
dotnet run --
```

to see available options.

## License

CustomRulesetMetadataGenerator, all patches and workflows are licensed under the [AGPL-3.0 License](LICENSE).

Each ruleset has its own license. Refer to `ruleset-licenses/{ruleset}.txt` for details.
