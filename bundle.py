from pathlib import Path
root=Path(__file__).resolve().parent
hub=root/'hub'
src=''
for n in ('store.py','api.py','bot.py','backup','route.py'):
    contents=(hub/n).read_text(encoding='utf8')
    assert '\nHUB_FILE\n' not in contents
    src+=f'''cat >"$1/{n}" <<'HUB_FILE'\n{contents.rstrip()}\nHUB_FILE\n'''
dest=root/'install-license-hub.sh'
dest.write_text((hub/'setup').read_text(encoding='utf8').replace('@@SOURCE@@',src),encoding='utf8',newline='\n')
dest.chmod(0o755)
