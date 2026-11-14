
# ---- elspi-hmi-enclosure-v2, group 0: new design, parameters, skeleton (shared inputs only) ----
DOC = "elspi-hmi-enclosure-v2"
PARAMS = [
    ("panelW", "236 mm", "panel outside, X (caliper)"),
    ("panelH", "144 mm", "panel outside, Y (caliper)"),
    ("spkTop", "16 mm", "speaker tops above the glass (scan)"),
    ("stackTop", "50.3 mm", "HAT capacitor top above the glass (scan); sets the box height"),
    ("clr", "0.4 mm", "gap between panel edge and tray wall, each side"),
    ("capClr", "2.5 mm", "box inner top above stackTop"),
    ("deckGap", "1.5 mm", "deck underside above spkTop"),
    ("wallT", "2.4 mm", "tray wall"),
    ("deckT", "2.4 mm", "tray deck"),
    ("boxWallT", "2.4 mm", "Pi box wall"),
    ("boxTopT", "4 mm", "Pi box top (VESA face)"),
    ("m3Clear", "3.4 mm", "M3 clearance hole"),
    ("m3Insert", "5.0 mm", "M3 heat-set insert hole: McMaster 94180A331"),
    ("m4Insert", "5.6 mm", "M4 heat-set insert hole (6 mm knurl, 5.4 mm pilot)"),
    ("vesaPitch", "100 mm", "VESA hole square; 75 is the other common size"),
    ("ventW", "2.5 mm", "vent slot width"),
    ("ventPitch", "6 mm", "vent slot spacing"),
    ("ribT", "2 mm", "under-deck rib thickness"),
    ("ribDepth", "4.3 mm", "rib depth below the deck"),
    ("cornerR", "4 mm", "outside vertical corner fillet"),
    ("edgeCh", "1 mm", "chamfer on the faces that print on the bed"),
]



def build():
    for i in range(app.documents.count):
        if doc_is(app.documents.item(i), DOC):
            raise RuntimeError("%s is already open" % DOC)
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        des = adsk.fusion.Design.cast(app.activeProduct)
        des.designType = adsk.fusion.DesignTypes.ParametricDesignType
        des.fusionUnitsManager.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
        ensure_params(des, PARAMS)
        root = des.rootComponent
        first = des.timeline.count
        sk = new_sketch(root, root.xYConstructionPlane, "layout")
        C = point(sk, 117.1, 70.95, names=("pcX", "pcY"))                       # measured panel center
        rect(sk, (117.1 - 118, 70.95 - 72), (117.1 + 118, 70.95 + 72), construction=True, center=C,
             size={"x": "panelW", "y": "panelH"})                                # measured panel outline
        box = rect(sk, (52, 0), (180, 114), construction=True, ref=C,            # Pi box placement (a decision)
                   names={"x": "boxW", "y": "boxH", "h": "boxDX", "v": "boxDY"})
        # shared by two parts: the four deck-to-box M3 screw points (box columns, tray holes)
        offset(sk, [box["lines"].item(i) for i in range(4)], (116, 57), 6.0, construction=True, name="screwInset")
        gate(des, doc.name, first, 1)
        doc.saveAs(DOC, app.data.activeProject.rootFolder, "skeleton-first enclosure (pocket-protector example)", "")
        log("saved %s in %s" % (DOC, app.data.activeProject.name))
    except Exception:
        doc.close(False)
        log("closed the unsaved new document")
        raise


def run(_context: str):
    main(build)
