using System;
using System.Collections.Concurrent;
using System.IO;
using System.Net.Security;
using System.Net.Sockets;
using System.Security.Authentication;
using System.Threading;

namespace TrafficTwin.Protocol
{
    /// <summary>
    /// Blocking TCP (optionally TLS) transport for Protocol v1. A background
    /// reader thread decodes length-prefixed JSON and enqueues raw payloads;
    /// the Unity main thread drains them with <see cref="TryDequeue"/> (or the
    /// <see cref="MessageReceived"/> callback, called on the reader thread —
    /// marshal to the main thread before touching Unity objects, as
    /// <c>TrafficTwinReceiver</c> does via the queue).
    /// </summary>
    public sealed class ProtocolTransportClient : IDisposable
    {
        private readonly string _host;
        private readonly int _port;
        private readonly string _authToken;
        private readonly bool _useTls;
        private readonly string _tlsTargetHost;
        private readonly RemoteCertificateValidationCallback _certificateValidator;

        private TcpClient _tcp;
        private Stream _stream;
        private Thread _readerThread;
        private volatile bool _running;
        private readonly ConcurrentQueue<string> _incoming = new ConcurrentQueue<string>();
        private readonly object _sendLock = new object();

        public string LastError { get; private set; }
        public bool IsConnected => _running && _tcp != null && _tcp.Connected;

        /// <summary>Raised on the reader thread for each decoded JSON payload.</summary>
        public event Action<string> MessageReceived;

        /// <param name="authToken">Shared token the server requires in HELLO (null = none).</param>
        /// <param name="useTls">Wrap the socket in TLS after connect (server must use tls_context).</param>
        /// <param name="tlsTargetHost">Certificate name; defaults to <paramref name="host"/>.</param>
        /// <param name="certificateValidator">Custom validation; null = platform default validation.</param>
        public ProtocolTransportClient(
            string host, int port,
            string authToken = null,
            bool useTls = false,
            string tlsTargetHost = null,
            RemoteCertificateValidationCallback certificateValidator = null)
        {
            _host = host;
            _port = port;
            _authToken = authToken;
            _useTls = useTls;
            _tlsTargetHost = tlsTargetHost ?? host;
            _certificateValidator = certificateValidator;
        }

        public void Connect()
        {
            _tcp = new TcpClient();
            _tcp.Connect(_host, _port);
            _stream = _tcp.GetStream();
            if (_useTls)
            {
                var ssl = new SslStream(_stream, false, _certificateValidator);
                ssl.AuthenticateAsClient(_tlsTargetHost, null, SslProtocols.Tls12, false);
                _stream = ssl;
            }
            _running = true;
            _readerThread = new Thread(ReaderLoop) { IsBackground = true, Name = "traffic-twin-reader" };
            _readerThread.Start();
        }

        private void ReaderLoop()
        {
            var decoder = new MessageDecoder();
            byte[] buffer = new byte[65536];
            try
            {
                while (_running)
                {
                    int read = _stream.Read(buffer, 0, buffer.Length);
                    if (read <= 0) break;
                    foreach (string json in decoder.Feed(buffer, 0, read))
                    {
                        _incoming.Enqueue(json);
                        MessageReceived?.Invoke(json);
                    }
                }
            }
            catch (Exception ex) when (ex is IOException || ex is SocketException || ex is ProtocolCodecException)
            {
                if (_running) LastError = ex.Message;
            }
            finally
            {
                _running = false;
            }
        }

        public bool TryDequeue(out string json)
        {
            return _incoming.TryDequeue(out json);
        }

        public int PendingCount => _incoming.Count;

        public void Send(object message)
        {
            byte[] frame = ProtocolCodec.Encode(message);
            lock (_sendLock)
            {
                _stream.Write(frame, 0, frame.Length);
                _stream.Flush();
            }
        }

        public void SendHello(string clientName = "traffic-twin-unity")
        {
            Send(new HelloMessage { Client = clientName, AuthToken = _authToken });
        }

        public void SendPing(object nonce)
        {
            Send(new PingMessage { Nonce = nonce });
        }

        public void SendResync()
        {
            Send(new ResyncMessage());
        }

        public void SendBye()
        {
            try { Send(new ByeMessage()); } catch { /* peer may already be gone */ }
        }

        public void Dispose()
        {
            SendBye();
            _running = false;
            try { _stream?.Dispose(); } catch { }
            try { _tcp?.Close(); } catch { }
            _readerThread?.Join(1000);
        }
    }
}
