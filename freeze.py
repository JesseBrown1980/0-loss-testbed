#!/usr/bin/env python3
"""Construction only: derive needed machinery from accepted CIPC34 root; never run on PLAY."""
import hashlib,importlib.util,json,lzma,os,pathlib,shutil,struct,subprocess,sys
from bootstrap import MAGIC,sha
P=pathlib.Path
ROOT_BOOT="f5d6a7c7223c60595a5a10933d5829f71ee91a9e1bf2e4200aceaf35e530ec46"
ROOT_CODEX="d83897d3b4bb5e8e56d05b92589d323895485e9924c315d0e19e3d18a118d264"
SOURCE="159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc"
def run(*a,**kw):subprocess.run(list(map(str,a)),check=True,**kw)
def verify_root():
    r=P("research-root");assert {p.name for p in r.iterdir()}=={"bootstrap.py","crown2.codex"}
    assert sha(r/"bootstrap.py")==ROOT_BOOT and sha(r/"crown2.codex")==ROOT_CODEX
    assert sum(p.stat().st_size for p in r.iterdir())==4890996
def machine(arm):
    verify_root()
    for a,b in (("research-root","tree-root"),("tree-root","base-root")):
        run(sys.executable,"-I","-B",a+"/bootstrap.py",a+"/crown2.codex",b,"--unwrap-only")
    s=importlib.util.spec_from_file_location("original",P("base-root/bootstrap.py"))
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
    w=P("expanded");w.mkdir();meta=m.unpack(P("base-root/crown2.codex"),w)
    assert sha(w/"checkpoint")==meta["body"]["runtime_sha256"]
    shutil.copyfile(w/"checkpoint","engine");os.chmod("engine",0o700)
    if arm=="WA":
        os.chmod(w/"counter",0o700)
        for row in meta["populations"][:2]:
            a=row["arm"];m.counts(w/(a+".counts.xz"),w/(a+".counts"),row["mode"])
            assert sha(w/(a+".counts"))==row["counts_sha256"]
        run(w/"counter","merge-counts",w/"W.counts",w/"A.counts",w/"WA.counts")
        row=meta["populations"][2]
        assert sha(w/"WA.counts")==row["counts_sha256"]
        run(w/"counter","key-counts",w/"WA.counts","key")
        assert sha("key")==row["key_sha256"]
    for p in ("research-root","tree-root","base-root","expanded"):shutil.rmtree(p)
def root_audit():
    verify_root();run(sys.executable,"-I","-B","research-root/bootstrap.py","research-root/crown2.codex","restored")
    p=P("restored/restored.bin");n=p.stat().st_size;h=sha(p)
    assert n==3145745 and h=="1bad43fb72cfea25078aed53afbeb307e032a0525bd976244c3ca8993cb69c86"
    assert n!=1000000000 and h!=SOURCE
    r={"status":"PASS","scope":"REFERENCE_ROOT_COVERAGE_NEGATIVE_CONTROL","root_bytes":4890996,"exact_body_bytes":n,"body_sha256":h,"full_enwik9_recovered":False,"full_training_corpus_recovered":False,"enwik9_bpc":None}
    P("audit").mkdir();P("audit/RESULT.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
    shutil.rmtree("restored");print("ROOT_AUDIT|"+json.dumps(r,sort_keys=True),flush=True)
def encode(arm,n):
    assert arm in ("cold","WA") and n in (10000000,1000000000)
    assert P("enwik9").stat().st_size==1000000000 and sha("enwik9")==SOURCE
    machine(arm)
    if n!=1000000000:
        with open("enwik9","rb") as f,open("body","wb") as w:w.write(f.read(n))
        P("enwik9").unlink()
    else:P("enwik9").rename("body")
    h=sha("body")
    env=dict(os.environ,CROWN_HISTORY=str(P("history.tmp").resolve()),CROWN_HISTORY_RING="16777216")
    run("/usr/bin/time","-v","-o","encode.time","./engine","encode","body","body.wire","key" if arm=="WA" else "cold",n,env=env)
    assert not P("history.tmp").exists()
    P("body").unlink()
    for name in ["engine"]+(["key"] if arm=="WA" else []):
        with open(name+".xz","wb") as f:run("xz","-6","-c",name,stdout=f)
    names=["engine.xz"]+(["key.xz"] if arm=="WA" else [])+["body.wire"]
    members=[{"name":p,"bytes":P(p).stat().st_size,"sha256":sha(p)} for p in names]
    m=dict(version=1,arm=arm,source_bytes=n,source_sha256=h,engine_bytes=P("engine").stat().st_size,engine_sha256=sha("engine"),members=members,reference_root_sha256=ROOT_CODEX)
    if arm=="WA":m.update(key_bytes=P("key").stat().st_size,key_sha256=sha("key"))
    mb=json.dumps(m,sort_keys=True,separators=(",",":")).encode()
    out=P("root");out.mkdir();shutil.copyfile("bootstrap.py",out/"bootstrap.py")
    with (out/"crown.codex").open("wb") as f:
        f.write(MAGIC+struct.pack("<I",len(mb))+hashlib.sha256(mb).digest()+mb)
        for p in names:
            with open(p,"rb") as src:shutil.copyfileobj(src,f,1<<20)
    paid=sum(p.stat().st_size for p in out.iterdir())
    r=dict(status="ENCODED",arm=arm,source_bytes=n,source_sha256=h,paid_startup_bytes=paid,bpc_numerator=8*paid,bpc_denominator=n,bootstrap_sha256=sha(out/"bootstrap.py"),codex_sha256=sha(out/"crown.codex"),body_wire_bytes=P("body.wire").stat().st_size,root_files=2,construction_reference_root_bytes=4890996,original_reference_root_retained=False)
    P("receipt").mkdir();P("receipt/RESULT.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n");shutil.move("encode.time","receipt/encode.time")
    print("CLEAN_FREEZE|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="audit":root_audit()
    else:encode(sys.argv[1],int(sys.argv[2]))
