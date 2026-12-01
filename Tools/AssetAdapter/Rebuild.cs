using System.Text.Json;
using System.Text.Json.Nodes;
using System.Security.Cryptography;
using System.Text;
using UAssetAPI;
using UAssetAPI.UnrealTypes;

internal static class Rebuild
{
    private sealed record TextEdit(string Pointer, string Source, string Target);

    private static readonly JsonDocumentOptions DocumentOptions = new() { MaxDepth = 256 };
    private const string TextProperty = "UAssetAPI.PropertyTypes.Objects.TextPropertyData, UAssetAPI";
    private const string StringProperty = "UAssetAPI.PropertyTypes.Objects.StrPropertyData, UAssetAPI";
    private const string ScriptText = "UAssetAPI.Kismet.Bytecode.FScriptText, UAssetAPI";
    private const string AnsiLiteral = "UAssetAPI.Kismet.Bytecode.Expressions.EX_StringConst, UAssetAPI";
    private const string UnicodeLiteral = "UAssetAPI.Kismet.Bytecode.Expressions.EX_UnicodeStringConst, UAssetAPI";

    public static void Run(string root, string planFile, string output)
    {
        if (Directory.Exists(output))
            throw new IOException("Use a new output directory");
        var plan = JsonSerializer.Deserialize<Dictionary<string, TextEdit[]>>(File.ReadAllText(planFile),
            new JsonSerializerOptions { PropertyNameCaseInsensitive = true })!;
        var replacementKeys = new Dictionary<string, string>(StringComparer.Ordinal);
        Directory.CreateDirectory(output);
        foreach (var (relative, edits) in plan)
        {
            if (Path.IsPathRooted(relative) || relative.Split('/').Contains("..") || relative.Contains('\\'))
                throw new InvalidDataException($"Invalid PAK path: {relative}");
            var input = Path.Combine(root, relative);
            var path = Path.Combine(output, relative);
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            var original = new UAsset(input, EngineVersion.VER_UE4_22);
            var document = JsonNode.Parse(original.SerializeJson(false), documentOptions: DocumentOptions)!;
            var expected = new Dictionary<string, string>();
            foreach (var edit in edits)
            {
                var node = Field(document, edit.Pointer);
                var type = node["$type"]?.GetValue<string>();
                if (type == ScriptText)
                {
                    RewriteBlueprintText(node, edit, relative, replacementKeys);
                    expected.Add($"{edit.Pointer}/LocalizedSource/Value", edit.Target);
                    continue;
                }
                var valueField = type == TextProperty ? "CultureInvariantString" : "Value";
                if (node[valueField]?.GetValue<string>() != edit.Source)
                    throw new InvalidDataException($"Source changed: {relative}#{edit.Pointer}");
                var target = edit.Target;
                if (type is AnsiLiteral or UnicodeLiteral)
                {
                    // Preserve VM instruction size and therefore existing Blueprint jumps.
                    var literalBytes = type == AnsiLiteral ? edit.Source.Length + 1 : 2 * (edit.Source.Length + 1);
                    if (type == AnsiLiteral && edit.Source.Any(c => c > 127))
                        throw new InvalidDataException($"Expected ASCII literal: {relative}#{edit.Pointer}");
                    var units = literalBytes / 2 - 1;
                    if (literalBytes % 2 != 0 || target.Length > units)
                        throw new InvalidDataException($"Unicode literal cannot fit original VM slot: {relative}#{edit.Pointer}");
                    node["$type"] = UnicodeLiteral;
                    target = target.PadRight(units, '\u2060');
                }
                else if (type is not TextProperty and not StringProperty)
                {
                    throw new InvalidDataException($"Unsupported text field: {relative}#{edit.Pointer}");
                }
                node[valueField] = target;
                expected.Add($"{edit.Pointer}/{valueField}", target);
            }
            UAsset.DeserializeJson(document.ToJsonString()).Write(path);
            var installed = new UAsset(path, EngineVersion.VER_UE4_22);
            var check = JsonNode.Parse(installed.SerializeJson(false), documentOptions: DocumentOptions)!;
            if (installed.Exports.Count != original.Exports.Count)
                throw new InvalidDataException($"Export count changed: {relative}");
            var originalSizes = document["Exports"]!.AsArray().Select(export => export?["ScriptBytecodeSize"]?.GetValue<int>());
            var rebuiltSizes = check["Exports"]!.AsArray().Select(export => export?["ScriptBytecodeSize"]?.GetValue<int>());
            if (!originalSizes.SequenceEqual(rebuiltSizes))
                throw new InvalidDataException($"Blueprint VM size changed: {relative}");
            foreach (var (pointer, target) in expected)
            {
                if (Field(check, pointer).GetValue<string>() != target)
                    throw new InvalidDataException($"Reparsed text differs: {relative}#{pointer}");
            }
        }
        Console.WriteLine(JsonSerializer.Serialize(new { packages = plan.Count, fields = plan.Values.Sum(edits => edits.Length) }));
    }

