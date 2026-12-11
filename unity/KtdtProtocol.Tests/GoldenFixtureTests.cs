using System;
using System.IO;
using System.Text;
using System.Text.Json;
using Ktdt.Protocol;
using Xunit;

namespace KtdtProtocol.Tests
{
    /// <summary>
    /// Cross-language contract tests (directive §8.7): decode the Python
    /// golden fixtures in tests/fixtures/protocol_v1/ and compare against
    /// the JSON expectations. Fractional numbers are compared with a small
    /// tolerance via JsonElement deep-equality on re-serialized values is
    /// brittle across writers, so numbers are compared numerically here.
    /// </summary>
    public sealed class GoldenFixtureTests
    {
        private static string FixtureDir()
        {
            var dir = new DirectoryInfo(AppContext.BaseDirectory);
            while (dir != null)
            {
                string candidate = Path.Combine(dir.FullName, "tests", "fixtures", "protocol_v1");
                if (Directory.Exists(candidate)) return candidate;
                dir = dir.Parent;
            }
            throw new DirectoryNotFoundException("tests/fixtures/protocol_v1 not found above test output");
        }

        private static void AssertJsonEqual(JsonElement expected, JsonElement actual, string path)
        {
            switch (expected.ValueKind)
            {
                case JsonValueKind.Object:
                    Assert.Equal(JsonValueKind.Object, actual.ValueKind);
                    foreach (var property in expected.EnumerateObject())
                    {
                        Assert.True(actual.TryGetProperty(property.Name, out var actualProperty),
                            $"missing {path}/{property.Name}");
                        AssertJsonEqual(property.Value, actualProperty, path + "/" + property.Name);
                    }
                    break;
                case JsonValueKind.Array:
                    Assert.Equal(JsonValueKind.Array, actual.ValueKind);
                    Assert.Equal(expected.GetArrayLength(), actual.GetArrayLength());
                    int index = 0;
                    foreach (var item in expected.EnumerateArray())
                        AssertJsonEqual(item, actual[index++], $"{path}[{index - 1}]");
                    break;
                case JsonValueKind.Number:
                    Assert.Equal(JsonValueKind.Number, actual.ValueKind);
                    Assert.Equal(expected.GetDouble(), actual.GetDouble(), precision: 9);
                    break;
                default:
                    Assert.Equal(expected.ValueKind, actual.ValueKind);
                    Assert.Equal(expected.ToString(), actual.ToString());
                    break;
            }
        }

        [Theory]
        [InlineData("hello")]
        [InlineData("frame")]
        [InlineData("snapshot")]
        [InlineData("ping")]
        public void GoldenFixtureDecodesToExpectation(string name)
        {
            string dir = FixtureDir();
            byte[] blob = File.ReadAllBytes(Path.Combine(dir, name + ".bin"));
            using JsonDocument expected = JsonDocument.Parse(File.ReadAllText(Path.Combine(dir, name + ".json")));

            var decoder = new MessageDecoder();
            var messages = decoder.Feed(blob, 0, blob.Length);
            Assert.Single(messages);
            using JsonDocument actual = JsonDocument.Parse(messages[0]);
            AssertJsonEqual(expected.RootElement, actual.RootElement, name);
        }

        [Theory]
        [InlineData("hello")]
        [InlineData("frame")]
        [InlineData("snapshot")]
        [InlineData("ping")]
        public void GoldenFixtureDecodesByteByByte(string name)
        {
            string dir = FixtureDir();
            byte[] blob = File.ReadAllBytes(Path.Combine(dir, name + ".bin"));
            var decoder = new MessageDecoder();
            var messages = new System.Collections.Generic.List<string>();
            for (int i = 0; i < blob.Length; i++)
                messages.AddRange(decoder.Feed(blob, i, 1));
            Assert.Single(messages);
            Assert.Equal(0, decoder.BufferedBytes);
        }

        [Theory]
        [InlineData("hello")]
        [InlineData("frame")]
        [InlineData("snapshot")]
        [InlineData("ping")]
        public void GoldenFixtureReencodesIdentically(string name)
        {
            // Python encodes compact + sorted keys; C# must accept those
            // bytes, and re-encoding the decoded payload string (already
            // compact/sorted on the wire) must reproduce the fixture.
            string dir = FixtureDir();
            byte[] blob = File.ReadAllBytes(Path.Combine(dir, name + ".bin"));
            var decoder = new MessageDecoder();
            string payload = decoder.Feed(blob, 0, blob.Length)[0];
            Assert.Equal(blob, ProtocolCodec.Encode(payload));
        }

        [Fact]
        public void OversizeDeclaredLengthIsRejected()
        {
            var decoder = new MessageDecoder(maxBytes: 16);
            byte[] header = { 0xFF, 0xFF, 0xFF, 0xFF };
            Assert.Throws<ProtocolCodecException>(() => decoder.Feed(header, 0, header.Length));
        }

        [Fact]
        public void EncodeRejectsOversizePayload()
        {
            string big = new string('x', 64);
            Assert.Throws<ProtocolCodecException>(() => ProtocolCodec.Encode(big, maxBytes: 16));
        }

        [Fact]
        public void LengthPrefixIsLittleEndianKnownPoint()
        {
            // "{\"a\":1}" is 7 bytes -> 07 00 00 00 (matches Python "<I").
            byte[] encoded = ProtocolCodec.Encode("{\"a\":1}");
            Assert.Equal(0x07, encoded[0]);
            Assert.Equal(0x00, encoded[1]);
            Assert.Equal("{\"a\":1}", Encoding.UTF8.GetString(encoded, 4, encoded.Length - 4));
        }
    }
}
