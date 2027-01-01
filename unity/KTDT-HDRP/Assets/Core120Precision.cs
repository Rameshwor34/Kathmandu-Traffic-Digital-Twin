using UnityEngine;

public sealed partial class Core120World
{
    int stopTrial,trialScore;
    float stopAt,dwell;
    void ToggleTrial()
    {
        if(stopTrial!=0){stopTrial=0;return;}
        if(itinerary.Length-Travelled<305){Notify("Restart or choose a route with 305 m left");return;}
        cruise=false;stopTrial=1;stopAt=Travelled+100;trialScore=0;dwell=0;
    }
    string TrialLabel()=>$"Stop {stopTrial}/3   ·   {stopAt-Travelled:F1} m   ·   Hold Space   ·   {trialScore} pts";
    void AdvanceTrial(float dt,bool brake)
    {
        float error=Mathf.Abs(Travelled-stopAt);
        dwell=brake&&Pace<.1f&&error<=3?dwell+dt:0;
        if(dwell<1&&Travelled<=stopAt+3)return;
        if(dwell>=1)trialScore+=Mathf.RoundToInt(100*(1-error/3));
        dwell=0;stopAt+=100;
        if(++stopTrial<=3)return;
        stopTrial=0;Notify($"Precision ride   {trialScore} / 300");
    }
#if UNITY_EDITOR
    public void CheckTrial()
    {
        float saved=Travelled,speed=Pace;bool auto=cruise;
        Travelled=0;Pace=0;stopTrial=1;stopAt=100;trialScore=0;dwell=0;
        Travelled=100;AdvanceTrial(.6f,true);AdvanceTrial(.6f,false);
        if(stopTrial!=1)throw new System.InvalidOperationException("Unheld stop");
        AdvanceTrial(.5f,true);AdvanceTrial(.5f,true);
        Travelled=204;AdvanceTrial(.1f,false);
        Travelled=298.5f;AdvanceTrial(1,true);
        if(stopTrial!=0||trialScore!=150)throw new System.InvalidOperationException("Stop scoring");
        Travelled=saved;Pace=speed;cruise=auto;
        Debug.Log("KTDT precision ride passed");
    }
#endif
}
