using System.IO;
using NUnit.Framework;
using TrafficTwin.Protocol;
using UnityEngine;

namespace Ktdt.Tests
{
    /// <summary>EditMode mirror of the Python + dotnet golden tests (directive §8.7).</summary>
    public sealed class ProtocolGoldenTests
    {
        private static string FixtureDir()
        {
            // Assets -> KTDT (project) -> unity -> repo root.
            string repoRoot = Path.GetFullPath(Path.Combine(Application.dataPath, "..", "..", ".."));
            return Path.Combine(repoRoot, "tests", "fixtures", "protocol_v1");
        }

        [TestCase("hello")]
        [TestCase("frame")]
        [TestCase("snapshot")]
        [TestCase("ping")]
        public void GoldenBytesDecodeToSingleMessage(string name)
        {
            string dir = FixtureDir();
            byte[] blob = File.ReadAllBytes(Path.Combine(dir, name + ".bin"));
            var decoder = new MessageDecoder();
            var messages = decoder.Feed(blob, 0, blob.Length);
            Assert.AreEqual(1, messages.Count, name);
            Assert.AreEqual(0, decoder.BufferedBytes, name);
            StringAssert.Contains("\"type\"", messages[0]);
        }

        [Test]
        public void OversizeLengthRejected()
        {
            var decoder = new MessageDecoder(maxBytes: 16);
            byte[] header = { 0xFF, 0xFF, 0xFF, 0xFF };
            Assert.Throws<ProtocolCodecException>(() => decoder.Feed(header, 0, header.Length));
        }
    }
}
