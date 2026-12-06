#!/usr/bin/env python3
"""Full saved Wiki10 archive cascade; only existing compressed bytes are encoded.
Four native passes use cold, W, A, WA predictors derived from accepted Crown IV.
The four historical Crown containers are not four generic range encoders.
"""
import hashlib,importlib.util,json,lzma,os,pathlib,shutil,struct,subprocess,sys,tarfile,tempfile
P=pathlib.Path
N=2604431360;RAW=10000000000;PART=20;STEP=N//PART
H="a9c2685fe913b9a632d8b32e5484bb9b01a3affa727108c0099093abadbd90ea"
RAW_SHA="b7419346497fd83c3eb6db5069b6c5f001fd28f6ff3791bbb08c29cd21c6a729"
ROOT_BOOT="f5d6a7c7223c60595a5a10933d5829f71ee91a9e1bf2e4200aceaf35e530ec46"
ROOT_CODEX="d83897d3b4bb5e8e56d05b92589d323895485e9924c315d0e19e3d18a118d264"
MAGIC=b"WK10CRN1";ARMS=("cold","W","A","WA")
def need(v):
    if not v:raise ValueError("full archive invariant")
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def dump(p,x):P(p).write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
def run(*args,**kw):subprocess.run(list(map(str,args)),check=True,**kw)
def exact(f,n):
    b=f.read(n);need(len(b)==n);return b
def copy(f,o,n,expected=None):
    h=hashlib.sha256()
    while n:
        b=exact(f,min(n,1<<20));o.write(b);h.update(b);n-=len(b)
    if expected is not None:need(h.hexdigest()==expected)
    return h.hexdigest()
