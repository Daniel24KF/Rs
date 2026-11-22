using System;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace RFMobile
{
    public sealed class DeviceTierManager : MonoBehaviour
    {
        public static int BotLimit { get; private set; } = 24;
        public static bool HighTier { get; private set; }
        float scale = 1f;
        float averageFrame = 1f / 60f;
        float nextProfile;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Boot()
        {
            if (Application.platform != RuntimePlatform.Android) return;
            var root = new GameObject("RF Mobile Runtime");
            DontDestroyOnLoad(root);
            root.AddComponent<DeviceTierManager>();
            root.AddComponent<MobileShaderFixer>();
            root.AddComponent<MobileTouchHUD>();
        }

        void Awake()
        {
            string gpu = SystemInfo.graphicsDeviceName.ToLowerInvariant();
            string device = (SystemInfo.deviceModel + " " + SystemInfo.processorType).ToLowerInvariant();
            HighTier = gpu.Contains("adreno") && gpu.Contains("750") ||
                       device.Contains("sm8650") || device.Contains("snapdragon 8 gen 3");
            // Mali-G57 / Helio G99 and unknown devices use the conservative profile.
            BotLimit = HighTier ? 56 : 24;
            Time.fixedDeltaTime = HighTier ? 0.025f : 0.033f;
            Application.targetFrameRate = HighTier ? 60 : 45;
            QualitySettings.vSyncCount = 0;
            QualitySettings.shadowDistance = HighTier ? 70f : 25f;
            QualitySettings.shadows = HighTier ? ShadowQuality.All : ShadowQuality.HardOnly;
            QualitySettings.antiAliasing = HighTier ? 2 : 0;
            if (!HighTier)
            {
                // A real fixed 75% framebuffer on GLES as well as Vulkan. Independent
                // of the pipeline/hardware's support for ScalableBufferManager.
                int width = Display.main.systemWidth;
                int height = Display.main.systemHeight;
                Screen.SetResolution(Mathf.RoundToInt(Mathf.Max(width, height) * .75f),
                                     Mathf.RoundToInt(Mathf.Min(width, height) * .75f), true);
            }
            SceneManager.sceneLoaded += OnSceneLoaded;
            ApplyCameras();
            Debug.Log("RF Mobile profile: " + (HighTier ? "Adreno 750" : "Conservative / Mali-G57") +
                      "; bot cap=" + BotLimit + "; actual FPS is workload-dependent.");
        }

        void OnSceneLoaded(Scene scene, LoadSceneMode mode) { ApplyCameras(); }
        void OnDestroy() { SceneManager.sceneLoaded -= OnSceneLoaded; }
        void ApplyCameras()
        {
            foreach (Camera camera in Camera.allCameras)
            {
                if (!HighTier) camera.farClipPlane = Mathf.Min(camera.farClipPlane, 450f);
                camera.allowDynamicResolution = HighTier;
            }
        }
        void Update()
        {
            averageFrame = Mathf.Lerp(averageFrame, Time.unscaledDeltaTime, .03f);
            if (Time.unscaledTime < nextProfile) return;
            nextProfile = Time.unscaledTime + 1f;
            ApplyCameras();
            MobileGameBridge.ApplyBotLimit(BotLimit);
            if (HighTier)
            {
                scale = Mathf.Clamp(scale + (averageFrame > 1f / 55f ? -.025f : .025f), .85f, 1f);
                // Only effective when the active graphics API/driver supports dynamic resolution.
                ScalableBufferManager.ResizeBuffers(scale, scale);
            }
        }
    }
}
