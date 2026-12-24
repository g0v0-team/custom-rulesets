// Copyright (c) 2026 GooGuTeam
// Licensed under the AGPL-3.0 Licence. See the LICENCE file in the repository root for full licence text.

using System.Text.RegularExpressions;
using Mono.Cecil;

namespace EmbedSatellites;

/// <summary>
/// Embeds the localized satellite assemblies of a published ruleset DLL into the main assembly as manifest
/// resources named <c>&lt;AssemblyName&gt;.satellites.&lt;culture&gt;</c>. The game client resolves them on demand
/// from the main assembly, so a ruleset ships as a single DLL without culture directories.
/// </summary>
internal static class Program
{
    private const string satellite_suffix = ".resources.dll";

    private static readonly Regex culture_pattern = new(@"^[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*$", RegexOptions.Compiled);

    private static int Main(string[] args)
    {
        if (args.Length != 3)
        {
            Console.Error.WriteLine("usage: EmbedSatellites <publish-dir> <main-dll-name> <output-path>");
            return 2;
        }

        try
        {
            return run(args[0], args[1], args[2]);
        }
        catch (InvalidOperationException ex)
        {
            Console.Error.WriteLine($"error: {ex.Message}");
            return 1;
        }
    }

    private static int run(string publishDir, string dllName, string outputPath)
    {
        if (Path.GetFileName(dllName) != dllName || !dllName.EndsWith(".dll", StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException($"invalid main assembly file name: '{dllName}'");
        if (!Directory.Exists(publishDir))
            throw new InvalidOperationException($"publish directory not found: {publishDir}");

        string mainPath = Path.Combine(publishDir, dllName);
        if (!File.Exists(mainPath))
            throw new InvalidOperationException($"main assembly not found: {mainPath}");

        string assemblyName = dllName[..^".dll".Length];
        List<(string culture, string path)> satellites = collectSatellites(publishDir, $"{assemblyName}{satellite_suffix}");

        string fullOutputPath = Path.GetFullPath(outputPath);
        Directory.CreateDirectory(Path.GetDirectoryName(fullOutputPath)!);
        string temporaryPath = fullOutputPath + ".tmp";

        try
        {
            if (satellites.Count == 0)
            {
                File.Copy(mainPath, temporaryPath, overwrite: true);
                Console.WriteLine($"No satellite assemblies found for {assemblyName}; copied the main assembly unchanged.");
            }
            else
            {
                embedSatellites(publishDir, mainPath, assemblyName, satellites, temporaryPath);
                Console.WriteLine($"Embedded {satellites.Count} satellite assemblies into {dllName}: {string.Join(", ", satellites.Select(s => s.culture))}");
            }

            File.Move(temporaryPath, fullOutputPath, overwrite: true);
        }
        finally
        {
            if (File.Exists(temporaryPath))
                File.Delete(temporaryPath);
        }

        return 0;
    }

    private static List<(string culture, string path)> collectSatellites(string publishDir, string satelliteName)
    {
        var satellites = new List<(string culture, string path)>();
        var cultures = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);

        foreach (string file in Directory.EnumerateFiles(publishDir, satelliteName, SearchOption.AllDirectories).OrderBy(f => f, StringComparer.Ordinal))
        {
            string relative = Path.GetRelativePath(publishDir, file).Replace('\\', '/');
            string[] parts = relative.Split('/');

            if (parts.Length != 2)
                throw new InvalidOperationException($"unexpected satellite assembly layout: {relative} (expected <culture>/{satelliteName})");

            string culture = parts[0];
            if (!culture_pattern.IsMatch(culture))
                throw new InvalidOperationException($"invalid culture directory name: '{culture}'");

            if (cultures.TryGetValue(culture, out string? existing))
                throw new InvalidOperationException($"duplicate satellite assembly for culture '{culture}' ('{existing}' and '{file}')");

            cultures[culture] = file;
            satellites.Add((culture, file));
        }

        satellites.Sort((a, b) => string.CompareOrdinal(a.culture, b.culture));
        return satellites;
    }

    private static void embedSatellites(string publishDir, string mainPath, string assemblyName, List<(string culture, string path)> satellites, string outputPath)
    {
        byte[] mainBytes = File.ReadAllBytes(mainPath);

        // Cecil has to resolve the ruleset's referenced assemblies (osu.Framework, osu.Game, osuTK, ...)
        // while rebuilding metadata, so point its resolver at the publish directory containing them.
        using var resolver = new DefaultAssemblyResolver();
        resolver.AddSearchDirectory(Path.GetFullPath(publishDir));
        resolver.AddSearchDirectory(Path.GetDirectoryName(typeof(object).Assembly.Location)!);

        using var input = new MemoryStream(mainBytes, writable: false);
        using var module = ModuleDefinition.ReadModule(input, new ReaderParameters
        {
            ReadingMode = ReadingMode.Immediate,
            AssemblyResolver = resolver
        });

        if (module.Assembly.Name.HasPublicKey)
            throw new InvalidOperationException($"{assemblyName} is strong-name signed; embedding manifest resources would invalidate its signature");

        var existingNames = new HashSet<string>(module.Resources.Select(r => r.Name), StringComparer.OrdinalIgnoreCase);

        foreach (var (culture, path) in satellites)
        {
            string resourceName = $"{assemblyName}.satellites.{culture}";

            if (!existingNames.Add(resourceName))
                throw new InvalidOperationException($"manifest resource '{resourceName}' already exists");

            module.Resources.Add(new EmbeddedResource(resourceName, ManifestResourceAttributes.Public, File.ReadAllBytes(path)));
        }

        using var output = new FileStream(outputPath, FileMode.Create, FileAccess.Write, FileShare.None);
        module.Write(output);
    }
}
