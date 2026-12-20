// Copyright (c) 2026 GooGuTeam
// Licensed under the AGPL-3.0 Licence. See the LICENCE file in the repository root for full licence text.

using CommandLine;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using osu.Game.Rulesets;
using System.Security.Cryptography;

namespace CustomRulesetGenerator.SubCommands
{
    [Verb("manifest", HelpText = "Generate a release manifest for custom ruleset DLLs.")]
    public class GenerateManifestOptions : BaseOptions
    {
        [Value(1, MetaName = "version", Required = true, HelpText = "Release version with an optional v prefix.")]
        public required string Version { get; set; }
    }

    public class GenerateManifestCommand(GenerateManifestOptions options) : ISubCommand
    {
        public int Execute()
        {
            string version = options.Version.Trim();
            if (version.StartsWith('v') || version.StartsWith('V'))
                version = version[1..];

            if (string.IsNullOrWhiteSpace(version))
            {
                Console.Error.WriteLine("A release version is required.");
                return 1;
            }

            var manager = new RulesetManager(options.RulesetPath, includeOfficial: false);
            var manifest = new JObject { ["$version"] = version };

            foreach (Ruleset ruleset in manager.GetAllRulesets().OrderBy(r => r.RulesetInfo.OnlineID))
            {
                string path = ruleset.GetType().Assembly.Location;
                using FileStream dll = File.OpenRead(path);
                manifest.Add(ruleset.ShortName, new JObject
                {
                    ["sha256sum"] = Convert.ToHexStringLower(SHA256.HashData(dll)),
                    ["filename"] = Path.GetFileName(path),
                    ["size"] = dll.Length
                });
            }

            string json = manifest.ToString(Formatting.Indented);
            if (options.OutputPath != null)
                File.WriteAllText(options.OutputPath, json);
            else
                Console.WriteLine(json);

            return 0;
        }
    }
}
