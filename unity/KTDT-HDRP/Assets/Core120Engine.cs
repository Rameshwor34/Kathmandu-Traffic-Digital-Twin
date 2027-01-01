using System;
using UnityEngine;

// A stylised four-stroke single for the optional guided ride. The sound is generated
// locally. RPM, gears and throttle are estimates for listening, never simulator data.
[DisallowMultipleComponent]
public sealed class Core120Engine : MonoBehaviour
{
    const int Hz=48000;
    AudioClip stream;
    AudioSource voice;
    Motor motor;

#if UNITY_EDITOR
    // Offline PCM check. Does not open the sound device or change system volume.
    public static void CheckMotor()
    {
        var test=new Motor();
        var samples=new float[2048];
        foreach(float speed in new[]{-1f,0f,6f,11f,16f,4f,-1f})
        {
            test.target=speed;
            float peak=0;
            for(int block=0;block<48;block++)
            {
                test.Read(samples);
                foreach(float sample in samples)
                {
                    if(!(Math.Abs(sample)<=.12f))throw new InvalidOperationException("Engine sample outside limits");
                    if(block>=4)peak=Math.Max(peak,Math.Abs(sample));
                }
            }
            if(speed<0?peak!=0:peak<.001f)throw new InvalidOperationException("Engine mute or output failed");
        }
        Debug.Log("KTDT stereo engine PCM and mute passed");
    }
#endif

    // Invoke on the main thread. Off is the default and allocates no sound source.
    public void Drive(bool on,float metresPerSecond)
    {
        if(!on||!isActiveAndEnabled)
        {
            if(motor!=null)motor.target=-1;
            return;
        }
        float pace=metresPerSecond>=0?Math.Min(metresPerSecond,22):0;
        if(motor==null)
        {
            motor=new Motor();
            voice=gameObject.AddComponent<AudioSource>();
            voice.playOnAwake=false;
            voice.spatialBlend=0;
            voice.loop=true;
            stream=AudioClip.Create("KTDT • commuter",Hz*4,2,Hz,true,motor.Read);
            voice.clip=stream;
        }
        motor.target=pace;
        if(!voice.isPlaying)voice.Play();
    }

    void OnDisable()
    {
        if(motor!=null)motor.target=-1;
        if(voice)voice.Stop();
    }

    void OnDestroy()
    {
        if(voice)
        {
            voice.Stop();
            voice.clip=null;
            Destroy(voice);
        }
        if(stream)Destroy(stream);
    }

    // The PCM callback owns all fields except target. No engine API calls, locks
    // or allocations occur on the audio thread. The mono combustion path has a
    // stereo layer of independent, band-limited wind around it.
    sealed class Motor
    {
        public volatile float target=-1;
        const int Size=4096;
        const int Mask=Size-1;
        readonly float[] impulse=new float[Size];
        readonly float[] exhaust=new float[Size];
        readonly float[] crank=new float[1024];
        readonly float[] ratio={778,505,364,278};
        readonly float[] up={5.55f,9,13.1f};
        readonly float[] down={4.2f,7.4f,11.3f};
        uint seed=0xED71B4u;
        float speed,lag,gain,load,rpm=1280,phase=.99f,firing=1,cut,clutch;
        float leftLo,leftHi,rightLo,rightHi,pressure,air,flutter;
        int index,gear;

        public Motor()
        {
            // Decaying exhaust modes, a short valve tick and a reflected pulse.
            // Fade the finite tail to keep the circular buffer boundary continuous.
            for(int n=0;n<Size;n++)
            {
                double t=n/(double)Hz;
                double wave=.72*Math.Exp(-53*t)*Math.Sin(2*Math.PI*97*t)
                           +.44*Math.Exp(-79*t)*Math.Sin(2*Math.PI*184*t)
                           +.28*Math.Exp(-154*t)*Math.Sin(2*Math.PI*349*t)
                           +.15*Math.Exp(-370*t)*Math.Sin(2*Math.PI*1140*t);
                double echo=t-.0057;
                if(echo>0)wave-=.25*Math.Exp(-72*echo)*Math.Sin(2*Math.PI*129*echo);
                impulse[n]=(float)(wave*Math.Min(1,(Size-1-n)/384.0));
            }
            for(int n=0;n<crank.Length;n++)
            {
                double t=n*2*Math.PI/crank.Length;
                crank[n]=(float)(.13*Math.Sin(t)+.055*Math.Sin(2*t+.54)+.026*Math.Sin(5*t+.21));
            }
        }

        float Noise()
        {
            seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;
            return (seed>>8)*(2f/16777216)-1;
        }

        void Shift()
        {
            if(clutch>0)return;
            int previous=gear;
            if(gear<up.Length&&speed>up[gear])gear++;
            else if(gear>0&&speed<down[gear-1])gear--;
            if(gear==previous)return;
            clutch=.23f;
            cut=gear>previous?.88f:.45f;
        }

        void Fire()
        {
            // One firing per two revolutions. Small cycle-to-cycle jitter softens
            // the idle. The resonances ring across successive firing intervals.
            firing=1+Noise()*(.017f-.011f*load);
            float kick=(.52f+.41f*load+.07f*Noise())*(1-cut);
            for(int i=0;i<Size;i++)exhaust[(index+i)&Mask]+=kick*impulse[i];
            air=kick;
        }

        static float Wind(float noise,ref float low,ref float high)
        {
            high+=.191f*(noise-high);
            low+=.017f*(noise-low);
            return high-low;
        }

        public void Read(float[] samples)
        {
            float requested=target;
            if(requested<0&&gain<=0)
            {
                Array.Clear(samples,0,samples.Length);
                return;
            }
            float pace=Math.Max(0,requested);
            for(int i=0;i<samples.Length;i+=2)
            {
                speed+=.0004f*(pace-speed);
                lag+=.00012f*(speed-lag);
                float acceleration=(speed-lag)*5.76f;
                float demand=Math.Max(0,Math.Min(1,.11f+.025f*speed+.16f*acceleration));
                load+=.0003f*(demand-load);
                if((index&63)==0)Shift();
                clutch=Math.Max(0,clutch-1f/Hz);
                cut*=.99964f;
                float desired=Math.Max(1280+load*560,Math.Min(6700,speed*ratio[gear]));
                rpm+=(clutch>0?.00039f:.00021f)*(desired-rpm);
                phase+=rpm*firing/(120f*Hz);
                if(phase>=1){phase-=1;Fire();}

                float vibration=crank[((int)(phase*2048))&1023];
                float pulse=exhaust[index];
                exhaust[index]=0;
                air*=.9964f;
                float hiss=Noise();
                flutter+=.00031f*(hiss-flutter);
                pulse+=hiss*air*.135f+vibration*(.54f+.45f*load)*(1-cut);
                // Suppress sub-audible DC from individual impulses.
                pressure+=.00325f*(pulse-pressure);
                float body=pulse-pressure;
                float wind=Math.Min(1,speed*speed/225)*(.52f+2.8f*flutter);
                float l=Wind(Noise(),ref leftLo,ref leftHi);
                float r=Wind(Noise(),ref rightLo,ref rightHi);
                gain=requested<0?Math.Max(0,gain-1f/2304):Math.Min(1,gain+1f/3456);
                // Soft saturation keeps each channel below 0.12 full scale.
                float a=body+wind*l,b=body+wind*r;
                samples[i]=.12f*gain*a/(1+Math.Abs(a));
                samples[i+1]=.12f*gain*b/(1+Math.Abs(b));
                index=(index+1)&Mask;
            }
        }
    }
}
