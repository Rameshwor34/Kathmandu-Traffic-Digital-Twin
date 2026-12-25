using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed partial class ValleyExplorer
    {
        public int SelectedSignal {get;private set;}=-1;
        public int Queue => SelectedSignal<0 ? 0 : replay.Halted(replay.Current,SelectedSignal);
        int rank=-1;
        int rankedFrame=-1;
        readonly System.Collections.Generic.List<(int negativeCount,int index)> ranking=new();

        public void StepFrame(int delta)
        {
            if(!regional || replay.Live || replay.controller!="regional" || replay.FrameCount==0) return;
            paused=true;
            if(!Touring || (MapOpen && !RouteOpen)) Traffic.Release();
            clock=Mathf.Clamp(replay.Current+delta,0,replay.FrameCount-1);
            replay.Sample(clock);
        }

        public void InspectQueue()
        {
            if(!regional || replay.Live || replay.controller!="regional" || replay.Current<0) return;
            if(rankedFrame!=replay.Current || SelectedSignal<0)
            {
                ranking.Clear();
                for(int i=0;i<replay.SignalCount;i++)
                    if(Traffic.SignalLocation(i,out _)) ranking.Add((-replay.Halted(replay.Current,i),i));
                ranking.Sort();
                rank=-1;
                rankedFrame=replay.Current;
            }
            if(ranking.Count==0) return;
            rank=(rank+1)%ranking.Count;
            CentreSignal(ranking[rank].index);
        }

        public void CentreSignal(int index)
        {
            if(!regional || replay.controller!="regional" || !Traffic.SignalLocation(index,out var pos)) return;
            if(MapOpen) { rankedFrame=-1; MapOpen=false; paused=true; }
            SelectedSignal=index;
            Traffic.Release();
            walking=false;
            pitch=47;
            yaw=20;
            transform.rotation=Quaternion.Euler(pitch,yaw,0);
            MoveTo(pos-transform.forward*102);
        }

        void QueuePanel(float width)
        {
            if(SelectedSignal<0 || MapOpen || replay.Current<0) return;
            float x=width-341;
            Block(new Rect(x,86,323,144),Ink);
            GUI.Label(new Rect(x+12,93,300,25),$"Signal {replay.SignalName(SelectedSignal)}    •    {Queue} halted",title);
            GUI.Label(new Rect(x+12,119,300,22),$"SUMO {replay.Timestamp:F0} s     {replay.rate:0.##}×     {(paused ? "Paused" : "Playing")}",caption);
            int peak=1;
            for(int i=0;i<replay.FrameCount;i++) peak=Mathf.Max(peak,replay.Halted(i,SelectedSignal));
            float step=298f/replay.FrameCount;
            for(int i=0;i<replay.FrameCount;i++)
            {
                float size=1+47f*replay.Halted(i,SelectedSignal)/peak;
                Block(new Rect(x+12+i*step,192-size,step,size),new Color(.23f,.72f,.66f));
            }
            Block(new Rect(x+12+replay.Current*step,143,2,50),new Color(1,.7f,.32f));
            GUI.Label(new Rect(x+12,198,306,24),$"Peak {peak}    K Next    ← → Step    [ ] Speed    I Hide",caption);
        }
    }
}
