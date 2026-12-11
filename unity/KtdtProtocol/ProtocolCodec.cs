using System;
using System.Collections.Generic;
using System.Text;

namespace Ktdt.Protocol
{
    /// <summary>Thrown when wire framing is invalid. Terminal for the connection.</summary>
    public sealed class ProtocolCodecException : Exception
    {
        public ProtocolCodecException(string message) : base(message) { }
    }

    /// <summary>Protocol v1 constants (mirror traffic_twin.protocol.messages).</summary>
    public static class ProtocolConstants
    {
        public const string Name = "traffic-twin";
        public const int Version = 1;
        public const string Crs = "EPSG:32645";
        public const int DefaultMaxMessageBytes = 16 * 1024 * 1024;
    }

    /// <summary>
    /// Length-prefixed JSON framing, byte-for-byte compatible with the Python
    /// reference codec (src/traffic_twin/protocol/codec.py): 4-byte unsigned
    /// little-endian payload length + UTF-8 JSON payload. This pure library
    /// deliberately has no JSON parser dependency: it frames/unframes raw
    /// JSON strings; DTO parsing lives in the Unity runtime layer
    /// (Newtonsoft) and in tests (System.Text.Json).
    /// </summary>
    public static class ProtocolCodec
    {
        public const int HeaderBytes = 4;

        public static byte[] Encode(string jsonPayload, int maxBytes = ProtocolConstants.DefaultMaxMessageBytes)
        {
            byte[] payload = Encoding.UTF8.GetBytes(jsonPayload ?? throw new ArgumentNullException(nameof(jsonPayload)));
            if (payload.Length > maxBytes)
                throw new ProtocolCodecException(
                    $"encoded message is {payload.Length} bytes, exceeding the {maxBytes}-byte limit");
            byte[] frame = new byte[HeaderBytes + payload.Length];
            frame[0] = (byte)(payload.Length & 0xFF);
            frame[1] = (byte)((payload.Length >> 8) & 0xFF);
            frame[2] = (byte)((payload.Length >> 16) & 0xFF);
            frame[3] = (byte)((payload.Length >> 24) & 0xFF);
            Buffer.BlockCopy(payload, 0, frame, HeaderBytes, payload.Length);
            return frame;
        }

        public static uint ReadLengthPrefix(byte[] buffer, int offset)
        {
            if (buffer == null) throw new ArgumentNullException(nameof(buffer));
            if (offset < 0 || offset + HeaderBytes > buffer.Length)
                throw new ArgumentException("offset outside buffer for 4-byte length prefix", nameof(offset));
            return (uint)(buffer[offset]
                          | (buffer[offset + 1] << 8)
                          | (buffer[offset + 2] << 16)
                          | (buffer[offset + 3] << 24));
        }
    }

    /// <summary>
    /// Incremental decoder: Feed() arbitrary chunks, get back complete JSON
    /// payloads. Tolerates fragmentation/coalescing like the Python decoder.
    /// </summary>
    public sealed class MessageDecoder
    {
        private readonly List<byte> _buffer = new List<byte>();
        private readonly int _maxBytes;

        public MessageDecoder(int maxBytes = ProtocolConstants.DefaultMaxMessageBytes)
        {
            _maxBytes = maxBytes;
        }

        public int BufferedBytes => _buffer.Count;

        public List<string> Feed(byte[] data, int offset, int count)
        {
            if (data == null) throw new ArgumentNullException(nameof(data));
            var messages = new List<string>();
            if (count > 0)
                _buffer.AddRange(new ArraySegment<byte>(data, offset, count));
            while (_buffer.Count >= ProtocolCodec.HeaderBytes)
            {
                uint length = (uint)(_buffer[0] | (_buffer[1] << 8) | (_buffer[2] << 16) | (_buffer[3] << 24));
                if (length > _maxBytes)
                    throw new ProtocolCodecException(
                        $"declared message length {length} exceeds the {_maxBytes}-byte limit");
                if (_buffer.Count < ProtocolCodec.HeaderBytes + (int)length)
                    break;
                byte[] payload = _buffer.GetRange(ProtocolCodec.HeaderBytes, (int)length).ToArray();
                _buffer.RemoveRange(0, ProtocolCodec.HeaderBytes + (int)length);
                messages.Add(Encoding.UTF8.GetString(payload));
            }
            return messages;
        }
    }
}
