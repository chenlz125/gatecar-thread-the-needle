using Godot;
using System;
using System.Threading;
using System.Runtime.ExceptionServices;

namespace Needle;

// One outstanding request. The control worker blocks here while Godot alone advances
// its Jolt space on the main thread. A paused IPC session never advances the space.
internal sealed class PhysicsClock {
    public const int TicksPerSample = 5;
    public const int PhysicsHz = TicksPerSample * 200;
    readonly AutoResetEvent submitted = new(false), finished = new(false);
    Action begin, beforeStep, afterStep, end;
    int remaining;
    bool stepping;
    ExceptionDispatchInfo failure;
    volatile bool cancelled;
    public void Dispatch(Action first, Action before = null, Action after = null, Action last = null) {
        if (cancelled) throw new OperationCanceledException("Godot stopped");
        begin = first; beforeStep = before; afterStep = after; end = last;
        failure = null;
        submitted.Set();
        if (!finished.WaitOne(15000)) throw new TimeoutException("Godot did not service a physics request");
        if (cancelled) throw new OperationCanceledException("Godot stopped");
        failure?.Throw();
    }
    void Complete() {
        stepping = false;
        try { end?.Invoke(); }
        catch (Exception e) { failure ??= ExceptionDispatchInfo.Capture(e); }
        begin = beforeStep = afterStep = end = null;
        finished.Set();
    }
    public void Tick() {
        try {
            if (stepping) {
                // This callback follows exactly one engine step, including contact resolution.
                afterStep();
                if (--remaining > 0) { beforeStep(); return; }
                Complete();
            }
            if (!submitted.WaitOne(3)) return;
            begin();
            if (beforeStep == null) { Complete(); return; }
            remaining = TicksPerSample;
            stepping = true;
            beforeStep();
        } catch (Exception e) {
            failure = ExceptionDispatchInfo.Capture(e);
            Complete();
        }
    }
    public void Cancel() { cancelled = true; finished.Set(); }
}

public partial class Player : Node {
    readonly PhysicsClock clock = new();
    Channel channel;
    Thread worker;
    volatile bool done;
    string error;
    public override void _Ready() {
        try {
            if (!OS.HasFeature("windows") || IntPtr.Size != 8)
                throw new PlatformNotSupportedException("The Needle worker requires Windows x64");
            if (Engine.PhysicsTicksPerSecond != PhysicsClock.PhysicsHz)
                throw new InvalidOperationException("Physics clock mismatch");
            if (ProjectSettings.GetSetting("physics/3d/physics_engine").AsString() != "Jolt Physics")
                throw new InvalidOperationException("The Jolt Physics backend is required");
            string name = "Godot " + Engine.GetVersionInfo()["string"].AsString() + " / Jolt 3D";
            channel = Channel.Start(() => new GodotWorld(clock, name), OS.GetCmdlineUserArgs());
            GD.Print(name, " | 1000 Hz physics | 200 Hz acquisition | named pipe");
            worker = new Thread(Pump) { IsBackground = true, Name = "Needle control" };
            worker.Start();
        } catch (Exception e) { GD.PushError(e.ToString()); GetTree().Quit(2); }
    }
    void Pump() {
        try {
            while (channel.Update()) Thread.Sleep(1);
            error = channel.error;
        } catch (Exception e) { error = e.ToString(); }
        finally {
            try { channel.Dispose(); } catch (Exception e) { error ??= e.ToString(); }
            done = true;
        }
    }
    public override void _PhysicsProcess(double delta) {
        if (done) {
            if (!string.IsNullOrEmpty(error)) GD.PushError(error);
            GetTree().Quit(string.IsNullOrEmpty(error) ? 0 : 3);
            return;
        }
        clock.Tick();
    }
    public override void _ExitTree() {
        clock.Cancel();
        worker?.Join(350);
    }
}
