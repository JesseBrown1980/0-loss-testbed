#!/usr/bin/env python3
"""Regenerative startup variants. Runtime inputs: this script and one codex."""
import hashlib,importlib.util,io,json,lzma,os,pathlib,struct,subprocess,sys,tempfile
P=pathlib.Path
MAGIC=b"CLREGEN1";LEGACY=b"CLTEST01";SOURCE="159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc"
ROOT_BOOT="f5d6a7c7223c60595a5a10933d5829f71ee91a9e1bf2e4200aceaf35e530ec46"
ROOT_CODEX="d83897d3b4bb5e8e56d05b92589d323895485e9924c315d0e19e3d18a118d264"
sys.dont_write_bytecode=True
def need(v):
    if not v:raise ValueError("regenerative invariant")
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def exact(f,n):
    b=f.read(n);need(len(b)==n);return b
def run(*a,**kw):subprocess.run(list(map(str,a)),check=True,**kw)
def header(f,magic):
    need(exact(f,8)==magic);n=struct.unpack("<I",exact(f,4))[0];need(0<n<=65536)
    h=exact(f,32);b=exact(f,n);need(hashlib.sha256(b).digest()==h);return json.loads(b)
def extract(f,p,n,h):
    need(0<n<=2000000000);d=hashlib.sha256()
    with p.open("xb") as w:
        while n:
            b=exact(f,min(n,1<<20));w.write(b);d.update(b);n-=len(b)
    need(d.hexdigest()==h)
def unpack(path,root,magic):
    with path.open("rb") as f:
        m=header(f,magic);names=[r["name"] for r in m["members"]]
        need(len(names)==len(set(names)) and all(P(x).name==x and x not in (".","..") for x in names))
        for r in m["members"]:extract(f,root/r["name"],r["bytes"],r["sha256"])
        need(not f.read(1))
    return m
def inflate(src,dst,n,h):
    need(0<n<=300000000)
    with lzma.open(src,"rb") as f:extract(f,dst,n,h);need(not f.read(1))
def pack(path,m,paths):
    m=dict(m,members=[dict(name=p.name,bytes=p.stat().st_size,sha256=sha(p)) for p in paths])
    b=json.dumps(m,sort_keys=True,separators=(",",":")).encode();need(len(b)<=65536)
    with path.open("xb") as out:
        out.write(MAGIC+struct.pack("<I",len(b))+hashlib.sha256(b).digest()+b)
        for p in paths:
            with p.open("rb") as f:
                while chunk:=f.read(1<<20):out.write(chunk)
def put(x):
    need(0<=x<1<<64);v=bytearray()
    while x>=128:v.append((x&127)|128);x>>=7
    v.append(x);return bytes(v)
def get(f):
    x=0
    for i in range(10):
        b=exact(f,1)[0];need(i<9 or b<=1);x|=(b&127)<<(7*i)
        if b<128:need(i==0 or b);return x
    raise ValueError("varint")
