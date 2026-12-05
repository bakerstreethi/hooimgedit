"""One self-contained HTML file: the browser editor with a layer document inside it.

Everything the editor does after the layers exist (retype text, drop photos, export PNG) runs in the page, so this
file can be shown inside an AI chat (artifact / MCP App iframe) with no local server and no model call."""
import json
from pathlib import Path

WEB = Path(__file__).parent/'web'

BRIDGE = r"""
// ---- open any poster: layer file, or the host (MCP Apps) hands the document over ----
function loadDocument(d){doc=d;selected=null;preview=false;zoom=Math.min(1,600/doc.width);$('#empty')?.remove();render();status('Ready · click a layer to edit','已就绪 · 点击图层编辑');}
{const label=$('#upload');label.accept='.json,application/json';const span=label.parentElement.querySelector('span');span.removeAttribute('data-i18n');span.textContent=language==='zh'?'＋ 打开图层文件 (.json)':'＋ Open layers file (.json)';
 label.onchange=async e=>{const f=e.target.files[0];if(!f)return;try{loadDocument(JSON.parse(await f.text()));}catch(err){status('Not a HooImgEdit layer file','不是 HooImgEdit 图层文件');}e.target.value='';};}
if(!doc){const m=document.createElement('div');m.id='empty';m.innerHTML=language==='zh'?'<h3>还没有打开海报</h3><p>在 AI 对话里让 Claude 分析你的海报并打开编辑器；或点左上角“打开图层文件”，选择工具生成的 .json。</p>':'<h3>No poster open yet</h3><p>Ask Claude to analyse your poster in the chat and open the editor, or use “Open layers file” and pick the .json the tool made.</p>';$('#workspace').prepend(m);}
if(window.parent!==window){
  const send=m=>window.parent.postMessage({jsonrpc:'2.0',...m},'*');
  window.addEventListener('message',ev=>{const m=ev.data;if(!m||m.jsonrpc!=='2.0')return;
    if(m.id===1&&m.result){send({method:'ui/notifications/initialized',params:{}});return;}
    if(m.method==='ui/notifications/tool-result'){const p=m.params||{},d=p._meta?.['hooimgedit/document']||p.structuredContent?.document;if(d)loadDocument(d);}
    if(m.method==='ping')send({id:m.id,result:{}});});
  send({id:1,method:'ui/initialize',params:{protocolVersion:'2026-01-26',appInfo:{name:'HooImgEdit',version:'0.1.0'},appCapabilities:{}}});
}
"""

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


def static_stage(doc):
    """The poster as plain HTML (original pixels, erase patches, typeable text boxes), so it shows and text can be
    retyped even when the host blocks page scripts. The script, when allowed, redraws the same thing with all features."""
    from html import escape
    W, H = doc['width'], doc['height']
    pct = lambda v, total: '%.4f%%' % (v/total*100)
    cq = lambda v: '%.4fcqw' % (v/W*100)
    out = ['<img alt="Original pixels" src="%s">' % escape(doc['source'], quote=True)]
    for l in doc['layers']:
        if l.get('type') == 'text' and l.get('patch') and l.get('changed'):
            out.append('<img style="inset:auto;left:%s;top:%s;width:%s;height:%s" src="%s">' % (
                pct(l.get('px', l['x']), W), pct(l.get('py', l['y']), H), pct(l.get('pw', l['w']), W), pct(l.get('ph', l['h']), H), escape(l['patch'], quote=True)))
    for l in doc['layers']:
        if l.get('type') != 'text' or not l.get('changed'):
            continue
        font = l.get('font') or 'Arial'
        style = ('left:%s;top:%s;width:%s;height:%s;transform:rotate(%sdeg);font-family:%s,sans-serif;font-size:%s;font-weight:%s;'
                 'line-height:%s;color:%s;letter-spacing:%s;text-align:%s;pointer-events:auto') % (
            pct(l['x'], W), pct(l['y'], H), pct(l['w'], W), pct(l['h'], H), l.get('rotation') or 0,
            json.dumps(font).replace('"', "'"), cq(l['fs']), l.get('weight') or 400, l.get('lineHeight') or 1.2,
            l.get('color') or '#000', cq(l.get('letterSpacing') or 0), l.get('align') or 'left')
        out.append('<div class="node" style="%s"><div class="words" contenteditable="true">%s</div></div>' % (escape(style, quote=True), escape(l.get('text', ''))))
    return ('<div id="stage" style="width:100%%;max-width:%dpx;aspect-ratio:%d/%d;container-type:inline-size">' % (W, W, H)) + ''.join(out) + '</div>'


def standalone_html(document=None):
    app = (WEB/'app.js').read_text()
    start = app.index('const api=async')
    end = app.index('\n', start)
    app = app[:start]+SHIM+app[end+1:]
    app = app.replace("if(query.get('id')){", "if(window.__HOO_DOC){", 1)
    app = app.replace("a.download='hooimgedit.png';a.click();", "a.download='hooimgedit.png';a.click();showExport(a.href);", 1)
    app = app.replace("localStorage.getItem('hooimgedit-language')||'en'",
                      "(()=>{try{return localStorage.getItem('hooimgedit-language')}catch(e){return null}})()||((navigator.language||'').startsWith('zh')?'zh':'en')", 1)
    app = app.replace("localStorage.setItem('hooimgedit-language',language);", "try{localStorage.setItem('hooimgedit-language',language)}catch(e){}", 1)
    html = (WEB/'index.html').read_text()
    body = html[:html.index('<script>')]
    css = (WEB/'style.css').read_text()
    app += BRIDGE
    body = body.replace('<link id="css" rel="stylesheet">', '<style>'+css+'#empty{margin:80px auto;max-width:420px;text-align:center;color:#5b6475;line-height:1.7}</style>')
    if document:
        body = body.replace('<div id="stage"></div>', static_stage(document), 1)
    data = json.dumps(document, ensure_ascii=False).replace('</', '<\\/') if document else 'null'
    return body+'<script>window.__HOO_DOC='+data+';</script><script type="module">'+app+'</script></body></html>'
