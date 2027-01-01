"""On Windows, set NEEDLE_PLUGIN to the unpacked plugin to test its packaged Godot runtime."""
import math
import sys
from pathlib import Path
from world import Client, plugin, preset, scene, ports

sys.path[:0]=[str(Path(__file__).resolve().parents[2]/'tests'),str(plugin/'tests')]
from verify_keil import make_picker


def check():
    app=make_picker(plugin)
    try:
        app.project=plugin/'sdk/keil-demo/NeedleCar.uvproj'
        picked=app._choose_keil()
        assert len(picked['targets'])==6
        with Client(app.home) as client:
            for index,target in enumerate(picked['targets']):
                result=app._build_keil(dict(token=picked['token'],index=index))
                assert result['controller']['keil']['cpu']==target['cpu']
                for camera in ('ANALOG_VIDEO','CCD_LINE'):
                    cfg=scene(preset(camera,'external'),[],origin=(.4,1.5,0))
                    first=client.load(cfg,True,id='local-native')
                    end=client.ticks(100)
                    cmd=end['drive']
                    print(target['cpu'],target['compiler'],camera,cmd,'x',end['car']['x'],flush=True)
                    assert first['tick']==0 and end['tick']==100
                    assert end['car']['x']>.46 and end['car']['speed']>0
                    assert (1200+index*50)*.0008-1e-6 <= cmd['speed'] <= (1456+index*50)*.0008
                    assert .1<=cmd['fan']<=.1255 and math.isfinite(cmd['steer'])
                    assert ports(end)['eye']['valid']
                    client.load(preset('CCD_LINE','manual',slow=True))
    finally:
        app.dispose()


if __name__=='__main__':
    check()
