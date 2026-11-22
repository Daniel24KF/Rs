using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace RFMobile
{
    public static class MobileModCatalog
    {
        public static string[] Roots()
        {
            string local = Path.Combine(Application.persistentDataPath, "Mods");
            Directory.CreateDirectory(local);
            return new[] { local, "/storage/emulated/0/Documents/RavenfieldMods" };
        }
        public static string[] GetFiles(string path) { return GetFiles(path, "*", SearchOption.TopDirectoryOnly); }
        public static string[] GetFiles(string path, string pattern) { return GetFiles(path, pattern, SearchOption.TopDirectoryOnly); }
        public static IEnumerable<string> EnumerateFiles(string path) { return GetFiles(path); }
        public static IEnumerable<string> EnumerateFiles(string path, string pattern) { return GetFiles(path, pattern); }
        public static IEnumerable<string> EnumerateFiles(string path, string pattern, SearchOption option)
        { return GetFiles(path, pattern, option); }
        public static string[] GetFiles(string path, string pattern, SearchOption option)
        {
            if (Application.platform != RuntimePlatform.Android) return Directory.GetFiles(path, pattern, option);
            var files = new HashSet<string>(StringComparer.Ordinal);
            foreach (string root in Roots())
            {
                // Scoped storage may reject Documents even with legacy read permission.
                try
                {
                    if (!Directory.Exists(root)) continue;
                    foreach (string file in Directory.GetFiles(root, pattern, option))
                    {
                        string extension = Path.GetExtension(file).ToLowerInvariant();
                        if (extension == ".rfc" || extension == ".rfl") files.Add(file);
                    }
                }
                catch (UnauthorizedAccessException) { Debug.LogWarning("RF Mods: Documents is inaccessible; use app-private Mods."); }
                catch (IOException error) { Debug.LogWarning("RF Mods: " + error.GetType().Name); }
            }
            var result = new string[files.Count];
            files.CopyTo(result);
            Array.Sort(result, StringComparer.Ordinal);
            return result;
        }
    }
}
