using System;
using System.Reflection;
using UnityEngine;
using UnityEngine.Scripting;

namespace RFMobile
{
    // Reflection keeps the adapters independent of recovered assembly names. These
    // well-known Ravenfield member paths are probes, NOT a verified universal API.
    [Preserve]
    public static class MobileGameBridge
    {
        const BindingFlags Flags = BindingFlags.Public | BindingFlags.NonPublic |
                                   BindingFlags.Instance | BindingFlags.Static;
        static Type playerType;
        static Type gameType;
        static bool warnedBots;
        public static Func<string> ContextOverride;
        public static Action<int> BotLimitOverride;

        public static Type FindType(string name)
        {
            foreach (var assembly in AppDomain.CurrentDomain.GetAssemblies())
            {
                var type = assembly.GetType(name, false);
                if (type != null) return type;
            }
            return null;
        }
        public static object Member(object target, string name)
        {
            if (target == null) return null;
            var type = target as Type ?? target.GetType();
            object instance = target is Type ? null : target;
            var field = type.GetField(name, Flags);
            if (field != null) return field.GetValue(instance);
            var property = type.GetProperty(name, Flags);
            return property != null && property.GetIndexParameters().Length == 0
                ? property.GetValue(instance, null) : null;
        }
        public static string Context()
        {
            if (ContextOverride != null) return ContextOverride();
            try
            {
                if (playerType == null) playerType = FindType("FpsActorController");
                object player = Member(playerType, "instance");
                object actor = Member(player, "actor");
                object seat = Member(actor, "seat");
                object vehicle = Member(seat, "vehicle");
                if (vehicle == null) return "Infantry";
                for (var type = vehicle.GetType(); type != null; type = type.BaseType)
                {
                    string name = type.Name.ToLowerInvariant();
                    if (name.Contains("helicopter")) return "Helicopter";
                    if (name.Contains("airplane") || name.Contains("fixedwing") || name.Contains("jet")) return "Jet";
                }
                return "Ground";
            }
            catch (Exception) { return "Infantry"; }
        }
        public static void ApplyBotLimit(int cap)
        {
            if (BotLimitOverride != null) { BotLimitOverride(cap); return; }
            try
            {
                if (gameType == null) gameType = FindType("GameManager");
                var getter = gameType == null ? null : gameType.GetMethod("GameParameters", Flags, null, Type.EmptyTypes, null);
                var parameters = getter == null || !getter.IsStatic ? null : getter.Invoke(null, null);
                var field = parameters == null ? null : parameters.GetType().GetField("actorCount", Flags);
                // Only mutate a persistent reference object; boxed value types would be a silent no-op.
                if (field != null && field.FieldType == typeof(int) && !parameters.GetType().IsValueType)
                {
                    field.SetValue(parameters, Math.Min((int)field.GetValue(parameters), cap));
                    return;
                }
            }
            catch (Exception error) { Debug.LogWarning("RF bot adapter: " + error.GetType().Name); }
            if (!warnedBots)
            {
                warnedBots = true;
                Debug.LogWarning("RF bot cap adapter not resolved. Wire BotLimitOverride before match creation; " +
                                 "DeviceTierManager.BotLimit alone does not limit spawning.");
            }
        }
    }
}
