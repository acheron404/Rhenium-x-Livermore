"""LiverMore Windows host (WebView2)."""
import os,winreg,webview,json,shutil,tempfile,uuid
from pathlib import Path
from core import runtime
BASE=Path(__file__).resolve().parent/'dist'
class Bridge:
    def openBot(self):
        import webbrowser
        return webbrowser.open('https://t.me/livermoretool_bot?start=livermore')
    def call(self,data):return runtime.request(data)
    def pick(self,multiple):
        selected=win.create_file_dialog(webview.FileDialog.OPEN,allow_multiple=multiple) or []
        names=[]
        for path in selected:
            name=uuid.uuid4().hex[:12]+'_'+runtime.clean(Path(path).name)
            shutil.copyfile(path,Path(tmp)/'in'/name)
            names.append(name)
        return names
    def save(self,name):
        source=Path(tmp)/'out'/runtime.clean(name)
        dest=win.create_file_dialog(webview.FileDialog.SAVE,save_filename=name)
        if dest:shutil.copyfile(source,dest if isinstance(dest,str) else dest[0])
        return bool(dest)
if __name__=='__main__':
    runtime.BASE=(BASE/'license-api.txt').read_text(encoding='ascii').strip()
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Microsoft\Cryptography',0,winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as key:
        dev=runtime.sha('studio:'+winreg.QueryValueEx(key,'MachineGuid')[0])
    home=Path(os.environ['LOCALAPPDATA'])/'LiverMore'
    home.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        runtime.init('livermore',dev,(BASE/'key.txt').read_text().strip(),home,tmp)
        win=webview.create_window('LiverMore',str(BASE/'desktop.html'),js_api=Bridge(),width=1180,height=780,min_size=(660,520),background_color='#101522')
        webview.start(gui='edgechromium',private_mode=True)
