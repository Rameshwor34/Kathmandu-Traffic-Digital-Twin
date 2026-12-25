using System;
using System.IO;
using System.Net;
using System.Threading;
using UnityEditor;
using UnityEngine;

namespace TrafficTwin.Web
{
    // Serves the project's Site folder to this computer only, to try the page before it is published.
    public static class WebServe
    {
        public const string Address="http://localhost:8123/";
        static HttpListener listener;

        [MenuItem("KTDT/Serve the site on this computer")]
        public static void Run()
        {
            Stop();
            string root=Path.GetFullPath(Path.Combine(Application.dataPath,"../Site"));
            var mine=listener=new HttpListener();
            mine.Prefixes.Add(Address);
            mine.Start();
            AssemblyReloadEvents.beforeAssemblyReload+=Stop;
            EditorApplication.quitting+=Stop;
            new Thread(()=> { while(mine.IsListening) try { Answer(mine.GetContext(),root); } catch(Exception) { } }) {IsBackground=true}.Start();
            Debug.Log("KTDT web site at "+Address);
        }

        public static void Stop() { listener?.Close(); listener=null; }

        static void Answer(HttpListenerContext context,string root)
        {
            string path=Path.GetFullPath(Path.Combine(root,Uri.UnescapeDataString(context.Request.Url.AbsolutePath).TrimStart('/')));
            using var reply=context.Response;
            if(Directory.Exists(path)) path=Path.Combine(path,"index.html");
            if(!path.StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase) || !File.Exists(path))
            {
                reply.StatusCode=404;
                return;
            }
            reply.ContentType=Path.GetExtension(path) switch {
                ".html"=>"text/html", ".css"=>"text/css", ".js" or ".mjs"=>"text/javascript", ".json"=>"application/json",
                ".jpg"=>"image/jpeg", ".wasm"=>"application/wasm", _=>"application/octet-stream" };
            reply.Headers["Cache-Control"]="no-store";
            var data=File.ReadAllBytes(path);
            reply.ContentLength64=data.Length;
            reply.OutputStream.Write(data,0,data.Length);
        }
    }
}
