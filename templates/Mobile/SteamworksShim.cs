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
    public static class SteamFriends
    {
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
    public static class SteamUGC
    {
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
