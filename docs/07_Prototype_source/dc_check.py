import sys, re, json, os, subprocess, tempfile
from html.parser import HTMLParser
VOID = {'meta','link','br','img','input','hr','source','area','base','col','embed','param','track','wbr'}
class P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.st=[]; self.err=[]; self.hrefs=[]; self.holes=set(); self.loopvars=set(); self.inA=0
    def handle_starttag(self,t,a):
        d=dict(a)
        if t=='a':
            if self.inA: self.err.append('nested <a> line %d'%self.getpos()[0])
            self.inA+=1
            if d.get('href'): self.hrefs.append(d['href'])
        if t in ('button','input','select') and self.inA: self.err.append('control inside <a> line %d'%self.getpos()[0])
        if t=='sc-for': self.loopvars.add(d.get('as'))
        for k,v in a:
            for h in re.findall(r'{{\s*(.*?)\s*}}', v or ''): self.holes.add(h)
        if t not in VOID: self.st.append((t,self.getpos()[0]))
    def handle_startendtag(self,t,a):
        for k,v in a:
            for h in re.findall(r'{{\s*(.*?)\s*}}', v or ''): self.holes.add(h)
    def handle_endtag(self,t):
        if t=='a': self.inA-=1
        if t in VOID: return
        if not self.st: self.err.append('extra </%s> line %d'%(t,self.getpos()[0])); return
        if self.st[-1][0]!=t: self.err.append('mismatch </%s> line %d, open <%s> from line %d'%(t,self.getpos()[0],self.st[-1][0],self.st[-1][1]))
        while self.st and self.st.pop()[0]!=t: pass
    def handle_data(self,d):
        for h in re.findall(r'{{\s*(.*?)\s*}}', d): self.holes.add(h)
root=sys.argv[1]; files=sorted(f for f in os.listdir(root) if f.endswith('.dc.html')); bad=0
for f in files:
    s=open(os.path.join(root,f),encoding='utf-8').read()
    p=P(); p.feed(s); p.close()
    e=list(p.err)
    if p.st: e.append('unclosed: %s'%p.st[:5])
    for h in p.hrefs:
        if h.endswith('.dc.html') and h not in files: e.append('dead link '+h)
    for n in re.findall(r'<dc-import name="(\w+)"',s):
        if n+'.dc.html' not in files: e.append('missing child '+n)
    m=re.search(r'<script type="text/x-dc"[^>]*data-props=\'([^\']*)\'[^>]*>(.*?)</script>',s,re.S)
    if not m: e.append('no logic script')
    else:
        try: json.loads(m.group(1))
        except Exception as x: e.append('data-props JSON: %s'%x)
        holes=sorted(h for h in p.holes if re.match(r'^[A-Za-z_$]',h) and h.split('.')[0] not in p.loopvars|{'true','false','$index'})
        bads=[h for h in p.holes if not re.match(r'^[\w$]+(\.[\w$]+)*$',h)]
        if bads: e.append('expression in hole: %s'%bads)
        js='''class DCLogic{constructor(props){this.props=props||{};}setState(o){Object.assign(this.state,typeof o==='function'?o(this.state):o);}forceUpdate(){}}
%s
const c=new Component({}); const v=c.renderVals()||{};
const miss=%s.filter(h=>{let x=v;for(const k of h.split('.')){if(x===null||x===undefined||!(k in Object(x)))return true;x=x[k];}return false;});
console.log(JSON.stringify(miss));''' % (m.group(2), json.dumps(holes))
        t=tempfile.NamedTemporaryFile('w',suffix='.js',delete=False); t.write(js); t.close()
        r=subprocess.run(['node',t.name],capture_output=True,text=True)
        if r.returncode: e.append('js error: '+r.stderr.strip()[-400:])
        elif json.loads(r.stdout): e.append('holes with no value: '+r.stdout.strip())
    if e: bad+=1; print(f,'->',e)
print('%d files checked, %d with problems'%(len(files),bad))
