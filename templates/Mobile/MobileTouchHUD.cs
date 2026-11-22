using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace RFMobile
{
    [DefaultExecutionOrder(-32000)]
    public sealed class MobileTouchHUD : MonoBehaviour
    {
        readonly Dictionary<string, GameObject> panels = new Dictionary<string, GameObject>();
        RectTransform safeRoot;
        string context;
        Rect safe;
        int width, height;
        float nextContext;
        Font font;
        void Start()
        {
            font = Resources.GetBuiltinResource<Font>("Arial.ttf");
            var canvasObject = new GameObject("Mobile Touch HUD", typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster));
            canvasObject.transform.SetParent(transform, false);
            var canvas = canvasObject.GetComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            canvas.sortingOrder = 1000;
            var scaler = canvasObject.GetComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1920, 1080);
            scaler.matchWidthOrHeight = .5f;
            safeRoot = new GameObject("Safe Area", typeof(RectTransform)).GetComponent<RectTransform>();
            safeRoot.SetParent(canvasObject.transform, false);
            safeRoot.offsetMin = safeRoot.offsetMax = Vector2.zero;
            Build("Infantry", "Horizontal", "Vertical", "HorizontalLook", "VerticalLook",
                  new[] { "Fire", "Aim", "Reload", "Jump", "Crouch", "Sprint", "Use", "NextWeapon", "TogglePauseMenu" });
            Build("Ground", "CarSteer", "CarThrottle", "HorizontalLook", "VerticalLook",
                  new[] { "Fire", "Aim", "CarBrake", "Use", "NextWeapon", "TogglePauseMenu" });
            Build("Helicopter", "HelicopterYaw", "HelicopterThrottle", "HelicopterRoll", "HelicopterPitch",
                  new[] { "Fire", "Aim", "Use", "NextWeapon", "TogglePauseMenu" });
            Build("Jet", "AirplaneYaw", "AirplaneThrottle", "AirplaneRoll", "AirplanePitch",
                  new[] { "Fire", "Aim", "Use", "NextWeapon", "TogglePauseMenu" });
            EnsureEventSystem();
            UpdateSafeArea();
        }
        void EnsureEventSystem()
        {
            if (EventSystem.current != null) return;
            // Owned by the persistent runtime, so scene changes do not remove it.
            var events = new GameObject("Mobile EventSystem", typeof(EventSystem), typeof(StandaloneInputModule));
            events.transform.SetParent(transform, false);
        }
        void Build(string name, string leftX, string leftY, string rightX, string rightY, string[] buttons)
        {
            var panel = new GameObject(name, typeof(RectTransform));
            var rect = panel.GetComponent<RectTransform>();
            rect.SetParent(safeRoot, false);
            rect.anchorMin = Vector2.zero; rect.anchorMax = Vector2.one;
            rect.offsetMin = rect.offsetMax = Vector2.zero;
            panels[name] = panel;
            Control(rect, "MOVE", new Vector2(.13f, .24f), new Vector2(300, 300), leftX, leftY);
            Control(rect, "LOOK / FLIGHT", new Vector2(.66f, .27f), new Vector2(360, 320), rightX, rightY);
            for (int i = 0; i < buttons.Length; i++)
                Control(rect, buttons[i], new Vector2(.82f + (i % 2) * .115f, .12f + (i / 2) * .165f),
                        new Vector2(175, 125), buttons[i], null);
            panel.SetActive(false);
        }
        void Control(RectTransform parent, string label, Vector2 anchor, Vector2 size, string x, string y)
        {
            var go = new GameObject(label, typeof(RectTransform), typeof(Image), typeof(MobileTouchControl));
            var rect = go.GetComponent<RectTransform>();
            rect.SetParent(parent, false); rect.anchorMin = rect.anchorMax = anchor;
            rect.anchoredPosition = Vector2.zero; rect.sizeDelta = size;
            go.GetComponent<Image>().color = new Color(.08f, .12f, .18f, .45f);
            var control = go.GetComponent<MobileTouchControl>();
            control.X = x; control.Y = y;
            var textObject = new GameObject("Label", typeof(RectTransform), typeof(Text));
            var tr = textObject.GetComponent<RectTransform>(); tr.SetParent(rect, false);
            tr.anchorMin = Vector2.zero; tr.anchorMax = Vector2.one; tr.offsetMin = tr.offsetMax = Vector2.zero;
            var text = textObject.GetComponent<Text>();
            text.text = label; text.font = font; text.fontSize = 22;
            text.alignment = TextAnchor.MiddleCenter; text.color = Color.white; text.raycastTarget = false;
        }
        void UpdateSafeArea()
        {
            safe = Screen.safeArea; width = Screen.width; height = Screen.height;
            safeRoot.anchorMin = new Vector2(safe.xMin / width, safe.yMin / height);
            safeRoot.anchorMax = new Vector2(safe.xMax / width, safe.yMax / height);
            safeRoot.offsetMin = safeRoot.offsetMax = Vector2.zero;
        }
        void Update()
        {
            MobileInput.Sample();
            if (safeRoot == null) return;
            if (safe != Screen.safeArea || width != Screen.width || height != Screen.height) UpdateSafeArea();
            if (Time.unscaledTime < nextContext) return;
            nextContext = Time.unscaledTime + .15f;
            EnsureEventSystem();
            string next = MobileGameBridge.Context();
            if (!panels.ContainsKey(next)) next = "Infantry";
            if (next == context) return;
            foreach (var panel in panels) panel.Value.SetActive(false);
            MobileInput.Reset();
            panels[next].SetActive(true);
            context = next;
        }
        void CancelTouches()
        {
            foreach (var control in GetComponentsInChildren<MobileTouchControl>(true)) control.Cancel();
            MobileInput.Reset();
        }
        void OnApplicationFocus(bool focus) { if (!focus) CancelTouches(); }
        void OnApplicationPause(bool paused) { if (paused) CancelTouches(); }
        void OnDisable() { CancelTouches(); }
    }
    public sealed class MobileTouchControl : MonoBehaviour, IPointerDownHandler, IPointerUpHandler, IDragHandler
    {
        public string X, Y;
        int pointer = int.MinValue;
        public void OnPointerDown(PointerEventData data)
        {
            if (pointer != int.MinValue) return;
            pointer = data.pointerId;
            if (Y == null) MobileInput.Set(X, 1f); else OnDrag(data);
        }
        public void OnDrag(PointerEventData data)
        {
            if (data.pointerId != pointer || Y == null) return;
            var rect = (RectTransform)transform;
            Vector2 position;
            RectTransformUtility.ScreenPointToLocalPointInRectangle(rect, data.position, data.pressEventCamera, out position);
            Vector2 value = Vector2.ClampMagnitude(new Vector2(position.x / (rect.rect.width * .5f),
                                                              position.y / (rect.rect.height * .5f)), 1f);
            if (value.magnitude < .12f) value = Vector2.zero;
            MobileInput.Set(X, value.x); MobileInput.Set(Y, value.y);
        }
        public void OnPointerUp(PointerEventData data) { if (data.pointerId == pointer) Cancel(); }
        void OnDisable() { Cancel(); }
        public void Cancel()
        {
            pointer = int.MinValue;
            if (X != null) MobileInput.Set(X, 0f);
            if (Y != null) MobileInput.Set(Y, 0f);
        }
    }
}
