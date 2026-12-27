"""Build the public ASign catalog from published release assets, without unpacking IPAs."""
import json, pathlib, plistlib, re, tempfile, urllib.request, zipfile

repo = 'fxah01/ASign-Store'
site = 'https://github.com/' + repo
def assets(page):
    url = f'https://api.github.com/repos/{repo}/releases?per_page=100&page={page}'
    with urllib.request.urlopen(url, timeout=45) as response:
        return json.load(response)

def inspect_ipa(url):
    with tempfile.TemporaryFile() as tmp:
        with urllib.request.urlopen(url, timeout=150) as response:
            while chunk := response.read(1024*1024):
                tmp.write(chunk)
        with zipfile.ZipFile(tmp) as archive:
            plist, = [x for x in archive.infolist() if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', x.filename)]
            if plist.file_size > 4194304:
                raise ValueError('Oversized Info.plist')
            return plistlib.loads(archive.read(plist))

def catalog(releases, inspect=inspect_ipa):
    apps = {}
    for r in releases:
        if r['draft'] or r['prerelease']:
            continue
        files = {a['name'].lower():a for a in r['assets'] if a['state']=='uploaded' and a['size']>0 and a['browser_download_url'].startswith(site+'/releases/download/')}
        ipas = [n for n in files if n.endswith('.ipa')]
        for name in ipas:
            a = files[name]
            url = a['browser_download_url']
            try:
                info = inspect(url)
                bid = info['CFBundleIdentifier']
                if not isinstance(bid,str) or not bid.strip(): raise ValueError('Missing bundle ID')
            except (KeyError,ValueError,plistlib.InvalidFileException,zipfile.BadZipFile) as error:
                print('Skipping invalid IPA', a['id'], type(error).__name__)
                continue
            label = (r.get('name') if len(ipas)==1 else None) or info.get('CFBundleDisplayName') or info.get('CFBundleName') or a['name'][:-4]
            icon = files.get(name[:-4]+'.png') or (files.get('icon.png') if len(ipas)==1 else None)
            app = apps.setdefault(bid,dict(name=label,bundleIdentifier=bid,developerName='ASign Store',localizedDescription=r.get('body') or label,versions=[]))
            if icon and icon['size']<=2097152: app.setdefault('iconURL',icon['browser_download_url'])
            ver = str(info.get('CFBundleShortVersionString') or info.get('CFBundleVersion') or r['tag_name'])
            if any(v['version']==ver for v in app['versions']): continue
            app['versions'].append(dict(version=ver,date=r['published_at'],size=a['size'],downloadURL=url))
    return dict(name='ASign Store',identifier='com.alice.asign.store',website=site+'/releases',apps=list(apps.values()))

if __name__=='__main__':
    releases=[]
    while True:
        page=assets(len(releases)//100+1)
        releases.extend(page)
        if len(page)<100: break
    output=catalog(releases)
    pathlib.Path('source.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
    print('Published apps:',len(output['apps']))
