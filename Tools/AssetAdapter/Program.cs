using UAssetAPI;
using UAssetAPI.UnrealTypes;
using System.Security.Cryptography;
using System.Text.Json;
if (args.Length == 4 && args[0] == "rebuild")
{
    Rebuild.Run(Path.GetFullPath(args[1]), Path.GetFullPath(args[2]), Path.GetFullPath(args[3]));
    return;
}
if (args.Length == 3 && args[0] == "scan")
{
    Scan.Run(Path.GetFullPath(args[1]), Path.GetFullPath(args[2]));
    return;
}
if (args.Length != 2) throw new ArgumentException("Usage: UnrealAssetProbe <asset.uasset> <new-output-directory>");
var input = Path.GetFullPath(args[0]);
var output = Path.GetFullPath(args[1]);
Directory.CreateDirectory(output);
var stem = Path.GetFileNameWithoutExtension(input);
var jsonPath = Path.Combine(output, stem + ".json");
var copyPath = Path.Combine(output, stem + ".uasset");
if (File.Exists(jsonPath) || File.Exists(copyPath)) throw new IOException("Refusing to overwrite previous evidence");
var asset = input.EndsWith(".json", StringComparison.OrdinalIgnoreCase)
    ? UAsset.DeserializeJson(File.ReadAllText(input))
    : new UAsset(input, EngineVersion.VER_UE4_22);
File.WriteAllText(jsonPath, asset.SerializeJson(true));
asset.Write(copyPath);
var original = File.ReadAllBytes(input);
var rewritten = File.ReadAllBytes(copyPath);
Console.WriteLine(JsonSerializer.Serialize(new {input, jsonPath, copyPath, equal=original.SequenceEqual(rewritten), original_sha256=Convert.ToHexString(SHA256.HashData(original)), rewritten_sha256=Convert.ToHexString(SHA256.HashData(rewritten)), exports=asset.Exports.Count}));
