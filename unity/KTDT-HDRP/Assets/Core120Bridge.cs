using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

public sealed partial class Core120World
{
    // The centre lines come from OSM. Only plan coordinates are mapped. The
    // section, rails and return flights are an exterior illustration.
    [Serializable] sealed class BridgePoint
    {
        public double east,north;
        public Vector2 Plan=>new((float)(east-334488.94),(float)(north-3066643.29));
    }
    [Serializable] sealed class BridgeWay {public BridgePoint[] points;}
    [Serializable] sealed class BridgeFile {public BridgeWay[] ways;}
    readonly List<(Vector2 a,Vector2 b,float r)> bridgeStairs=new();
    Vector2 deckA,deckB;
    float deckLevel;

    void ReadBridge()
    {
        string file=Path.Combine(Root,"research/results/explorer/arcs/bridge.json");
        if(!File.Exists(file))return;
        var ways=JsonUtility.FromJson<BridgeFile>(File.ReadAllText(file)).ways;
        deckA=ways[0].points[0].Plan;deckB=ways[0].points[1].Plan;
        float high=float.NegativeInfinity;
        for(int k=0;k<=48;k++)
        {
            var p=Vector2.Lerp(deckA,deckB,k/48f);
            high=Mathf.Max(high,Ground(p.x,p.y));
        }
        deckLevel=high+5.95f;
        for(int i=1;i<=2;i++)
        {
            var p=ways[i].points;
            var top=p[1].Plan;
            if(Vector2.Distance(top,i==1?deckA:deckB)>.01f)throw new InvalidDataException("Detached bridge stairs");
            bridgeStairs.Add((top,p[0].Plan,.96f));
            bridgeStairs.Add((top,p[2].Plan,1.25f));
        }
        Debug.Log($"KTDT Pulchowk footbridge {(deckB-deckA).magnitude:F3} m, {bridgeStairs.Count} approaches");
    }
    static Vector3 BridgeAt(Vector2 p,float height)=>new(p.x,height,p.y);
    // The regional river-bridge bake put this footway near ground level.
    // Restrict removal to its two tiles and the original 2.50 m envelope.
    void ReplaceLowDeck(int id,Vector3[] points,ref int[] dry)
    {
        if(bridgeStairs.Count==0||(id!=385&&id!=386))return;
        int kept=0;
        bool OnDeck(int i)=>SegmentGap(Horizontal(points[i]),deckA,deckB)<1.32f*1.32f;
        for(int i=0;i<dry.Length;i+=3)
        {
            if(OnDeck(i)&&OnDeck(i+1)&&OnDeck(i+2))continue;
            dry[kept++]=i;dry[kept++]=i+1;dry[kept++]=i+2;
        }
        if(kept==dry.Length)return;
        if(dry.Length-kept!=(id==385?184:368)*3)
            throw new InvalidDataException("Regional footbridge mesh changed, check the replacement footprint");
        Array.Resize(ref dry,kept);
    }
    void AttachBridge(int id,Transform owner)
    {
        if(bridgeStairs.Count==0||id!=385)return;
        PrepareFinish();
        var mesh=new DetailBatch();
        var a=BridgeAt(deckA,deckLevel);var b=BridgeAt(deckB,deckLevel);
        var dir=(b-a).normalized;
        var across=Vector3.Cross(Vector3.up,dir);
        Vector3 Deck(float t)=>Vector3.Lerp(a,b,t)+Vector3.up*(1.8f*t*(1-t));
        for(int k=0;k<12;k++)
        {
            var p=Deck(k/12f);var q=Deck((k+1)/12f);
            mesh.Girder(p,q,2.18f,.48f,3);
            for(int s=-1;s<=1;s+=2)
            {
                var edge=across*(s*1.055f);
                mesh.Railing(p+edge,q+edge);
                // Muted fascia with no copied advertising or brand.
                mesh.Girder(p+edge+Vector3.up*.84f,q+edge+Vector3.up*.84f,.105f,1.09f,8);
            }
        }
        foreach(var flight in bridgeStairs)
        {
            var top=BridgeAt(flight.a,deckLevel);
            var basePt=BridgeAt(flight.b,Ground(flight.b.x,flight.b.y)+.24f);
            var forward=BridgeAt((flight.b-flight.a).normalized,0);
            var side=Vector3.Cross(Vector3.up,forward);
            var approach=top+forward*.94f;
            if(flight.r<1)
            {
                mesh.Basis(top,forward);
                mesh.Box(3,0,-.23f,0,2.57f,.46f,2.21f);
                mesh.Box(3,0,-3.52f,0,1.65f,6.25f,1.51f);
                mesh.Box(5,0,-.64f,0,2.16f,.42f,1.88f);
                mesh.Stair(approach,basePt,1.83f);
            }
            else
            {
                // Shorter southern plan legs are modelled as a return flight.
                var mid=basePt;mid.y=(top.y+basePt.y)*.5f;
                var inset=side*.61f;
                mesh.Stair(approach-inset,mid-inset,1.15f);
                mesh.Basis(mid,forward);
                mesh.Box(3,0,-.14f,.36f,2.46f,.28f,.94f);
                mesh.Railing(mid-side*1.21f+forward*.78f,mid+side*1.21f+forward*.78f);
                var foot=approach+inset;foot.y=Ground(foot.x,foot.z)+.24f;
                mesh.Stair(mid+inset,foot,1.15f);
            }
        }
        Geometry("Pulchowk pedestrian bridge",owner,mesh.xyz.ToArray(),mesh.uv.ToArray(),
            new[]{mesh.tri.ToArray()},new[]{localFinish},false);
    }
    sealed partial class DetailBatch
    {
        public void Girder(Vector3 a,Vector3 b,float width,float height,int tint)
        {
            var along=(b-a)*.5f;
            var side=Vector3.Cross(Vector3.up,along).normalized*(width*.5f);
            var up=Vector3.up*(height*.5f);
            var mid=(a+b)*.5f-up;
            Quad(mid+up,along,side,tint);Quad(mid-up,side,along,tint);
            Quad(mid+side,up,along,tint);Quad(mid-side,along,up,tint);
            Quad(mid+along,side,up,tint);Quad(mid-along,up,side,tint);
        }
        public void Railing(Vector3 a,Vector3 b)
        {
            var height=Vector3.up*1.02f;
            Girder(a+height,b+height,.075f,.072f,7);
            Girder(a+height*.18f,b+height*.18f,.055f,.054f,7);
            int n=Mathf.Max(1,Mathf.CeilToInt((b-a).magnitude/.22f));
            for(int i=0;i<=n;i++)
            {
                Basis(Vector3.Lerp(a,b,i/(float)n),Vector3.forward);
                Box(7,0,.49f,0,.038f,1.02f,.038f);
            }
        }
        public void Stair(Vector3 top,Vector3 foot,float width)
        {
            var flat=top-foot;flat.y=0;
            int n=Mathf.CeilToInt((top.y-foot.y)/.205f);
            var step=(top-foot)/n;
            var side=Vector3.Cross(Vector3.up,flat.normalized)*((width-.055f)*.5f);
            Girder(top-Vector3.up*.13f,foot-Vector3.up*.13f,width,.26f,3);
            Railing(top+side,foot+side);Railing(top-side,foot-side);
            for(int i=0;i<n;i++)
            {
                Basis(foot+step*(i+.5f),flat.normalized);
                Box(3,0,-.045f,0,width,step.y+.095f,flat.magnitude/n+.006f);
                Box(5,0,step.y*.5f,-flat.magnitude/(2*n),width,.043f,.055f);
            }
        }
    }
}
