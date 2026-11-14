
DOC = "elspi-hmi-enclosure-v2"
def build():
    des = open_design(DOC)
    for c in des.allComponents:
        for s in c.sketches:
            s.isVisible = False
    vp = app.activeViewport
    cam = vp.camera
    cam.viewOrientation = adsk.core.ViewOrientations.IsoTopRightViewOrientation
    cam.isFitView = True
    vp.camera = cam
    vp.fit()
    app.activeDocument.save("sketches hidden")
    log("sketches hidden, view fit, saved")
def run(_context: str):
    main(build)
