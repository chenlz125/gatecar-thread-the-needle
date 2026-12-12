#if UNITY_6000_0_OR_NEWER
using UnityEngine;
namespace Needle {
public sealed class Touch:MonoBehaviour {
 public int bits;
 void OnCollisionEnter(Collision c){bits|=c.gameObject.layer==8?2:1;}
 void OnCollisionStay(Collision c){bits|=c.gameObject.layer==8?2:1;}
}
}
#endif
