"""One self-contained HTML file: the browser editor with a layer document inside it.

Everything the editor does after the layers exist (retype text, drop photos, export PNG) runs in the page, so this
file can be shown inside an AI chat (artifact / MCP App iframe) with no local server and no model call."""
import json
from pathlib import Path

WEB = Path(__file__).parent/'web'

SHIM = r"""const api=async(path,body)=>{
  if(path.startsWith('document'))return structuredClone(window.__HOO_DOC);
  if(path==='save')return {revision:(body.revision||1)+1,updatedAt:Date.now()/1000};
  if(path==='png')return {saved:true};
  throw Error('Opening a new poster needs the HooImgEdit tool; this page edits the poster it was made for.');};
function showExport(href){const o=document.createElement('div');o.style.cssText='position:fixed;inset:0;background:#000b;z-index:9;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:16px';
  const i=document.createElement('img');i.src=href;i.style.cssText='max-width:92vw;max-height:76vh;border-radius:8px;background:#fff';
  const p=document.createElement('p');p.style.cssText='color:#fff;margin:0;text-align:center';p.textContent=(language==='zh'?'长按或右键图片即可保存；如果浏览器已开始下载，也可直接关闭。':'Long-press or right-click the image to save it. If a download started, just close this.');
  const b=document.createElement('button');b.textContent=language==='zh'?'关闭':'Close';b.style.cssText='padding:8px 20px;border-radius:8px;border:0;font-size:15px';b.onclick=()=>o.remove();o.append(i,p,b);document.body.append(o);}
"""


def standalone_html(document):
    app = (WEB/'app.js').read_text()
    start = app.index('const api=async')
    end = app.index('\n', start)
    app = app[:start]+SHIM+app[end+1:]
    app = app.replace("if(query.get('id')){", "if(true){", 1)
    app = app.replace("a.download='hooimgedit.png';a.click();", "a.download='hooimgedit.png';a.click();showExport(a.href);", 1)
    app = app.replace("localStorage.getItem('hooimgedit-language')||'en'",
                      "(()=>{try{return localStorage.getItem('hooimgedit-language')}catch(e){return null}})()||((navigator.language||'').startsWith('zh')?'zh':'en')", 1)
    app = app.replace("localStorage.setItem('hooimgedit-language',language);", "try{localStorage.setItem('hooimgedit-language',language)}catch(e){}", 1)
    html = (WEB/'index.html').read_text()
    body = html[:html.index('<script>')]
    css = (WEB/'style.css').read_text()
    body = body.replace('<link id="css" rel="stylesheet">', '<style>'+css+'.upload:has(#upload){display:none}</style>')
    data = json.dumps(document, ensure_ascii=False).replace('</', '<\\/')
    return body+'<script>window.__HOO_DOC='+data+';</script><script type="module">'+app+'</script></body></html>'
