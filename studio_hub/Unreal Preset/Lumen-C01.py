"""Studio Hub | C01 Lumen. Apply the camera grade only, without changing a sequence or saving a level."""
from pathlib import Path
import json
import unreal as u

def grade(pp):
    values=json.loads(Path(__file__).with_name("Lumen-C01.json").read_text(encoding="utf8"))["camera_overrides"]
    for name in ("color_gain","color_gain_highlights","color_gamma_shadows"):
        pp.set_editor_property("override_"+name,False)
    for name,val in values.items():
        if isinstance(val,dict):
            val=u.Vector4(*[val[k] for k in "xyzw"])
        elif name=="dynamic_global_illumination_method":
            val=u.DynamicGlobalIlluminationMethod.LUMEN
        elif name=="reflection_method":
            val=u.ReflectionMethod.LUMEN
        pp.set_editor_property("override_"+name,True)
        pp.set_editor_property(name,val)
    return pp

def apply():
    actors=u.get_editor_subsystem(u.EditorActorSubsystem).get_selected_level_actors()
    if len(actors)!=1 or not isinstance(actors[0],u.CineCameraActor):
        raise RuntimeError("Select one Cine Camera Actor in the level.")
    if u.get_editor_subsystem(u.MoviePipelineQueueSubsystem).is_rendering():
        raise RuntimeError("Wait until Movie Render Queue is idle.")
    c=actors[0].get_cine_camera_component()
    with u.ScopedEditorTransaction("Studio Hub - Lumen C01"):
        c.modify()
        c.set_editor_property("post_process_settings",grade(c.get_editor_property("post_process_settings")))
    u.log("Studio Hub: Lumen C01 camera grade applied. Level not saved.")
if __name__=="__main__":
    apply()
