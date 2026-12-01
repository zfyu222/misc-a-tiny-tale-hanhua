using System.Text.Json;
using UAssetAPI;
using UAssetAPI.UnrealTypes;

internal static class Scan
{
    public static void Run(string root, string output)
    {
        using var report = new StreamWriter(File.Open(output, FileMode.CreateNew));
        var assets = Directory.EnumerateFiles(root, "*", SearchOption.AllDirectories)
            .Where(file => Path.GetExtension(file) is ".uasset" or ".umap")
            .OrderBy(file => file, StringComparer.Ordinal).ToArray();
        foreach (var file in assets)
        {
            var package = Path.GetRelativePath(root, file).Replace('\\', '/');
            try
            {
                var header = File.ReadAllBytes(file);
                if (header.AsSpan().IndexOf("TextProperty\0"u8) < 0
                    && header.AsSpan().IndexOf("BlueprintGeneratedClass\0"u8) < 0
                    && header.AsSpan().IndexOf("StringTable\0"u8) < 0
                    && Path.GetExtension(file) != ".umap")
                {
                    report.WriteLine(JsonSerializer.Serialize(new { package, status = "filtered" }));
                    continue;
                }
                var asset = new UAsset(file, EngineVersion.VER_UE4_22);
                var exports = asset.Exports.Select((export, index) => new
                {
                    export.ObjectName,
                    index,
                    type = export.GetType().Name
                }).ToArray();
                using var document = JsonDocument.Parse(asset.SerializeJson(false),
                    new JsonDocumentOptions { MaxDepth = 256 });
                var records = new List<object>();
                var opaque = exports.Where(export => export.type == "RawExport")
                    .Select(export => export.ObjectName.ToString()).ToArray();
                var items = document.RootElement.GetProperty("Exports");
                for (var index = 0; index < items.GetArrayLength(); index++)
                {
                    var item = items[index];
                    Visit(item, $"/Exports/{index}", item.GetProperty("ObjectName").GetString()!, records);
                }
                report.WriteLine(JsonSerializer.Serialize(new { package, status = "parsed", opaque, records }));
            }
            catch (Exception error)
            {
                report.WriteLine(JsonSerializer.Serialize(new { package, status = "failed", error = error.Message }));
            }
            report.Flush();
        }
    }

    private static string? String(JsonElement element, string name) =>
        element.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String
            ? value.GetString() : null;

    private static string? Literal(JsonElement element, string name) =>
        element.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.Object
            ? String(value, "Value") : null;

    private static void Visit(JsonElement item, string pointer, string export, List<object> records)
    {
        if (item.ValueKind == JsonValueKind.Array)
        {
            var index = 0;
            foreach (var child in item.EnumerateArray())
                Visit(child, $"{pointer}/{index++}", export, records);
            return;
        }
        if (item.ValueKind != JsonValueKind.Object)
            return;
        var type = String(item, "$type");
        if (type == "UAssetAPI.PropertyTypes.Objects.TextPropertyData, UAssetAPI")
        {
            var source = String(item, "CultureInvariantString");
            if (!string.IsNullOrWhiteSpace(source))
                records.Add(new { pointer, export, source, kind = "property", field = String(item, "Name"),
                    history = String(item, "HistoryType"), ns = String(item, "Namespace"), key = String(item, "Value") });
        }
        else if (type == "UAssetAPI.Kismet.Bytecode.FScriptText, UAssetAPI")
        {
            foreach (var field in new[] { "LocalizedSource", "InvariantLiteralString", "LiteralString" })
            {
                var source = Literal(item, field);
                if (!string.IsNullOrWhiteSpace(source))
                    records.Add(new { pointer, export, source, kind = "bytecode", field,
                        ns = Literal(item, "LocalizedNamespace"), key = Literal(item, "LocalizedKey") });
            }
        }
        else if (type == "UAssetAPI.PropertyTypes.Objects.StrPropertyData, UAssetAPI"
            || (type?.Contains(".Expressions.EX_") == true
                && (type.Contains(".EX_StringConst,") || type.Contains(".EX_UnicodeStringConst,"))))
        {
            var source = String(item, "Value");
            if (!string.IsNullOrWhiteSpace(source) && !source.StartsWith('/'))
                records.Add(new { pointer, export, source, kind = "string", field = String(item, "Name") });
        }
        foreach (var property in item.EnumerateObject())
            Visit(property.Value, pointer + "/" + property.Name.Replace("~", "~0").Replace("/", "~1"),
                export, records);
    }
}