def unpack_root(boot,codex,w):
    need(sha(boot)==ROOT_BOOT and sha(codex)==ROOT_CODEX)
    need(boot.stat().st_size+codex.stat().st_size==4890996)
    for a,b,dst in ((boot,codex,w/"tree"),(w/"tree/bootstrap.py",w/"tree/crown2.codex",w/"base")):
        run(sys.executable,"-I","-B",a,b,dst,"--unwrap-only")
    spec=importlib.util.spec_from_file_location("base_boot",w/"base/bootstrap.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    exp=w/"expanded";exp.mkdir();m=mod.unpack(w/"base/crown2.codex",exp)
    for n in ("counter","checkpoint"):os.chmod(exp/n,0o700)
    for r in m["populations"][:2]:
        a=r["arm"];mod.counts(exp/(a+".counts.xz"),exp/(a+".counts"),r["mode"])
        need(sha(exp/(a+".counts"))==r["counts_sha256"])
    run(exp/"counter","merge-counts",exp/"W.counts",exp/"A.counts",exp/"WA.counts")
    for r in m["populations"]:
        a=r["arm"];need(sha(exp/(a+".counts"))==r["counts_sha256"])
        run(exp/"counter","key-counts",exp/(a+".counts"),exp/(a+".key"))
        need(sha(exp/(a+".key"))==r["key_sha256"]);(exp/(a+".counts")).unlink()
    need(sha(exp/"checkpoint")==m["body"]["runtime_sha256"])
    return exp
def prepare():
    src=P("source/wiki10-stream-memory.tar");need(src.stat().st_size==N and sha(src)==H)
    acc=json.loads(P("accept/STREAM-MEMORY-ACCEPT.json").read_text())
    need(acc["status"]=="PASS" and acc["package_sha256"]==H and acc["exact_parts"]==20 and acc["raw_bytes"]==RAW)
    out=P("shards");out.mkdir();rows=[]
    with src.open("rb") as f:
        for i in range(PART):
            p=out/f"{i:02}";p.mkdir()
            with (p/"archive.bin").open("wb") as w:h=copy(f,w,STEP)
            r=dict(index=i,bytes=STEP,sha256=h);dump(p/"INPUT.json",r);rows.append(r)
        need(not f.read(1))
    dump("SHARDS.json",dict(status="PASS",archive_bytes=N,archive_sha256=H,rows=rows))
    print("WHOLE_ARCHIVE_ADMITTED|bytes="+str(N)+"|sha256="+H,flush=True)
def codec(engine,phase,src,out,key,n,history):
    env=dict(os.environ,CROWN_HISTORY=str(history.resolve()),CROWN_HISTORY_RING="16777216")
    need(not history.exists())
    run(engine,phase,src,out,key,n,env=env)
    need(not history.exists())
def quant(i):
    inp=P("shard/archive.bin");r=json.loads(P("shard/INPUT.json").read_text())
    need(r["index"]==i and r["bytes"]==STEP and inp.stat().st_size==STEP and sha(inp)==r["sha256"])
    w=P("work");w.mkdir();exp=unpack_root(P("prior/bootstrap.py"),P("prior/crown2.codex"),w)
    engine=exp/"checkpoint";cur=inp;layers=[];trials=[]
    for arm in ARMS:
        n=cur.stat().st_size;h=sha(cur);candidate=w/(arm+".wire")
        key="cold" if arm=="cold" else exp/(arm+".key")
        codec(engine,"encode",cur,candidate,key,n,w/"history.tmp")
        z=candidate.stat().st_size
        row=dict(arm=arm,input_bytes=n,input_sha256=h,candidate_bytes=z,accepted=z+256<n)
        if row["accepted"]:
            restored=w/"inverse";codec(engine,"decode",candidate,restored,key,n,w/"history.tmp")
            need(restored.stat().st_size==n and sha(restored)==h);restored.unlink()
            layers.append(dict(arm=arm,input_bytes=n,input_sha256=h,wire_bytes=z,wire_sha256=sha(candidate)))
            if cur!=inp:cur.unlink()
            cur=candidate
        else:candidate.unlink()
        trials.append(row);print("FULL_CROWN_STAGE|"+json.dumps(dict(index=i,**row),sort_keys=True),flush=True)
    out=P("result");out.mkdir();shutil.copyfile(cur,out/"body.bin")
    dump(out/"RESULT.json",dict(status="FROZEN",index=i,input_bytes=STEP,input_sha256=r["sha256"],output_bytes=cur.stat().st_size,output_sha256=sha(cur),layers=layers,trials=trials,original_training_bytes_read=0,raw_wiki10_reencoded_bytes=0))
    shutil.rmtree(w)
def pack():
    root=P("prior");boot=root/"bootstrap.py";codex=root/"crown2.codex"
    need(sha(boot)==ROOT_BOOT and sha(codex)==ROOT_CODEX)
    m=json.loads(P("SHARDS.json").read_text());need(m["archive_sha256"]==H)
    rows=[]
    for i,r in enumerate(m["rows"]):
        p=P("results")/f"full-crown-{i:02}";v=json.loads((p/"RESULT.json").read_text())
        need(v["status"]=="FROZEN" and v["index"]==i and v["input_sha256"]==r["sha256"] and v["input_bytes"]==STEP)
        need([x["arm"] for x in v["trials"]]==list(ARMS))
        need(sha(p/"body.bin")==v["output_sha256"] and (p/"body.bin").stat().st_size==v["output_bytes"])
        rows.append(v)
    meta=dict(version=1,archive_bytes=N,archive_sha256=H,original_bytes=RAW,original_sha256=RAW_SHA,root_boot_bytes=boot.stat().st_size,root_codex_bytes=codex.stat().st_size,root_boot_sha256=ROOT_BOOT,root_codex_sha256=ROOT_CODEX,rows=rows)
    b=json.dumps(meta,sort_keys=True,separators=(",",":")).encode()
    out=P("root");out.mkdir();shutil.copyfile(__file__,out/"bootstrap.py")
    with (out/"crown.codex").open("wb") as f:
        f.write(MAGIC+struct.pack("<I",len(b))+hashlib.sha256(b).digest()+b)
        for p in (boot,codex):
            with p.open("rb") as src:copy(src,f,p.stat().st_size,sha(p))
        for r in rows:
            with (P("results")/f"full-crown-{r['index']:02}"/"body.bin").open("rb") as src:copy(src,f,r["output_bytes"],r["output_sha256"])
    paid=sum(p.stat().st_size for p in out.iterdir())
    rec=dict(status="FROZEN",archive_input_bytes=N,source_bytes=RAW,paid_startup_bytes=paid,net_saved_bytes=N-paid,accepted_stages=sum(len(r["layers"]) for r in rows),attempted_stages=PART*4,source_reencoded_bytes=0,bootstrap_sha256=sha(out/"bootstrap.py"),codex_sha256=sha(out/"crown.codex"),payload_bytes=sum(r["output_bytes"] for r in rows),retained_root_bytes=4890996,selected="candidate" if paid<N else "prior")
    P("metrics").mkdir();dump("metrics/RESULT.json",rec);print("FULL_CROWN_FREEZE|"+json.dumps(rec,sort_keys=True),flush=True)
def replay_ix(archive,w):
    allowed={"ix","FROZEN-MERGES.bin","alphabet-1024.json","WR-COMPACT.bin","white_room_compact.py","IX-CONTROL.bin","IX-FANIN.hbp","manifest.json"}|{f"parts/part-{i:02}.arc" for i in range(PART)}
    root=w/"ix-root";root.mkdir()
    with tarfile.open(archive,"r:") as t:
        members=t.getmembers();need(len(members)==len(allowed) and {x.name for x in members}==allowed)
        for m in members:
            need(m.isfile());p=root/m.name;p.parent.mkdir(exist_ok=True,parents=True)
            with t.extractfile(m) as src,p.open("wb") as dst:copy(src,dst,m.size)
    (root/"ix").chmod(0o700)
    m=json.loads((root/"manifest.json").read_text());need(m["format"]=="IX_STREAM_MEMORY_V1" and m["raw_bytes"]==RAW and m["arm"]=="feedback")
    need(set(m["bank_sha256"])=={"ix","FROZEN-MERGES.bin","alphabet-1024.json","WR-COMPACT.bin","white_room_compact.py","IX-CONTROL.bin"})
    for n,h in m["bank_sha256"].items():need(sha(root/n)==h)
    need(sha(root/"IX-FANIN.hbp")==m["source_receipt_sha256"])
    need([r["part"] for r in m["parts"]]==[f"part-{i:02}" for i in range(PART)])
    whole=hashlib.sha256();total=0
    for r in m["parts"]:
        p=root/"parts"/(r["part"]+".arc")
        need(p.stat().st_size==r["archive_bytes"] and sha(p)==r["archive_sha256"])
        h=hashlib.sha256();n=0
        with p.open("rb") as inp,tempfile.TemporaryFile() as err,subprocess.Popen([str(root/"ix"),"decode",str(root/"FROZEN-MERGES.bin"),str(root/"IX-CONTROL.bin")],stdin=inp,stdout=subprocess.PIPE,stderr=err) as proc:
            while b:=proc.stdout.read(4<<20):h.update(b);whole.update(b);n+=len(b)
            need(proc.wait()==0);err.seek(0)
            log=err.read().decode()
        fields=dict(x.split("=",1) for x in log.strip().split("|") if "=" in x)
        for k in ("state_sha256","bank_sha256","decoder_seed_bytes","updates_stored","archive_bytes"):need(fields[k]==str(r[k]))
        need(n==r["raw_bytes"]==500000000 and h.hexdigest()==r["raw_sha256"]);total+=n
        print("FULL_CROWN_SOURCE|part="+r["part"]+"|sha256="+h.hexdigest()+"|exact=1",flush=True)
    need(total==RAW and whole.hexdigest()==RAW_SHA)
    return whole.hexdigest()
def play(codex):
    with tempfile.TemporaryDirectory(prefix="whole-crown-") as d:
        w=P(d);archive=w/"original.tar"
        with codex.open("rb") as f:
            need(exact(f,8)==MAGIC);n=struct.unpack("<I",exact(f,4))[0];need(0<n<=1<<20)
            h=exact(f,32);b=exact(f,n);need(hashlib.sha256(b).digest()==h);m=json.loads(b)
            need(m["archive_bytes"]==N and m["archive_sha256"]==H and m["original_sha256"]==RAW_SHA)
            for name,k in (("bootstrap.py","boot"),("crown2.codex","codex")):
                with (w/name).open("wb") as o:copy(f,o,m["root_"+k+"_bytes"],m["root_"+k+"_sha256"])
            exp=unpack_root(w/"bootstrap.py",w/"crown2.codex",w);engine=exp/"checkpoint"
            need([r["index"] for r in m["rows"]]==list(range(PART)))
            with archive.open("wb") as o:
                for r in m["rows"]:
                    p=w/"current"
                    with p.open("wb") as dst:copy(f,dst,r["output_bytes"],r["output_sha256"])
                    for layer in reversed(r["layers"]):
                        need(p.stat().st_size==layer["wire_bytes"] and sha(p)==layer["wire_sha256"])
                        a=layer["arm"];q=w/"inverse";key="cold" if a=="cold" else exp/(a+".key")
                        codec(engine,"decode",p,q,key,layer["input_bytes"],w/"history.tmp")
                        need(q.stat().st_size==layer["input_bytes"] and sha(q)==layer["input_sha256"]);p.unlink();q.rename(p)
                    need(p.stat().st_size==STEP and sha(p)==r["input_sha256"])
                    with p.open("rb") as src:copy(src,o,STEP,r["input_sha256"])
                    p.unlink()
                need(not f.read(1))
        need(archive.stat().st_size==N and sha(archive)==H)
        print("FULL_CROWN_PREDECESSOR|status=PASS|bytes="+str(N)+"|sha256="+H,flush=True)
        source=replay_ix(archive,w);paid=P(__file__).stat().st_size+codex.stat().st_size
        print("FULL_CROWN_PLAY|"+json.dumps(dict(status="PASS",exact_predecessor=True,exact_parts=20,source_bytes=RAW,source_sha256=source,paid_startup_bytes=paid,bpc_numerator=8*paid,bpc_denominator=RAW,selected="candidate" if paid<N else "prior",global_minimum_proved=False),sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare()
    elif sys.argv[1]=="quant":quant(int(sys.argv[2]))
    elif sys.argv[1]=="pack":pack()
    elif sys.argv[1]=="play":play(P(sys.argv[2]).resolve())
    else:raise ValueError("command")
