#!/usr/bin/env python3
"""Construction only: preserve exact legacy body wire and regenerate its key."""
import json,lzma,pathlib,shutil,sys
import regenerative as r
P=pathlib.Path
old=P("legacy");prior=P("research-root")
receipt=json.loads(P("legacy-receipt/RESULT.json").read_text())
assert receipt["status"]=="ENCODED" and receipt["arm"]=="WA"
assert r.sha(old/"bootstrap.py")==receipt["bootstrap_sha256"] and r.sha(old/"crown.codex")==receipt["codex_sha256"]
assert sum(p.stat().st_size for p in old.iterdir())==receipt["paid_startup_bytes"]
w=P("work");w.mkdir();orig=w/"legacy";orig.mkdir();m=r.unpack(old/"crown.codex",orig,r.LEGACY)
assert m["arm"]=="WA" and m["source_bytes"]==receipt["source_bytes"] and m["source_sha256"]==receipt["source_sha256"]
if m["source_bytes"]==1000000000:assert m["source_sha256"]==r.SOURCE
exp=r.derive(prior/"bootstrap.py",prior/"crown2.codex",w)
assert r.sha(exp/"checkpoint")==m["engine_sha256"] and r.sha(exp/"key")==m["key_sha256"]
# Compare exact raw key against its original paid expanded compressed form.
r.inflate(orig/"key.xz",w/"old.key",33554432,m["key_sha256"])
assert r.sha(w/"old.key")==r.sha(exp/"key")
for a,b in ((prior/"bootstrap.py",w/"root-bootstrap"),(prior/"crown2.codex",w/"root-codex"),(orig/"body.wire",w/"body.wire"),(orig/"engine.xz",w/"engine.xz")):shutil.copyfile(a,b)
with lzma.open(w/"counter.xz","wb",preset=6) as f, (exp/"counter").open("rb") as src:shutil.copyfileobj(src,f)
r.dense_to_leaf(exp/"WA.counts",w/"joint.xz")
r.leaf_to_dense(w/"joint.xz",w/"roundtrip.counts")
assert r.sha(w/"roundtrip.counts")==r.sha(exp/"WA.counts")
rows=[]
for mode,names in (("inherit",["root-bootstrap","root-codex","body.wire"]),("joint",["engine.xz","counter.xz","joint.xz","body.wire"])):
    p=P("candidate-"+mode);p.mkdir()
    shutil.copyfile("regenerative.py",p/"bootstrap.py")
    meta={k:m[k] for k in ("source_bytes","source_sha256","engine_bytes","engine_sha256","key_bytes","key_sha256")}
    meta.update(version=1,mode=mode,counter_bytes=(exp/"counter").stat().st_size,counter_sha256=r.sha(exp/"counter"),joint_counts_sha256=r.sha(exp/"WA.counts"))
    r.pack(p/"crown.codex",meta,[w/name for name in names])
    paid=sum(x.stat().st_size for x in p.iterdir())
    rows.append(dict(mode=mode,paid_startup_bytes=paid,bootstrap_sha256=r.sha(p/"bootstrap.py"),codex_sha256=r.sha(p/"crown.codex"),source_bytes=m["source_bytes"],source_sha256=m["source_sha256"],body_wire_sha256=r.sha(w/"body.wire"),body_wire_bytes=(w/"body.wire").stat().st_size,baseline_paid_bytes=receipt["paid_startup_bytes"],saved_bytes=receipt["paid_startup_bytes"]-paid,full_prior_root_retained=mode=="inherit"))
    print("REGEN_FREEZE|"+json.dumps(rows[-1],sort_keys=True),flush=True)
P("recipe-receipt").mkdir();P("recipe-receipt/RESULT.json").write_text(json.dumps(dict(status="FROZEN",rows=rows,legacy=receipt),sort_keys=True,indent=2)+"\n")
shutil.rmtree(w)
