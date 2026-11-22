using System.Collections;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace RFMobile
{
    public sealed class MobileShaderFixer : MonoBehaviour
    {
        static Shader standard;
        static Shader diffuse;
        void Awake()
        {
            standard = Shader.Find("Standard");
            diffuse = Shader.Find("Mobile/Diffuse");
            SceneManager.sceneLoaded += OnScene;
        }
        void OnDestroy() { SceneManager.sceneLoaded -= OnScene; }
        void OnScene(Scene scene, LoadSceneMode mode) { StartCoroutine(FixScene()); }
        IEnumerator FixScene()
        {
            yield return null;
            int processed = 0;
            foreach (Renderer renderer in Resources.FindObjectsOfTypeAll<Renderer>())
            {
                foreach (Material material in renderer.sharedMaterials) Fix(material);
                if (++processed % 64 == 0) yield return null;
            }
        }
        public static void Fix(Material material)
        {
            if (material == null || Application.platform != RuntimePlatform.Android) return;
            Shader shader = material.shader;
            string name = shader == null ? "" : shader.name;
            bool portable = name == "Standard" || name.StartsWith("Mobile/") || name.StartsWith("UI/") || name.StartsWith("Sprites/");
            if (shader != null && shader.isSupported && portable) return;
            if (standard == null) standard = Shader.Find("Standard");
            if (diffuse == null) diffuse = Shader.Find("Mobile/Diffuse");
            Shader replacement = DeviceTierManager.HighTier ? standard : diffuse;
            if (replacement == null) replacement = standard != null ? standard : diffuse;
            if (replacement == null) { Debug.LogWarning("RF: fallback shaders were stripped."); return; }
            Texture texture = material.HasProperty("_MainTex") ? material.mainTexture : null;
            Color color = material.HasProperty("_Color") ? material.color : Color.white;
            Vector2 tiling = texture != null ? material.mainTextureScale : Vector2.one;
            Vector2 offset = texture != null ? material.mainTextureOffset : Vector2.zero;
            material.shader = replacement;
            material.shaderKeywords = new string[0];
            if (material.HasProperty("_MainTex"))
            {
                material.mainTexture = texture;
                material.mainTextureScale = tiling;
                material.mainTextureOffset = offset;
            }
            if (material.HasProperty("_Color")) material.color = color;
        }
        public static void FixBundle(AssetBundle bundle)
        {
            if (bundle == null || Application.platform != RuntimePlatform.Android) return;
            var request = bundle.LoadAllAssetsAsync<Material>();
            request.completed += op => { foreach (Object asset in request.allAssets) Fix(asset as Material); };
        }
    }
    // Rewrites at recovered call sites cover sync and async file/memory loaders.
    public static class MobileAssetBundles
    {
        static AssetBundle Fix(AssetBundle bundle) { MobileShaderFixer.FixBundle(bundle); return bundle; }
        static AssetBundleCreateRequest Fix(AssetBundleCreateRequest request)
        {
            request.completed += op => MobileShaderFixer.FixBundle(request.assetBundle);
            return request;
        }
        public static AssetBundle LoadFromFile(string path) { return Fix(AssetBundle.LoadFromFile(path)); }
        public static AssetBundle LoadFromFile(string path, uint crc) { return Fix(AssetBundle.LoadFromFile(path, crc)); }
        public static AssetBundle LoadFromFile(string path, uint crc, ulong offset) { return Fix(AssetBundle.LoadFromFile(path, crc, offset)); }
        public static AssetBundleCreateRequest LoadFromFileAsync(string path) { return Fix(AssetBundle.LoadFromFileAsync(path)); }
        public static AssetBundleCreateRequest LoadFromFileAsync(string path, uint crc) { return Fix(AssetBundle.LoadFromFileAsync(path, crc)); }
        public static AssetBundleCreateRequest LoadFromFileAsync(string path, uint crc, ulong offset) { return Fix(AssetBundle.LoadFromFileAsync(path, crc, offset)); }
        public static AssetBundle LoadFromMemory(byte[] data) { return Fix(AssetBundle.LoadFromMemory(data)); }
        public static AssetBundle LoadFromMemory(byte[] data, uint crc) { return Fix(AssetBundle.LoadFromMemory(data, crc)); }
        public static AssetBundleCreateRequest LoadFromMemoryAsync(byte[] data) { return Fix(AssetBundle.LoadFromMemoryAsync(data)); }
        public static AssetBundleCreateRequest LoadFromMemoryAsync(byte[] data, uint crc) { return Fix(AssetBundle.LoadFromMemoryAsync(data, crc)); }
    }
}
