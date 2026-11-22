using System;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;

namespace RFMobile
{
    public static class MobileInput
    {
        static readonly Dictionary<string, float> pending = new Dictionary<string, float>();
        static readonly Dictionary<string, float> current = new Dictionary<string, float>();
        static readonly Dictionary<string, float> previous = new Dictionary<string, float>();
        static Type steel;
        public static void Set(string key, float value) { pending[key] = value; }
        public static void Reset() { pending.Clear(); current.Clear(); previous.Clear(); }
        public static void Sample()
        {
            previous.Clear();
            foreach (var item in current) previous[item.Key] = item.Value;
            current.Clear();
            foreach (var item in pending) current[item.Key] = item.Value;
        }
        static string Name(object key)
        {
            string name = key == null ? "" : key.ToString();
            if (name == "MouseX" || name == "LookHorizontal" || name == "LookX") return "HorizontalLook";
            if (name == "MouseY" || name == "LookVertical" || name == "LookY") return "VerticalLook";
            return name;
        }
        static float Value(Dictionary<string, float> values, string key)
        { float value; return values.TryGetValue(key, out value) ? value : 0f; }
        static object Desktop(string method, object key)
        {
            try
            {
                if (steel == null) steel = MobileGameBridge.FindType("SteelInput");
                if (steel == null || key == null) return null;
                var member = steel.GetMethod(method, BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic,
                                             null, new[] { key.GetType() }, null);
                return member == null ? null : member.Invoke(null, new[] { key });
            }
            catch (Exception) { return null; }
        }
        public static float GetAxis(object key)
        {
            float touch = Value(current, Name(key));
            return Mathf.Abs(touch) > .001f ? touch : Convert.ToSingle(Desktop("GetAxis", key) ?? 0f);
        }
        public static bool GetButton(object key)
        { return Value(current, Name(key)) > .5f || (bool)(Desktop("GetButton", key) ?? false); }
        public static bool GetButtonDown(object key)
        {
            string name = Name(key);
            return Value(current, name) > .5f && Value(previous, name) <= .5f ||
                   (bool)(Desktop("GetButtonDown", key) ?? false);
        }
        public static bool GetButtonUp(object key)
        {
            string name = Name(key);
            return Value(current, name) <= .5f && Value(previous, name) > .5f ||
                   (bool)(Desktop("GetButtonUp", key) ?? false);
        }
    }
}
