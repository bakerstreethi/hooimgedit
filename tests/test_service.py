"""Persistence and protocol checks; drawing fixtures are not OCR evidence."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from hooimgedit import service

class Persistence(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.previous=service.DATA
        service.DATA=Path(self.tmp.name)
    def tearDown(self):
        service.DATA=self.previous
        self.tmp.cleanup()
    def test_revision_and_source_immutability(self):
        identifier='a'*24
        original={'id':identifier,'revision':1,'source':'immutable','layers':[],'originalPalette':['#123456']}
        service.write_json(service.doc_path(identifier),original)
        proposed={**original,'source':'changed'}
        result=service.save_doc(proposed)
        self.assertEqual(result['source'],'immutable')
        self.assertEqual(service.read_doc(identifier)['revision'],2)
        with self.assertRaisesRegex(ValueError,'changed elsewhere'):
            service.save_doc(original)
    def test_path_restriction(self):
        with self.assertRaises(ValueError):service.read_doc('../../etc/passwd')
    def test_compact_metadata_has_no_image_bytes(self):
        doc={'id':'a'*24,'layers':[{'id':'t0','text':'Hello','patch':'PRIVATE_PIXELS'}],'source':'PRIVATE_PIXELS','imageFrames':[]}
        self.assertNotIn('PRIVATE_PIXELS',json.dumps(service.summary(doc)))

class Protocol(unittest.TestCase):
    def test_initialize_and_tools(self):
        with tempfile.TemporaryDirectory() as data:
            messages=[{'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-11-25'}},{'jsonrpc':'2.0','method':'notifications/initialized'}, {'jsonrpc':'2.0','id':2,'method':'tools/list'}]
            result=subprocess.run([sys.executable,'-m','hooimgedit.service','mcp'],input='\n'.join(map(json.dumps,messages))+'\n',text=True,capture_output=True,env={**os.environ,'HOOIMGEDIT_DATA':data},timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            outputs=[json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual(outputs[0]['result']['protocolVersion'],'2025-11-25')
            self.assertEqual(len(outputs[1]['result']['tools']),6)

    def test_real_tools_read_update_and_reject_stale_export(self):
        with tempfile.TemporaryDirectory() as data:
            identifier='b'*24
            document={'id':identifier,'revision':1,'source':'preserved','updatedAt':1,'layers':[{'id':'t0','type':'text','text':'Original','x':1,'y':1,'w':100,'h':30,'fs':20,'weight':400,'color':'#111111'}],'imageFrames':[]}
            Path(data,identifier+'.json').write_text(json.dumps(document))
            calls=[('read_document',{'id':identifier}),('update_text',{'id':identifier,'layerId':'t0','patch':{'text':'Updated','color':'#b74b2a'}}),('open_editor',{'id':identifier}),('export_png',{'id':identifier})]
            messages=[{'jsonrpc':'2.0','id':i+1,'method':'tools/call','params':{'name':name,'arguments':args}} for i,(name,args) in enumerate(calls)]
            result=subprocess.run([sys.executable,'-m','hooimgedit.service','mcp'],input='\n'.join(map(json.dumps,messages))+'\n',text=True,capture_output=True,env={**os.environ,'HOOIMGEDIT_DATA':data},timeout=10)
            outputs=[json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual(json.loads(outputs[1]['result']['content'][0]['text'])['layers'][0]['text'],'Updated')
            self.assertIn('127.0.0.1',outputs[2]['result']['content'][0]['text'])
            self.assertIn('save/export',outputs[3]['error']['message'])
            persisted=json.loads(Path(data,identifier+'.json').read_text())
            self.assertEqual(persisted['source'],'preserved')
            self.assertEqual(persisted['revision'],2)

if __name__=='__main__':unittest.main()