    private static void RewriteBlueprintText(JsonNode text, TextEdit edit, string asset,
        Dictionary<string, string> replacementKeys)
    {
        if (text["TextLiteralType"]?.GetValue<string>() != "LocalizedText")
            throw new InvalidDataException($"Expected localized Blueprint text: {asset}#{edit.Pointer}");
        var source = text["LocalizedSource"]!;
        var key = text["LocalizedKey"]!;
        var ns = text["LocalizedNamespace"]!;
        if (source["Value"]?.GetValue<string>() != edit.Source
            || key["$type"]?.GetValue<string>() != AnsiLiteral
            || ns["$type"]?.GetValue<string>() != AnsiLiteral
            || ns["Value"]?.GetValue<string>() != "")
            throw new InvalidDataException($"Blueprint text identity changed: {asset}#{edit.Pointer}");
        var originalKey = key["Value"]!.GetValue<string>();
        var sourceType = source["$type"]?.GetValue<string>();
        var sourceBytes = sourceType switch
        {
            AnsiLiteral when edit.Source.All(c => c <= 127) => edit.Source.Length + 1,
            UnicodeLiteral => 2 * (edit.Source.Length + 1),
            _ => throw new InvalidDataException($"Unknown Blueprint literal encoding: {asset}#{edit.Pointer}")
        };
        var extraBytes = sourceBytes - 2 * (edit.Target.Length + 1);
        var newKeyLength = originalKey.Length + Math.Min(0, extraBytes);
        // The VM uses arbitrary string keys. Allow at least 64 bits of the derived key
        // when a translated format string needs more of the original instruction's bytes.
        if (newKeyLength < 16 || newKeyLength > 64)
            throw new InvalidDataException($"Translation exceeds the safe Blueprint slot: {asset}#{edit.Pointer}");
        var bytes = Encoding.UTF8.GetBytes(originalKey + "\0" + edit.Target);
        var digest = Convert.ToHexString(SHA256.HashData(bytes));
        var replacement = digest[..newKeyLength];
        if (replacementKeys.TryGetValue(replacement, out var previous) && previous != digest)
            throw new InvalidDataException($"Blueprint localization key collision: {asset}#{edit.Pointer}");
        replacementKeys[replacement] = digest;
        key["Value"] = replacement;
        // The namespace absorbs unused bytes without appending hidden glyphs to UI text.
        ns["Value"] = new string('_', Math.Max(0, extraBytes));
        source["$type"] = UnicodeLiteral;
        source["Value"] = edit.Target;
    }

    private static JsonNode Field(JsonNode root, string pointer)
    {
        var node = root;
        foreach (var raw in pointer.Split('/').Skip(1))
        {
            var key = raw.Replace("~1", "/").Replace("~0", "~");
            node = (node is JsonArray array ? array[int.Parse(key)] : node[key])
                ?? throw new InvalidDataException($"Missing asset field {pointer}");
        }
        return node;
    }
}
