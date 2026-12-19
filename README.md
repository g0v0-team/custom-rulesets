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

### Resource packages

Rulesets with localized resources also publish a zip package next to the standalone DLL:

- `osu.Game.Rulesets.<Name>.dll` — the standalone ruleset assembly, used for version hashes and the
  existing single-DLL installation flow;
- `osu.Game.Rulesets.<Name>-<version>.zip` — contains the same `osu.Game.Rulesets.<Name>.dll` at the
  archive root, every `osu.Game.Rulesets.<Name>.resources.dll` under its `<culture>/` directory, and a
  `manifest.json` describing the version, upstream commit, referenced `ppy.osu.Game` version and
  SHA-256 hashes of all files.

Resource packages are built by `scripts/package-ruleset.py` from the publish output and only include
ruleset-owned files (shared framework/game dependencies, `deps.json` and symbols are excluded).

## Use CustomRulesetMetadataGenerator to generate metadata for rulesets

Run

```bash
dotnet run --
```

to see available options.

## License

CustomRulesetMetadataGenerator, all patches and workflows are licensed under the [AGPL-3.0 License](LICENSE).

Each ruleset has its own license. Refer to `ruleset-licenses/{ruleset}.txt` for details.
