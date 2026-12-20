using System;
using System.IO;
using TrafficTwin.Client;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEditor.Recorder;
using UnityEditor.Recorder.Encoder;
using UnityEditor.Recorder.Input;
using UnityEngine;

namespace Ktdt.Editor
{
    [InitializeOnLoad]
    public static class Cinematic
    {
        const string Key = "KTDT.Capture";
        const int Frames = 240;
        static RecorderController recorder;
        static int first;
        static ValleyReplay replay;

        static Cinematic()
        {
            EditorApplication.playModeStateChanged += state => {
                if (state != PlayModeStateChange.EnteredPlayMode || !SessionState.GetBool(Key,false)) return;
                SessionState.EraseBool(Key);
                EditorApplication.update += Tick;
            };
        }

        public static void Capture()
        {
            EditorSceneManager.OpenScene(WorldBake.ScenePath);
            ShaderUtil.allowAsyncCompilation = false;
            SessionState.SetBool(Key,true);
            EditorApplication.EnterPlaymode();
        }

        static void Tick()
        {
            try
            {
                if (recorder == null)
                {
                    replay = UnityEngine.Object.FindObjectOfType<ValleyReplay>();
                    replay.manual = true;
                    replay.Load();
                    RenderSettings.sun.intensity = .84f;
                    RenderSettings.ambientLight = new Color(.45f,.53f,.65f);
                    var settings = ScriptableObject.CreateInstance<RecorderControllerSettings>();
                    var movie = ScriptableObject.CreateInstance<MovieRecorderSettings>();
                    movie.name = "Kathmandu";
                    movie.Enabled = true;
                    movie.EncoderSettings = new CoreEncoderSettings {
                        Codec = CoreEncoderSettings.OutputCodec.MP4,
                        EncodingQuality = CoreEncoderSettings.VideoEncodingQuality.High
                    };
                    movie.AudioInputSettings.PreserveAudio = false;
                    movie.ImageInputSettings = new CameraInputSettings { OutputWidth=3840, OutputHeight=2160 };
                    var folder = Path.Combine(WorldBake.Root,"renders");
                    Directory.CreateDirectory(folder);
                    movie.OutputFile = Path.Combine(folder,"corridor");
                    settings.AddRecorderSettings(movie);
                    settings.FrameRate = 24;
                    settings.SetRecordModeToFrameInterval(0,Frames-1);
                    recorder = new RecorderController(settings);
                    recorder.PrepareRecording();
                    if (!recorder.StartRecording()) throw new InvalidOperationException("Recorder startup failed");
                    first = Time.frameCount;
                }
                int frame = Time.frameCount-first;
                if (frame>2 && !recorder.IsRecording())
                {
                    Debug.Log("KTDT capture ended at " + frame);
                    EditorApplication.Exit(frame>=Frames-1 ? 0 : 1);
                    return;
                }
                if (frame>Frames+50) throw new TimeoutException("Recorder did not finish");
                replay.Show(Math.Min(frame/2,replay.FrameCount-1));
                float t = Mathf.SmoothStep(0,1,frame/(Frames-1f));
                var target = new Vector3(Mathf.Lerp(-480,-335,t),2000,Mathf.Lerp(-30,-87,t));
                if (!Physics.Raycast(target,Vector3.down,out var hit,3000)) throw new Exception("Missing ground");
                var camera = Camera.main;
                camera.fieldOfView = 40;
                var orientation = Quaternion.Euler(47+10*t,-24+52*t,0);
                camera.transform.SetPositionAndRotation(hit.point-orientation*Vector3.forward*
                    Mathf.Lerp(535,132,t),orientation);
            }
            catch (Exception ex)
            {
                Debug.LogException(ex);
                EditorApplication.Exit(1);
            }
        }
    }
}
