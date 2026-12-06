#!/usr/bin/env python3
"""Self-contained Crown benchmark decoder; only bootstrap.py and codex are inputs."""
import hashlib,json,lzma,os,pathlib,struct,subprocess,sys,tempfile
P=pathlib.Path
MAGIC=b"CLTEST01"
def need(x):
    if not x:raise ValueError("testbed invariant")
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def exact(f,n):
    b=f.read(n);need(len(b)==n);return b
def copy_member(f,p,n,h):
    d=hashlib.sha256()
    with p.open("xb") as w:
        while n:
            b=exact(f,min(n,1<<20));w.write(b);d.update(b);n-=len(b)
    need(d.hexdigest()==h)
def inflate(p,out,n,h):
    d=hashlib.sha256();left=n
    with lzma.open(p,"rb") as f,out.open("xb") as w:
        while left:
            b=exact(f,min(left,1<<20));w.write(b);d.update(b);left-=len(b)
        need(not f.read(1))
    need(d.hexdigest()==h)
def play(codex,out):
    need(not out.exists())
    with tempfile.TemporaryDirectory(prefix="clean-crown-") as temp:
        w=P(temp)
        with codex.open("rb") as f:
            need(exact(f,8)==MAGIC)
            n=struct.unpack("<I",exact(f,4))[0];need(0<n<=65536)
            h=exact(f,32);raw=exact(f,n);need(hashlib.sha256(raw).digest()==h)
            m=json.loads(raw)
            need(m["version"]==1 and m["arm"] in ("cold","WA"))
            need(0<m["source_bytes"]<=1000000000)
            names=["engine.xz"]+(["key.xz"] if m["arm"]=="WA" else [])+["body.wire"]
            need([x["name"] for x in m["members"]]==names)
            for e in m["members"]:
                need(0<e["bytes"]<=2000000000)
                copy_member(f,w/e["name"],e["bytes"],e["sha256"])
            need(not f.read(1))
        inflate(w/"engine.xz",w/"engine",m["engine_bytes"],m["engine_sha256"]);os.chmod(w/"engine",0o700)
        k="cold"
        if m["arm"]=="WA":
            need(m["key_bytes"]==33554432)
            inflate(w/"key.xz",w/"key",m["key_bytes"],m["key_sha256"]);k=str(w/"key")
        env=dict(os.environ,CROWN_HISTORY=str(w/"history.tmp"),CROWN_HISTORY_RING="16777216")
        subprocess.run([str(w/"engine"),"decode",str(w/"body.wire"),str(out),k,str(m["source_bytes"])],env=env,check=True)
        need(out.stat().st_size==m["source_bytes"] and sha(out)==m["source_sha256"])
        need(not (w/"history.tmp").exists())
        paid=P(__file__).stat().st_size+codex.stat().st_size
        print("CLEAN_PLAY|"+json.dumps({"status":"PASS","arm":m["arm"],"source_bytes":m["source_bytes"],"source_sha256":m["source_sha256"],"paid_startup_bytes":paid,"bpc_numerator":8*paid,"bpc_denominator":m["source_bytes"],"root_files":2,"host_dependencies":"Python 3 stdlib, Linux x86-64 ABI","source_body_required":False,"external_key_required":False},sort_keys=True),flush=True)
if __name__=="__main__":
    need(len(sys.argv)==3)
    play(P(sys.argv[1]).resolve(),P(sys.argv[2]).resolve())
