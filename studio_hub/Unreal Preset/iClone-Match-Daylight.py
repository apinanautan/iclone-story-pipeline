import unreal as u
DAYLIGHT={
 'auto_exposure_bias':-0.54,
 'color_gain':(1.04,.975,.89,1.0),
 'color_gain_highlights':(1.,1.,1.045,.81),
 'color_gamma':(1.012,.994,.985,1.0),
 'color_gamma_shadows':(1.,1.,1.,1.09),
 'color_contrast':(1.,1.,1.,1.022),
 'color_saturation':(1.01,.96,.99,.976),
 'bloom_intensity':.025,
 'film_slope':.828,
 'vignette_intensity':.14,
}
def apply_daylight(camera):
    with u.ScopedEditorTransaction('iClone Match - Wen outdoor daylight'):
        camera.modify()
        pp=camera.get_editor_property('post_process_settings')
        for name,value in DAYLIGHT.items():
            pp.set_editor_property('override_'+name,True)
            pp.set_editor_property(name,u.Vector4(*value) if isinstance(value,tuple) else value)
        camera.set_editor_property('post_process_settings',pp)
        assert all(camera.get_editor_property('post_process_settings').get_editor_property('override_'+k) for k in DAYLIGHT)
if __name__=='__main__':
    actors=u.get_editor_subsystem(u.EditorActorSubsystem).get_selected_level_actors()
    cameras=[a.get_cine_camera_component() for a in actors if isinstance(a,u.CineCameraActor)]
    if not cameras:raise RuntimeError('Select a Cine Camera Actor in the level before applying the daylight look.')
    for camera in cameras:apply_daylight(camera)

