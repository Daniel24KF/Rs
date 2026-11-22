using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;
using UnityEngine.Rendering;

namespace RFMobile.Editor
{
    public static class MobileBuild
    {
        public static void Build()
        {
            if (Application.unityVersion != "2020.3.49f1")
                throw new InvalidOperationException("This build recipe targets Unity 2020.3.49f1 only.");
            PlayerSettings.SetApplicationIdentifier(BuildTargetGroup.Android, "com.personal.ravenfieldmobile");
            PlayerSettings.productName = "Ravenfield Mobile";
            PlayerSettings.companyName = "Personal";
            PlayerSettings.SetScriptingBackend(BuildTargetGroup.Android, ScriptingImplementation.IL2CPP);
            PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;
            PlayerSettings.Android.minSdkVersion = AndroidSdkVersions.AndroidApiLevel26;
            PlayerSettings.Android.targetSdkVersion = AndroidSdkVersions.AndroidApiLevelAuto;
            PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.Android, false);
            PlayerSettings.SetGraphicsAPIs(BuildTarget.Android, new[] { GraphicsDeviceType.Vulkan, GraphicsDeviceType.OpenGLES3 });
            PlayerSettings.SetMobileMTRendering(BuildTargetGroup.Android, true);
            PlayerSettings.defaultInterfaceOrientation = UIOrientation.LandscapeLeft;
            PlayerSettings.Android.useCustomKeystore = false; // Personal debug APK, never a public release.
            EditorUserBuildSettings.androidBuildSystem = AndroidBuildSystem.Gradle;
            EditorUserBuildSettings.androidBuildSubtarget = MobileTextureSubtarget.ASTC;
            EditorUserBuildSettings.buildAppBundle = false;
            bool exportGradle = Environment.GetEnvironmentVariable("RF_EXPORT_GRADLE") == "true";
            EditorUserBuildSettings.exportAsGoogleAndroidProject = exportGradle;
            Debug.Log("RF MOBILE PHASE: configure graphics and Android imports");
            // Preserve fallback shaders; Shader.Find alone is not sufficient in a stripped build.
            var graphics = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/GraphicsSettings.asset")[0]);
            var shaders = graphics.FindProperty("m_AlwaysIncludedShaders");
            foreach (string name in new[] { "Standard", "Mobile/Diffuse", "UI/Default" })
            {
                var shader = Shader.Find(name);
                if (shader == null) throw new InvalidOperationException("Missing fallback shader: " + name);
                bool found = false;
                for (int i = 0; i < shaders.arraySize; i++)
                    if (shaders.GetArrayElementAtIndex(i).objectReferenceValue == shader) found = true;
                if (!found)
                {
                    int index = shaders.arraySize;
                    shaders.InsertArrayElementAtIndex(index);
                    shaders.GetArrayElementAtIndex(index).objectReferenceValue = shader;
                }
            }
            graphics.ApplyModifiedPropertiesWithoutUndo();
            // Force ASTC overrides; recovered PC overrides must not select DXT/BCn.
            int textureCount = 0;
            int textureChanges = 0;
            foreach (string guid in AssetDatabase.FindAssets("t:Texture2D"))
            {
                var importer = AssetImporter.GetAtPath(AssetDatabase.GUIDToAssetPath(guid)) as TextureImporter;
                if (importer == null) continue;
                var settings = importer.GetPlatformTextureSettings("Android");
                textureCount++;
                if (textureCount % 100 == 0)
                    Debug.Log("RF MOBILE TEXTURES: inspected=" + textureCount + " changed=" + textureChanges);
                if (settings.overridden && settings.format == TextureImporterFormat.ASTC_6x6)
                    continue;
                settings.name = "Android";
                settings.overridden = true;
                settings.format = TextureImporterFormat.ASTC_6x6;
                importer.SetPlatformTextureSettings(settings);
                importer.SaveAndReimport();
                textureChanges++;
            }
            Debug.Log("RF MOBILE PHASE: texture overrides complete; inspected=" + textureCount + " changed=" + textureChanges);
            // Desktop native plugins cannot run on ARM64. Exclude rather than copy them.
            foreach (string path in AssetDatabase.GetAllAssetPaths())
            {
                var plugin = AssetImporter.GetAtPath(path) as PluginImporter;
                if (plugin == null) continue;
                if (plugin.isNativePlugin || Path.GetFileName(path).ToLowerInvariant().Contains("steam"))
                {
                    if (!plugin.GetCompatibleWithAnyPlatform() && !plugin.GetCompatibleWithPlatform(BuildTarget.Android))
                        continue;
                    plugin.SetCompatibleWithAnyPlatform(false);
                    plugin.SetCompatibleWithPlatform(BuildTarget.Android, false);
                    plugin.SaveAndReimport();
                }
            }
            var scenes = EditorBuildSettings.scenes.Where(scene => scene.enabled && File.Exists(scene.path))
                .Select(scene => scene.path).ToArray();
            if (scenes.Length == 0)
                throw new InvalidOperationException("Export has no enabled build scenes. Inspect recovered scene order; refusing to invent a boot scene.");
            AssetDatabase.SaveAssets();
            string output = Path.GetFullPath(Path.Combine(Application.dataPath,
                exportGradle ? "../../build/Android/Gradle" : "../../build/Android/Ravenfield_Mobile.apk"));
            Debug.Log("RF MOBILE PHASE: BuildPipeline start; scenes=" + scenes.Length + " exportGradle=" + exportGradle);
            Directory.CreateDirectory(Path.GetDirectoryName(output));
            BuildReport report = BuildPipeline.BuildPlayer(new BuildPlayerOptions {
                scenes = scenes, locationPathName = output, target = BuildTarget.Android,
                options = BuildOptions.None
            });
            if (report.summary.result != BuildResult.Succeeded)
                throw new InvalidOperationException("Android build failed: " + report.summary.result);
            Debug.Log("RF MOBILE PHASE: BuildPipeline completed in " + report.summary.totalTime);
            Debug.Log((exportGradle ? "RF MOBILE GRADLE PROJECT: " : "RF MOBILE APK: ") + output);
        }
    }
}