def dense_to_leaf(src,dst):
    # Retain the 256 next-byte counts per context, not all binary-prefix counts.
    masks=bytearray();values=bytearray();mass=0
    with src.open("rb") as f:
        need(exact(f,8)==b"CNT27001");n=exact(f,8)
        for _ in range(65536):
            a=list(struct.iter_unpack("<QQ",exact(f,4096)));need(a[0]==(0,0))
            for j in range(1,128):need(sum(a[2*j])==a[j][0] and sum(a[2*j+1])==a[j][1])
            mask=bytearray(32)
            for i,v in enumerate(x for p in a[128:] for x in p):
                if v:mask[i//8]|=1<<(i%8);values.extend(put(v));mass+=v
            masks.extend(mask)
        need(not f.read(1) and mass==int.from_bytes(n,"little"))
    # Transpose masks across contexts, separate value stream, one XZ member.
    with lzma.open(dst,"wb",preset=6) as w:
        w.write(b"JOINTLF1"+n+struct.pack("<Q",len(values)))
        for i in range(32):w.write(masks[i::32])
        w.write(values)
def leaf_to_dense(src,dst):
    with lzma.open(src,"rb") as f:
        need(exact(f,8)==b"JOINTLF1");n=exact(f,8);size=struct.unpack("<Q",exact(f,8))[0];need(size<=160000000)
        masks=bytearray(32*65536)
        for i in range(32):masks[i::32]=exact(f,65536)
        values=io.BytesIO(exact(f,size));need(not f.read(1))
    mass=0
    with dst.open("xb") as out:
        out.write(b"CNT27001"+n)
        for offset in range(0,len(masks),32):
            mask=masks[offset:offset+32];leaves=[]
            for i in range(256):
                v=get(values) if mask[i//8]&(1<<(i%8)) else 0
                if mask[i//8]&(1<<(i%8)):need(v>0)
                leaves.append(v);mass+=v
            a=[(0,0)]*128+list(zip(leaves[::2],leaves[1::2]))
            for j in range(127,0,-1):a[j]=(sum(a[2*j]),sum(a[2*j+1]))
            out.write(struct.pack("<512Q",*(x for p in a for x in p)))
        need(not values.read(1) and mass==int.from_bytes(n,"little"))
def derive(root_boot,root_codex,w):
    need(sha(root_boot)==ROOT_BOOT and sha(root_codex)==ROOT_CODEX)
    for boot,codex,dst in ((root_boot,root_codex,w/"tree"),(w/"tree/bootstrap.py",w/"tree/crown2.codex",w/"base")):
        run(sys.executable,"-I","-B",boot,codex,dst,"--unwrap-only")
    spec=importlib.util.spec_from_file_location("prior_boot",w/"base/bootstrap.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    exp=w/"expanded";exp.mkdir();m=mod.unpack(w/"base/crown2.codex",exp)
    for a in ("counter","checkpoint"):os.chmod(exp/a,0o700)
    for r in m["populations"][:2]:
        a=r["arm"];mod.counts(exp/(a+".counts.xz"),exp/(a+".counts"),r["mode"]);need(sha(exp/(a+".counts"))==r["counts_sha256"])
    run(exp/"counter","merge-counts",exp/"W.counts",exp/"A.counts",exp/"WA.counts")
    r=m["populations"][2];need(sha(exp/"WA.counts")==r["counts_sha256"])
    run(exp/"counter","key-counts",exp/"WA.counts",exp/"key");need(sha(exp/"key")==r["key_sha256"])
    return exp
def play(codex,out):
    need(not out.exists())
    with tempfile.TemporaryDirectory(prefix="clean-regenerate-") as d:
        w=P(d);m=unpack(codex,w,MAGIC);need(m["version"]==1 and m["mode"] in ("inherit","joint"))
        need(m["source_bytes"] in (10000000,1000000000))
        if m["mode"]=="inherit":
            need([r["name"] for r in m["members"]]==["root-bootstrap","root-codex","body.wire"])
            exp=derive(w/"root-bootstrap",w/"root-codex",w)
            engine=exp/"checkpoint";key=exp/"key"
        else:
            need([r["name"] for r in m["members"]]==["engine.xz","counter.xz","joint.xz","body.wire"])
            for a in ("engine","counter"):
                inflate(w/(a+".xz"),w/a,m[a+"_bytes"],m[a+"_sha256"]);os.chmod(w/a,0o700)
            leaf_to_dense(w/"joint.xz",w/"WA.counts");need(sha(w/"WA.counts")==m["joint_counts_sha256"])
            run(w/"counter","key-counts",w/"WA.counts",w/"key");engine=w/"engine";key=w/"key"
        need(sha(engine)==m["engine_sha256"] and sha(key)==m["key_sha256"] and key.stat().st_size==33554432)
        env=dict(os.environ,CROWN_HISTORY=str(w/"history.tmp"),CROWN_HISTORY_RING="16777216")
        run(engine,"decode",w/"body.wire",out,key,m["source_bytes"],env=env)
        need(out.stat().st_size==m["source_bytes"] and sha(out)==m["source_sha256"] and not (w/"history.tmp").exists())
        paid=P(__file__).stat().st_size+codex.stat().st_size
        print("REGEN_PLAY|"+json.dumps(dict(status="PASS",mode=m["mode"],source_bytes=m["source_bytes"],source_sha256=m["source_sha256"],paid_startup_bytes=paid,bpc_numerator=8*paid,bpc_denominator=m["source_bytes"],expanded_key_bytes_retained=0,body_wire_sha256=sha(w/"body.wire"),root_files=2,full_prior_root_retained=m["mode"]=="inherit"),sort_keys=True),flush=True)
if __name__=="__main__":
    need(len(sys.argv)==3);play(P(sys.argv[1]).resolve(),P(sys.argv[2]).resolve())
