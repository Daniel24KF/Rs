// Android platform-availability shim. Does NOT assert ownership, authentication,
// DLC entitlement, or that Steam is running. Unknown APIs fail compilation.
#if UNITY_ANDROID
using System;
using UnityEngine;
using UnityEngine.Scripting;

[Preserve]
public class SteamManager : MonoBehaviour
{
    public static bool Initialized { get { return false; } }
}
namespace Steamworks
{
    public enum EResult { k_EResultNone = 0, k_EResultOK = 1, k_EResultFail = 2 }
    public enum EOverlayToStoreFlag { k_EOverlayToStoreFlag_None = 0 }
    public enum EItemState { k_EItemStateNone = 0 }
    public struct AppId_t
    {
        public uint m_AppId;
        public AppId_t(uint value) { m_AppId = value; }
        public static readonly AppId_t Invalid = new AppId_t(0);
    }
    public struct CSteamID
    {
        public ulong m_SteamID;
        public CSteamID(ulong value) { m_SteamID = value; }
        public bool IsValid() { return false; }
    }
    public struct PublishedFileId_t : IEquatable<PublishedFileId_t>
    {
        public ulong m_PublishedFileId;
        public PublishedFileId_t(ulong value) { m_PublishedFileId = value; }
        public bool Equals(PublishedFileId_t other) { return m_PublishedFileId == other.m_PublishedFileId; }
        public override bool Equals(object other) { return other is PublishedFileId_t && Equals((PublishedFileId_t)other); }
        public override int GetHashCode() { return m_PublishedFileId.GetHashCode(); }
        public static bool operator ==(PublishedFileId_t a, PublishedFileId_t b) { return a.Equals(b); }
        public static bool operator !=(PublishedFileId_t a, PublishedFileId_t b) { return !a.Equals(b); }
        public static readonly PublishedFileId_t Invalid = new PublishedFileId_t(0);
    }
    public struct SteamAPICall_t { public ulong m_SteamAPICall; public static readonly SteamAPICall_t Invalid = default(SteamAPICall_t); }
    public static class SteamAPI
    {
        public static bool Init() { return false; }
        public static void Shutdown() { }
        public static void RunCallbacks() { }
        public static bool IsSteamRunning() { return false; }
        // No ownership/restart/DRM checks are redefined to report success.
    }
    public static class SteamUtils
    {
        public static AppId_t GetAppID() { return AppId_t.Invalid; }
    }
    // No Steam controller is available. Touch input is provided by MobileInput.
    public static class SteamInput
    {
        public static bool Init(bool bExplicitlyCallRunFrame) { return false; }
        public static bool Shutdown() { return false; }
        public static void RunFrame(bool bReservedValue = true) { }
        public static int GetConnectedControllers(InputHandle_t[] handlesOut)
        { if (handlesOut != null) Array.Clear(handlesOut, 0, handlesOut.Length); return 0; }
        public static bool SetInputActionManifestFilePath(string path) { return false; }
        public static InputActionSetHandle_t GetActionSetHandle(string name) { return default(InputActionSetHandle_t); }
        public static void ActivateActionSet(InputHandle_t handle, InputActionSetHandle_t set) { }
        public static void ActivateActionSetLayer(InputHandle_t handle, InputActionSetHandle_t layer) { }
        public static void DeactivateActionSetLayer(InputHandle_t handle, InputActionSetHandle_t layer) { }
        public static void DeactivateAllActionSetLayers(InputHandle_t handle) { }
        public static InputActionSetHandle_t GetCurrentActionSet(InputHandle_t handle) { return default(InputActionSetHandle_t); }
        public static InputAnalogActionHandle_t GetAnalogActionHandle(string name) { return default(InputAnalogActionHandle_t); }
        public static InputDigitalActionHandle_t GetDigitalActionHandle(string name) { return default(InputDigitalActionHandle_t); }
        public static InputAnalogActionData_t GetAnalogActionData(InputHandle_t handle, InputAnalogActionHandle_t action)
        { return default(InputAnalogActionData_t); }
        public static InputDigitalActionData_t GetDigitalActionData(InputHandle_t handle, InputDigitalActionHandle_t action)
        { return default(InputDigitalActionData_t); }
        public static int GetAnalogActionOrigins(InputHandle_t handle, InputActionSetHandle_t set, InputAnalogActionHandle_t action, EInputActionOrigin[] origins)
        { if (origins != null) Array.Clear(origins, 0, origins.Length); return 0; }
        public static int GetDigitalActionOrigins(InputHandle_t handle, InputActionSetHandle_t set, InputDigitalActionHandle_t action, EInputActionOrigin[] origins)
        { if (origins != null) Array.Clear(origins, 0, origins.Length); return 0; }
        public static string GetStringForActionOrigin(EInputActionOrigin origin) { return string.Empty; }
        public static string GetGlyphForActionOrigin_Legacy(EInputActionOrigin origin) { return string.Empty; }
        public static string GetGlyphPNGForActionOrigin(EInputActionOrigin origin, ESteamInputGlyphSize size, uint flags) { return string.Empty; }
        public static ESteamInputType GetInputTypeForHandle(InputHandle_t handle) { return default(ESteamInputType); }
        public static InputHandle_t GetControllerForGamepadIndex(int index) { return default(InputHandle_t); }
        public static int GetGamepadIndexForController(InputHandle_t handle) { return -1; }
        public static bool ShowBindingPanel(InputHandle_t handle) { return false; }
    }
    public static class SteamFriends
    {
        public static int GetFriendCount(EFriendFlags flags) { return 0; }
        public static CSteamID GetFriendByIndex(int index, EFriendFlags flags) { return default(CSteamID); }
        public static string GetFriendPersonaName(CSteamID friend) { return string.Empty; }
        public static string GetPersonaName() { return "Local Player"; }
        public static void ActivateGameOverlay(string dialog) { }
        public static void ActivateGameOverlayToWebPage(string url) { }
        public static void ActivateGameOverlayToStore(AppId_t app, EOverlayToStoreFlag flag) { }
    }
    public static class SteamUser
    {
        public static bool BLoggedOn() { return false; }
        public static CSteamID GetSteamID() { return default(CSteamID); }
    }
    // Workshop is unavailable: no query/update handle or successful async call.
    public static class SteamUGC
    {
        public static SteamAPICall_t CreateItem(AppId_t app, EWorkshopFileType type) { return SteamAPICall_t.Invalid; }
        public static UGCUpdateHandle_t StartItemUpdate(AppId_t app, PublishedFileId_t id) { return UGCUpdateHandle_t.Invalid; }
        public static bool SetItemTitle(UGCUpdateHandle_t handle, string title) { return false; }
        public static bool SetItemDescription(UGCUpdateHandle_t handle, string description) { return false; }
        public static bool SetItemPreview(UGCUpdateHandle_t handle, string preview) { return false; }
        public static bool SetItemTags(UGCUpdateHandle_t handle, System.Collections.Generic.IList<string> tags) { return false; }
        public static bool SetItemVisibility(UGCUpdateHandle_t handle, ERemoteStoragePublishedFileVisibility visibility) { return false; }
        public static bool SetItemContent(UGCUpdateHandle_t handle, string folder) { return false; }
        public static SteamAPICall_t SubmitItemUpdate(UGCUpdateHandle_t handle, string note) { return SteamAPICall_t.Invalid; }
        public static EItemUpdateStatus GetItemUpdateProgress(UGCUpdateHandle_t handle, out ulong processed, out ulong total)
        { processed = 0; total = 0; return default(EItemUpdateStatus); }
        public static UGCQueryHandle_t CreateQueryAllUGCRequest(EUGCQuery query, EUGCMatchingUGCType type, AppId_t creator, AppId_t consumer, uint page)
        { return UGCQueryHandle_t.Invalid; }
        public static UGCQueryHandle_t CreateQueryUGCDetailsRequest(PublishedFileId_t[] ids, uint count) { return UGCQueryHandle_t.Invalid; }
        public static bool AddRequiredTag(UGCQueryHandle_t handle, string tag) { return false; }
        public static SteamAPICall_t SendQueryUGCRequest(UGCQueryHandle_t handle) { return SteamAPICall_t.Invalid; }
        public static bool GetQueryUGCResult(UGCQueryHandle_t handle, uint index, out SteamUGCDetails_t details)
        { details = default(SteamUGCDetails_t); return false; }
        public static bool GetQueryUGCPreviewURL(UGCQueryHandle_t handle, uint index, out string url, uint capacity)
        { url = string.Empty; return false; }
        public static bool ReleaseQueryUGCRequest(UGCQueryHandle_t handle) { return false; }
        public static SteamAPICall_t SubscribeItem(PublishedFileId_t id) { return SteamAPICall_t.Invalid; }
        public static SteamAPICall_t UnsubscribeItem(PublishedFileId_t id) { return SteamAPICall_t.Invalid; }
        public static uint GetNumSubscribedItems() { return 0; }
        public static uint GetSubscribedItems(PublishedFileId_t[] ids, uint capacity) { return 0; }
        public static uint GetItemState(PublishedFileId_t id) { return 0; }
        public static bool DownloadItem(PublishedFileId_t id, bool highPriority) { return false; }
        public static bool GetItemInstallInfo(PublishedFileId_t id, out ulong size, out string folder, uint length, out uint stamp)
        { size = 0; folder = ""; stamp = 0; return false; }
    }
    public sealed class Callback<T> : IDisposable
    {
        public delegate void DispatchDelegate(T value);
        public static Callback<T> Create(DispatchDelegate handler) { return new Callback<T>(); }
        public void Dispose() { }
    }
    public sealed class CallResult<T> : IDisposable
    {
        public delegate void APIDispatchDelegate(T value, bool ioFailure);
        public static CallResult<T> Create(APIDispatchDelegate handler = null) { return new CallResult<T>(); }
        public void Set(SteamAPICall_t call, APIDispatchDelegate handler = null) { }
        public void Cancel() { }
        public void Dispose() { }
    }
}
#endif
