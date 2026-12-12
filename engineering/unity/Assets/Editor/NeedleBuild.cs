using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
public static class NeedleBuild {
 public static void BuildWindows(){
   string key="-needleOutput=";
   string option=System.Environment.GetCommandLineArgs().FirstOrDefault(q=>q.StartsWith(key,StringComparison.Ordinal));
   string file=Path.GetFullPath(option==null?"../plugin/runtime/player/NeedleMini.exe":option.Substring(key.Length));
   Directory.CreateDirectory(Path.GetDirectoryName(file));
   var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
   if(!EditorSceneManager.SaveScene(scene,"Assets/Field.unity"))throw new Exception("Scene creation failed");
   PlayerSettings.companyName="Needle Studio";
   PlayerSettings.productName="NeedleMini";
   PlayerSettings.bundleVersion="3.0.0";
   PlayerSettings.runInBackground=true;
   PlayerSettings.fullScreenMode=FullScreenMode.Windowed;
   PlayerSettings.defaultScreenWidth=640;PlayerSettings.defaultScreenHeight=360;
   PlayerSettings.SetScriptingBackend(NamedBuildTarget.Standalone,ScriptingImplementation.Mono2x);
   PlayerSettings.SetManagedStrippingLevel(NamedBuildTarget.Standalone,ManagedStrippingLevel.Disabled);
   PlayerSettings.SetApiCompatibilityLevel(NamedBuildTarget.Standalone,ApiCompatibilityLevel.NET_Unity_4_8);
   EditorUserBuildSettings.development=false;
   AssetDatabase.SaveAssets();
   var opt=new BuildPlayerOptions{
    scenes=new[]{"Assets/Field.unity"},locationPathName=file,target=BuildTarget.StandaloneWindows64,
    options=BuildOptions.StrictMode|BuildOptions.CompressWithLz4HC};
   var report=BuildPipeline.BuildPlayer(opt);
   Debug.Log("NEEDLE BUILD "+report.summary.result+" bytes="+report.summary.totalSize+
    " errors="+report.summary.totalErrors+" warnings="+report.summary.totalWarnings);
   if(report.summary.result!=BuildResult.Succeeded)throw new Exception("Could not build Windows Player");
 }
}
