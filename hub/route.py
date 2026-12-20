"""Patch only the selected TLS virtual server. Refuse ambiguous configurations."""
import re,sys
from pathlib import Path
def insert(src):
    clean=re.sub(r"""#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\$\{[^}]+\}""",lambda m:' '*len(m[0]),src)
    def blocks(name):
        for item in re.finditer(r'(?m)^\s*'+name+r'\s*\{',clean):
            pos=item.end()
            level=1
            for mark in re.finditer('[{}]',clean[pos:]):
                level+=1 if mark[0]=='{' else -1
                if level==0:
                    yield pos,pos+mark.start()
                    break
    http=list(blocks('http'))
    tls=[]
    for a,b in blocks('server'):
        if re.search(r'\blisten\s+[^;]*\b443\b[^;]*\bssl\b',clean[a:b]):tls.append((a,b))
    selected=[p for p in tls if '158.180.41.136' in src[p[0]:p[1]] or '/opt/pulse/static' in src[p[0]:p[1]]]
    if len(http)!=1 or len(selected)!=1:raise RuntimeError('Нужен один TLS server форума с server_name 158.180.41.136 или root /opt/pulse/static в nginx.conf')
    start,end=selected[0]
    if '# license-hub:start' in src[start:end]:
        if 'proxy_pass http://127.0.0.1:8090;' not in src[start:end]:raise RuntimeError('Изменён блок License Hub')
        return src
    if re.search(r'\blocation\s+[^;{]*license-api',clean) or 'lic_hub_v1' in clean:raise RuntimeError('Префикс уже занят')
    loc="""
        # license-hub:start
        location ^~ /license-api/ {
            limit_req zone=lic_hub_v1 burst=12 nodelay;
            limit_req_status 429;
            client_max_body_size 8k;
            access_log off;
            proxy_set_header Host $host;
            proxy_set_header X-Forwarded-For $remote_addr;
            proxy_set_header X-Forwarded-Proto https;
            proxy_pass http://127.0.0.1:8090;
        }
        # license-hub:end
"""
    a,b=http[0]
    if not a<start<end<b:raise RuntimeError('Не найден http/server')
    return src[:a]+'\n    limit_req_zone $binary_remote_addr zone=lic_hub_v1:1m rate=2r/s;\n'+src[a:start]+loc+src[start:]
if __name__=='__main__':Path(sys.argv[2]).write_text(insert(Path(sys.argv[1]).read_text()))

