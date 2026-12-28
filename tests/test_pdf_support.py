"""Real Poppler/MCP/attachment checks using synthetic PDFs, never private documents."""
import base64
import json
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
MCP = Path.home() / 'opencode/.opencode/mcp/pdf-vision.py'


def make_pdf(destination, pages=1):
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'']
    kids = []
    for index in range(pages):
        page = len(objects) + 1
        kids.append(f'{page} 0 R')
        objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 240] /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> /Contents {page+1} 0 R >>'.encode())
        content = f'BT /F1 16 Tf 20 205 Td (PDF_TEST_72841 PAGE {index+1}) Tj ET\n0 0 1 rg 50 50 100 100 re f\n'.encode()
        objects.append(f'<< /Length {len(content)} >>\nstream\n'.encode() + content + b'endstream')
    objects[1] = f'<< /Type /Pages /Kids [{" ".join(kids)}] /Count {pages} >>'.encode()
    out = b'%PDF-1.4\n'
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f'{index} 0 obj\n'.encode() + obj + b'\nendobj\n'
    xref = len(out)
    out += f'xref\n0 {len(objects)+1}\n0000000000 65535 f \n'.encode()
    out += ''.join(f'{offset:010d} 00000 n \n' for offset in offsets).encode()
    out += f'trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    destination.write_bytes(out)
    return destination


@pytest.fixture
def pdf(tmp_path):
    if not all(shutil.which(c) for c in ['pdfinfo', 'pdftotext', 'pdftoppm']):
        pytest.skip('Poppler utilities unavailable')
    return make_pdf(tmp_path / 'synthetic.pdf', pages=5)


def test_pdf_mcp_stdio_and_tools(pdf):
    if not MCP.exists(): pytest.skip('Local PDF MCP server is not installed')
    messages = [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2024-11-05', 'capabilities': {}, 'clientInfo': {'name': 'test', 'version': '1'}}},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
    ]
    for identifier, name in enumerate(['pdf_info', 'pdf_read_text', 'pdf_render_pages'], 3):
        messages.append({'jsonrpc': '2.0', 'id': identifier, 'method': 'tools/call', 'params': {'name': name, 'arguments': {'path': str(pdf), 'pages': '2', 'max_pages': 1}}})
    result = subprocess.run(['/usr/bin/python3', str(MCP)], input=''.join(json.dumps(m)+'\n' for m in messages), capture_output=True, text=True, check=True, timeout=30)
    responses = {r['id']: r['result'] for r in map(json.loads, result.stdout.splitlines())}
    assert len(responses[2]['tools']) == 3
    assert json.loads(responses[3]['content'][0]['text'])['pages'] == 5
    assert responses[4]['isError'] is False
    assert 'PAGE 2' in responses[4]['content'][1]['text']
    assert 'PAGE 1' not in responses[4]['content'][1]['text']
    assert base64.b64decode(responses[5]['content'][1]['data']).startswith(b'\x89PNG')


@pytest.mark.parametrize('model', ['qwen38-flash-next-125b-a6b-vllm-salient', 'muse-glimmer15-30b-vllm-diffbot', 'qwen4-35b-a3b-ultra'])
def test_browser_pdf_becomes_saved_text_and_bounded_page_images(pdf, tmp_path, model):
    if not shutil.which('node'): pytest.skip('Node unavailable')
    script = '''
import plugin from PROCESS_PLUGIN;
const output = {parts:[{id:'prt_test',sessionID:'ses_test',messageID:'msg_test',type:'file',mime:'application/pdf',filename:'../../remote.pdf',url:'data:application/pdf;base64,'+process.argv[1]}]};
const hooks = await plugin();
await hooks['chat.message']({model:{modelID:process.argv[2]}},output);
console.log(JSON.stringify(output));
'''.replace('PROCESS_PLUGIN', json.dumps((ROOT / 'scripts/pdf-attachments.mjs').as_uri()))
    import os
    result = subprocess.run(['node', '--input-type=module', '-e', script, base64.b64encode(pdf.read_bytes()).decode(), model], env=dict(os.environ, XDG_DATA_HOME=str(tmp_path / 'data')), capture_output=True, text=True, check=True, timeout=30)
    parts = json.loads(result.stdout)['parts']
    assert 'PDF_TEST_72841' in parts[0]['text']
    assert 'Total pages: 5' in parts[0]['text']
    assert len(parts) == 5  # Text + first four page images; full PDF remains available to MCP.
    assert all(p['mime'] == 'image/png' for p in parts[1:])
    saved = list((tmp_path / 'data/opencode/pdf-attachments').glob('*.pdf'))
    assert len(saved) == 1 and saved[0].read_bytes() == pdf.read_bytes()
    assert saved[0].stat().st_mode & 0o777 == 0o600
