#if UNITY_6000_0_OR_NEWER
using System;
using UnityEngine;
namespace Needle {
public sealed class Player:MonoBehaviour {
 Channel channel;
 bool done;
 [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
 static void Bootstrap(){
   if(Application.isEditor)return;
   GameObject instance=new GameObject("Needle Studio");
   DontDestroyOnLoad(instance);instance.AddComponent<Player>();
 }
 void Awake(){
   try{
    Application.runInBackground=true;QualitySettings.vSyncCount=0;Application.targetFrameRate=-1;
    channel=Channel.Start(()=>new UnityWorld());
    Debug.Log("Needle Studio / "+Application.unityVersion+" / 200 Hz / local pipe ready");
   }catch(Exception e){Debug.LogError(e);done=true;Application.Quit(2);}
 }
 void Update(){
   if(done)return;
   try{
    if(!channel.Update()){
     done=true;
     if(!String.IsNullOrEmpty(channel.error))Debug.LogWarning(channel.error);
     Application.Quit();return;
    }
    System.Threading.Thread.Sleep(1);
   }catch(Exception e){Debug.LogError(e);done=true;Application.Quit(3);}
 }
 void OnApplicationQuit(){if(channel!=null)channel.Dispose();}
}
}
#endif
