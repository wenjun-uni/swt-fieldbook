"""Optional local print from our own CSP-restricted, generated HTML."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import shutil
import subprocess


def browser():
    for name in ('google-chrome','google-chrome-stable','chromium','chromium-browser','msedge'):
        exe=shutil.which(name)
        if exe and Path(exe).is_absolute():
            return exe
    apps=['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
          '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
          '/Applications/Chromium.app/Contents/MacOS/Chromium']
    for var in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA'):
        if os.environ.get(var):
            apps.extend(str(Path(os.environ[var])/path) for path in
                        ['Google/Chrome/Application/chrome.exe','Microsoft/Edge/Application/msedge.exe'])
    return next((p for p in apps if Path(p).is_file()),None)


def export(html, directory):
    exe=browser()
    if not exe:
        return dict(ok=False,reason='没有检测到本机 Chrome、Chromium 或 Edge，可打开 HTML 打印。')
    try:
        with TemporaryDirectory(prefix='swt-print-') as tmp:
            base=Path(tmp).resolve()
            page=base/'view.html'
            page.write_text(html,encoding='utf8')
            pdf=base/'view.pdf'
            command=[exe,'--headless','--disable-background-networking','--disable-sync',
                     '--disable-extensions','--no-first-run','--disable-component-update',
                     '--no-default-browser-check','--no-pdf-header-footer','--no-proxy-server',
                     '--host-resolver-rules=MAP * ~NOTFOUND','--user-data-dir='+str(base/'profile'),
                     '--print-to-pdf='+str(pdf),page.as_uri()]
            subprocess.run(command,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL,timeout=48,check=True)
            data=pdf.read_bytes()
            if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-128:] or len(data)<6000:
                raise ValueError('Invalid PDF')
            with (directory/'report.pdf').open('xb') as dest:
                dest.write(data)
    except (OSError,subprocess.SubprocessError,ValueError):
        return dict(ok=False,reason='本机打印未完成或目标已存在，已保留 HTML，可从浏览器打印。')
    return dict(ok=True,file='report.pdf')
