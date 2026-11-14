
DOC = "elspi-hmi-enclosure-v2"
def build():
    des = open_design(DOC)
    tl = des.timeline
    last = tl.item(tl.count - 1)
    if not (last.isGroup and last.name == GROUP):
        raise RuntimeError("last item is %r, not %r" % (last.name, GROUP))
    last.deleteMe(True)
    app.activeDocument.save("removed out-of-order group: " + GROUP)
    log("deleted", GROUP)
def run(_context: str):
    main(build)
