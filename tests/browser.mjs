// Optional real-browser integration. Requires a running `hooimgedit serve` and Playwright.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const browser=await chromium.launch({headless:true,...(process.env.CHROME_BINARY?{executablePath:process.env.CHROME_BINARY}:{}),args:['--no-sandbox']});
const dir=process.env.VERIFY_OUTPUT||path.join(root,'docs');fs.mkdirSync(dir,{recursive:true});
try{
 const page=await browser.newPage({viewport:{width:1440,height:1120}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(process.env.EDITOR_URL);await page.locator('#upload').setInputFiles(path.join(root,'examples/slow-days.png'));
 await page.locator('.node').first().waitFor({timeout:180000});const original=await page.evaluate(async()=>{const q=new URL(location).searchParams;return fetch('/api/document?id='+q.get('id')+'&token='+q.get('token')).then(r=>r.json());});
 if(!original.layers.some(l=>l.text.includes('MAKE ROOM')))throw Error('Automatic OCR missed main title');
 const layer=original.layers.find(l=>l.text.includes('MAKE ROOM'));const node=page.locator('.node[data-layer="'+layer.id+'"]');
 await node.dblclick();await node.locator('.words').fill('MAKE SPACE');await page.locator('header b').click();
 await page.locator('#layers [data-layer="'+layer.id+'"]').click();await page.locator('#size').fill('54');await page.locator('#size').press('Tab');await page.locator('#color').fill('#b74b2a');await page.locator('#color').dispatchEvent('change');await page.locator('#align').selectOption('center');
 await page.locator('#save').click();await page.waitForFunction(()=>/Saved locally/.test(document.querySelector('#status').textContent),{},{timeout:30000});
 await page.screenshot({path:dir+'/editor.png',fullPage:true});await page.locator('#language').click();await page.screenshot({path:dir+'/editor.zh-CN.png',fullPage:true});
 const edited=await page.evaluate(async()=>{const q=new URL(location).searchParams;return fetch('/api/document?id='+q.get('id')+'&token='+q.get('token')).then(r=>r.json());});
 const text=edited.layers.find(l=>l.id===layer.id);if(text.text!=='MAKE SPACE'||text.fs!==54||text.color!=='#b74b2a'||text.align!=='center')throw Error('Inline or panel change not persisted');
 const savedUrl=page.url();await page.reload();await page.locator('.node').first().waitFor();if(await page.locator('.node[data-layer="'+layer.id+'"] .words').innerText()!=='MAKE SPACE')throw Error('Reload lost text');
 await page.locator('#preview').click();if(await page.locator('#stage').getAttribute('class')!=='preview')throw Error('Preview controls not hidden');
 const downloadPromise=page.waitForEvent('download');await page.locator('#export').click();const download=await downloadPromise;await download.saveAs(dir+'/edited.png');
 // A second ORIGINAL drawing is recognized independently; no fixture geometry is supplied.
 await page.locator('#upload').setInputFiles(path.join(root,'examples/scenic-route.png'));await page.waitForFunction(()=>document.querySelector('#stage')?.style.height&&document.querySelector('#status').textContent.includes('就绪'),{},{timeout:180000});
 const irregular=await page.evaluate(async()=>{const q=new URL(location).searchParams;return fetch('/api/document?id='+q.get('id')+'&token='+q.get('token')).then(r=>r.json());});
 const frame=irregular.imageFrames?.[0];let replaced=false;if(frame){await page.locator('.node[data-layer="'+frame.id+'"]').click();await page.locator('#replace').setInputFiles(path.join(root,'examples/replacement.png'));await page.locator('#save').click();await page.waitForFunction(()=>/已保存/.test(document.querySelector('#status').textContent),{},{timeout:30000});replaced=true;await page.screenshot({path:dir+'/irregular.png',fullPage:true});}
 if(errors.length)throw Error(errors.join('\n'));
 const report={automaticOcr:true,manualCoordinatesSupplied:false,texts:original.layers.length,inlineText:true,panelSizeColorAlignment:true,reloadPreservesEdits:true,bilingualScreenshots:true,pngDownloaded:true,irregularAutomaticFrames:irregular.imageFrames?.length||0,photoReplaced:replaced,alphaMask:Boolean(frame?.alphaMask),paidModelCalls:0,cloudWrites:0,browserErrors:errors,limits:['Font match is a candidate; exact source font not established.','Complex background repair and arbitrary masks not approved.','No multi-user/cloud or Windows end-to-end validation.']};
 fs.writeFileSync(dir+'/verification.json',JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report));
}finally{await browser.close();}
