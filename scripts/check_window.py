"""Exercise a temporary design library with a simulated printer. Never submit a job."""
import tempfile
from pathlib import Path
from ptouch import studio
from ptouch.studio import Gtk, WebKit, GLib
studio.submit = lambda *_: (_ for _ in ()).throw(AssertionError("Printing disabled"))
studio.status = lambda: dict(width=9, media="Laminated", ink="Black", tape="Yellow", fg="#111111", bg="#ffdf30", power="AC power", error="")
studio.spool = lambda *, stdin: print("Mock batch bytes", len(stdin.read()), flush=True)
def capture(self, width, total, length, device, send_job, summary=""):
    print("Mock confirmation", width, total, summary, flush=True)
    assert total == 10 and width == 9 and "360 × 720" in summary
    send_job()
studio.Studio.confirm = capture
app = Gtk.Application(application_id="local.ptouch.EditorCheck")
tmp = tempfile.TemporaryDirectory()
screens = Path(tempfile.mkdtemp(prefix="ptouch-check-"))
print("Screenshots", screens, flush=True)
studio.DATA = Path(tmp.name)
steps = iter(["", "preset('asset')", "preset('code')", """preset('plain');$('tools').children[1].click()""",
              """$('undo').click();doc.name='My label';save();$('library').click()""",
              """$('close').click();changeLayout();refresh()""", """$('tools').children[2].click()""",
              "preset('asset');$('content').value='BBX-123';$('content').dispatchEvent(new Event('input'))",
              "preset('double')", "preset('plain');$('right').querySelector('[data-key=fit]').click()",
              "preset('asset');$('content').setSelectionRange(4,5);$('autoNumber').click()",
              "$('applyRange').click()", "$('lastPage').click()", "$('print').click()",
              "$('editRange').click();$('clearRange').click()",
              "preset('plain');doc.length=50;doc.layout='free';refresh()",
              """document.querySelector('[data-axis=x][data-position=center]').click();document.querySelector('[data-axis=y][data-position=start]').click()""",
              "active().value='BBX-10';active().size=15;refresh()",
              """document.querySelector('[data-axis=y][data-position=center]').click();document.querySelector('[data-axis=x][data-position=end]').click()""",
              "active().size=20;refresh()", "$('quality').click()" ])
def activate(app):
    app.ui = studio.Studio(app,dict(text="",width=None,length=0,copies=1))
    app.ui.view.get_settings().set_enable_write_console_messages_to_stdout(True)
    GLib.timeout_add(1500, next_step, 0)

def next_step(n):
    code = next(steps,None)
    if code is None:
        print('Saved designs', [d['name'] for d in studio.json.loads((studio.DATA/'library.json').read_text())['saved']])
        app.ui.window.close()
        return False
    v=app.ui.view
    v.evaluate_javascript(code+";true",-1,None,None,None, lambda view,r: view.evaluate_javascript_finish(r))
    GLib.timeout_add(360,check,n)
    return False

def check(n):
    v=app.ui.view
    def snapshot(view,res):
        texture=view.get_snapshot_finish(res)
        texture.save_to_png(str(screens / f"preview-{n}.png"))
        GLib.timeout_add(70,next_step,n+1)
    v.evaluate_javascript("JSON.stringify([device?.width,page,result?.w,$('qualityInfo').textContent,$('print').textContent,$('numberDialog').open,doc.layout,doc.items.map(i=>[i.kind,i.value]),result?.error,$('print').disabled])",-1,None,None,None, lambda view,r: print(n,view.evaluate_javascript_finish(r).to_string(),flush=True))
    v.get_snapshot(WebKit.SnapshotRegion.VISIBLE,WebKit.SnapshotOptions(0),None,snapshot)
    return False

app.connect('activate',activate)
GLib.timeout_add_seconds(18,app.quit)
app.run([])
