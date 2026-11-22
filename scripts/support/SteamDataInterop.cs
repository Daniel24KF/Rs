using System;
namespace Steamworks
{
    // Managed DTO string conversion only; never initialize a Steam API context.
    public static class InteropHelp
    {
        public static string ByteArrayToStringUTF8(byte[] buffer)
        {
            if (buffer == null) throw new ArgumentNullException("buffer");
            int length = Array.IndexOf(buffer, (byte)0);
            return System.Text.Encoding.UTF8.GetString(buffer, 0, length < 0 ? buffer.Length : length);
        }
        public static void StringToByteArrayUTF8(string value, byte[] buffer, int capacity)
        {
            if (value == null) throw new ArgumentNullException("value");
            if (buffer == null) throw new ArgumentNullException("buffer");
            if (capacity <= 0 || capacity > buffer.Length) throw new ArgumentOutOfRangeException("capacity");
            byte[] encoded = System.Text.Encoding.UTF8.GetBytes(value);
            if (encoded.Length >= capacity) throw new ArgumentException("UTF-8 string exceeds DTO buffer capacity.");
            Array.Clear(buffer, 0, capacity);
            Array.Copy(encoded, buffer, encoded.Length);
        }
    }
}
