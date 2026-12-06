#!/usr/bin/env python3
"""Saved-root-only Crown successor. Reconstruct exact predecessor before PLAY.
No training corpus, no new original-source encoding, no external model.
"""
import hashlib,io,json,lzma,pathlib,struct,subprocess,sys,tempfile,shutil
P=pathlib.Path
MAGIC=b"CLNEXT01";PREV=b"CLREGEN1";MASK=32*65536;LIMIT=64<<20
def need(x):
    if not x:raise ValueError("saved Crown invariant")
def sha(b):return hashlib.sha256(b).hexdigest()
def sha_file(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def exact(f,n):
    b=f.read(n);need(len(b)==n);return b
def zip6(b):return lzma.compress(b,preset=6)
def unzip(b):
    d=lzma.LZMADecompressor();x=d.decompress(b,max_length=LIMIT+1)
    need(len(x)<=LIMIT and d.eof and not d.unused_data);return x
def join(xs):return b"".join(struct.pack("<Q",len(x))+x for x in xs)
def split(b,n):
    f=io.BytesIO(b);xs=[]
    for _ in range(n):
        k=struct.unpack("<Q",exact(f,8))[0];need(k<=LIMIT);xs.append(exact(f,k))
    need(not f.read(1));return xs
def var(f):
    b=bytearray()
    for i in range(10):
        v=exact(f,1)[0];b.append(v);need(i<9 or v<=1)
        if v<128:need(i==0 or v!=0);return bytes(b)
    raise ValueError("varint")
def leaf_parts(raw):
    need(len(raw)>=24+MASK and raw[:8]==b"JOINTLF1")
    n=struct.unpack("<Q",raw[16:24])[0];need(n==len(raw)-24-MASK)
    return raw[:24],raw[24:24+MASK],raw[24+MASK:]
def transform(raw,mode):
    h,m,v=leaf_parts(raw);f=io.BytesIO(v);lanes=[bytearray() for _ in range(256 if mode=="columns" else 10)]
    for c in range(65536):
        for k in range(32):
            mask=m[k*65536+c]
            while mask:
                bit=(mask&-mask).bit_length()-1;mask&=mask-1
                b=var(f)
                if mode=="columns":lanes[k*8+bit].extend(b)
                else:
                    need(mode=="planes")
                    for i,x in enumerate(b):lanes[i].append(x)
    need(not f.read(1))
    return join([h,m]+[bytes(x) for x in lanes])
def reverse(raw,mode):
    n=256 if mode=="columns" else 10
    h,m,*vs=split(raw,n+2);need(len(h)==24 and len(m)==MASK and h[:8]==b"JOINTLF1")
    fs=[io.BytesIO(x) for x in vs];v=bytearray()
    for c in range(65536):
        for k in range(32):
            mask=m[k*65536+c]
            while mask:
                bit=(mask&-mask).bit_length()-1;mask&=mask-1
                if mode=="columns":v.extend(var(fs[k*8+bit]))
                else:
                    need(mode=="planes")
                    for i in range(10):
                        x=exact(fs[i],1)[0];v.append(x);need(i<9 or x<=1)
                        if x<128:need(i==0 or x!=0);break
                    else:raise ValueError("varint")
    need(all(not f.read(1) for f in fs))
    need(len(v)==struct.unpack("<Q",h[16:24])[0])
    return h+m+v
def stream_copy(src,dst,n,expected):
    h=hashlib.sha256()
    while n:
        b=exact(src,min(n,1<<20));dst.write(b);h.update(b);n-=len(b)
    need(h.hexdigest()==expected)
def read_head(f,magic):
    need(exact(f,8)==magic);s=exact(f,4);n=struct.unpack("<I",s)[0];need(0<n<=65536)
    h=exact(f,32);b=exact(f,n);need(sha(b)==h.hex())
    return magic+s+h+b,json.loads(b)
def unpack_previous(p,w):
    with p.open("rb") as f:
        h,m=read_head(f,PREV);need(m["mode"]=="joint")
        need([e["name"] for e in m["members"]]==["engine.xz","counter.xz","joint.xz","body.wire"])
        for e in m["members"]:
            with (w/e["name"]).open("xb") as out:stream_copy(f,out,e["bytes"],e["sha256"])
        need(not f.read(1))
    return h,m
def restore_machine(b,mode):
    if mode=="raw":return split(b,2)
    need(mode=="solid");return [zip6(x) for x in split(unzip(b),2)]
def choose_machine(a,b):
    opts=[("raw",join([a,b])),("solid",zip6(join([unzip(a),unzip(b)])))]
    opts=[(k,v) for k,v in opts if restore_machine(v,k)==[a,b]]
    return min(opts,key=lambda x:len(x[1])),{k:len(v) for k,v in opts}
def restore_leaf(b,mode):
    if mode=="raw":return b
    need(mode in ("columns","planes"));return zip6(reverse(unzip(b),mode))
def choose_leaf(a):
    raw=unzip(a);opts=[("raw",a)]
    for mode in ("columns","planes"):
        b=zip6(transform(raw,mode))
        need(reverse(unzip(b),mode)==raw)
        if restore_leaf(b,mode)==a:opts.append((mode,b))
    return min(opts,key=lambda x:len(x[1])),{k:len(v) for k,v in opts}
def pack():
    p=P("prior");proof=json.loads(P("accepted/RESULT.json").read_text())
    need(proof["status"]=="PASS" and proof["winner"]["mode"]=="joint")
    r=proof["winner"];boot=(p/"bootstrap.py").read_bytes();codex=p/"crown.codex"
    need(len(boot)+codex.stat().st_size==r["paid_startup_bytes"])
    # Bind actual archived bytes to the construction receipt, not a name alone.
    freeze=json.loads(P("freeze-receipt/RESULT.json").read_text())
    row=next(x for x in freeze["rows"] if x["mode"]=="joint")
    need(sha(boot)==row["bootstrap_sha256"] and sha_file(codex)==row["codex_sha256"])
    w=P("work");w.mkdir();head,meta=unpack_previous(codex,w)
    need(meta["source_sha256"]==r["source_sha256"] and meta["source_bytes"]==r["source_bytes"])
    need(sha_file(w/"body.wire")==r["body_wire_sha256"])
    machine,ms=choose_machine((w/"engine.xz").read_bytes(),(w/"counter.xz").read_bytes())
    leaf,ls=choose_leaf((w/"joint.xz").read_bytes())
    chunks=[zip6(boot),head,machine[1],leaf[1]]
    body=w/"body.wire";m=dict(version=1,prior_boot_sha256=sha(boot),prior_codex_sha256=sha_file(codex),prior_bytes=r["paid_startup_bytes"],source_bytes=r["source_bytes"],source_sha256=r["source_sha256"],machine_mode=machine[0],leaf_mode=leaf[0],chunk_sha256=[sha(b) for b in chunks],body_bytes=body.stat().st_size,body_sha256=sha_file(body))
    mb=json.dumps(m,sort_keys=True,separators=(",",":")).encode()
    out=P("candidate");out.mkdir();shutil.copyfile(__file__,out/"bootstrap.py")
    with (out/"crown.codex").open("xb") as f:
        f.write(MAGIC+struct.pack("<I",len(mb))+bytes.fromhex(sha(mb))+mb+join(chunks))
        with body.open("rb") as src:stream_copy(src,f,m["body_bytes"],m["body_sha256"])
    size=sum(x.stat().st_size for x in out.iterdir())
    rec=dict(m,status="FROZEN",candidate_bytes=size,selected="candidate" if size<m["prior_bytes"] else "prior",selected_bytes=min(size,m["prior_bytes"]),bytes_saved=max(0,m["prior_bytes"]-size),machine_candidates=ms,leaf_candidates=ls,candidate_boot_sha256=sha_file(out/"bootstrap.py"),candidate_codex_sha256=sha_file(out/"crown.codex"),raw_training_bytes_read=0,raw_source_reencoded_bytes=0)
    P("metrics").mkdir();P("metrics/RESULT.json").write_text(json.dumps(rec,sort_keys=True,indent=2)+"\n")
    print("SAVED_CROWN_FREEZE|"+json.dumps(rec,sort_keys=True),flush=True)
    shutil.rmtree(w)
def unwrap(codex,out,only):
    need(not out.exists())
    with tempfile.TemporaryDirectory(prefix="saved-crown-") as d:
        w=P(d)
        with codex.open("rb") as f:
            _,m=read_head(f,MAGIC);need(m["version"]==1)
            chunks=[]
            for _ in range(4):
                n=struct.unpack("<Q",exact(f,8))[0];need(n<=LIMIT);chunks.append(exact(f,n))
            need([sha(x) for x in chunks]==m["chunk_sha256"])
            boot=unzip(chunks[0]);need(sha(boot)==m["prior_boot_sha256"])
            a,b=restore_machine(chunks[2],m["machine_mode"]);leaf=restore_leaf(chunks[3],m["leaf_mode"])
            prior=w/"crown.codex"
            with prior.open("xb") as p:
                p.write(chunks[1]);p.write(a);p.write(b);p.write(leaf)
                stream_copy(f,p,m["body_bytes"],m["body_sha256"])
            need(not f.read(1))
        need(sha_file(prior)==m["prior_codex_sha256"] and prior.stat().st_size+len(boot)==m["prior_bytes"])
        (w/"bootstrap.py").write_bytes(boot)
        print("SAVED_CROWN_PREDECESSOR|exact=1|status=PASS",flush=True)
        if only:
            out.mkdir();shutil.copyfile(prior,out/"crown.codex");shutil.copyfile(w/"bootstrap.py",out/"bootstrap.py")
        else:
            subprocess.run([sys.executable,"-I","-B",str(w/"bootstrap.py"),str(prior),str(out.resolve())],check=True)
            need(out.stat().st_size==m["source_bytes"] and sha_file(out)==m["source_sha256"])
            print("SAVED_CROWN_PLAY|"+json.dumps(dict(status="PASS",source_bytes=m["source_bytes"],source_sha256=m["source_sha256"],paid_startup_bytes=P(__file__).stat().st_size+codex.stat().st_size,exact_predecessor=True),sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1:]==["--pack"]:pack()
    else:
        need(len(sys.argv) in (3,4));unwrap(P(sys.argv[1]).resolve(),P(sys.argv[2]).resolve(),len(sys.argv)==4 and sys.argv[3]=="--unwrap-only")
