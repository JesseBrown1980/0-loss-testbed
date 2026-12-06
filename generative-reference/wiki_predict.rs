#![forbid(unsafe_code)]
#![deny(clippy::float_arithmetic)]
// Research adapter: original P/R/G/D LUTs are frozen externally; this is a new
// causal predictive test, not a claim of the original trained GNN forward pass.
use std::{collections::{HashMap,HashSet},env,fs};
const TRAIN:usize=131_072;
const VALID:usize=131_072;
const C:usize=64*64*64;
type Lut=[u8;768];
fn key(l:&Lut,p:&[u8])->usize{
    (usize::from(l[usize::from(p[0])]>>2)<<12)
    |(usize::from(l[256+usize::from(p[1])]>>2)<<6)
    |usize::from(l[512+usize::from(p[2])]>>2)
}
fn identity()->Lut{std::array::from_fn(|i|(i%256) as u8)}
fn fit(l:&Lut,b:&[u8])->Vec<u8>{
    let mut pairs=HashMap::<u32,u32>::new();
    for w in b.windows(4){
        let k=((key(l,w) as u32)<<8)|u32::from(w[3]);
        *pairs.entry(k).or_default()+=1;
    }
    let mut count=vec![0u32;C];
    let mut pred=vec![b' ';C];
    for (k,n) in pairs{
        let ctx=(k>>8) as usize;let v=k as u8;
        if n>count[ctx] || (n==count[ctx] && v<pred[ctx]){
            count[ctx]=n;pred[ctx]=v;
        }
    }
    pred
}
fn score(l:&Lut,m:&[u8],b:&[u8])->usize{
    b.windows(4).filter(|w|m[key(l,w)]==w[3]).count()
}
fn transform(l:&Lut,m:&[u8],b:&[u8],decode:bool)->Vec<u8>{
    let mut out=Vec::with_capacity(b.len());
    for (i,&x) in b.iter().enumerate(){
        let p=if i<3{0}else if decode{m[key(l,&out[i-3..i])]}else{m[key(l,&b[i-3..i])]};
        out.push(x^p);
    }
    out
}
fn main(){
    let a:Vec<String>=env::args().collect();
    match a[1].as_str(){
        "freeze"=>{
            let bank=fs::read(&a[2]).unwrap();
            assert!(bank.len()==256*768 || bank.len()==4096*768);
            let b=fs::read(&a[3]).unwrap();
            assert!(b.len()>TRAIN+VALID);
            let valid=&b[TRAIN-3..TRAIN+VALID];
            let mut best=0;let mut best_id=0;
            let mut best_l=identity();
            let mut best_m=fit(&best_l,&b[..TRAIN]);
            let baseline=score(&best_l,&best_m,valid);
            let mut seen=HashSet::new();
            for (i,g) in bank.chunks_exact(768).enumerate(){
                let l:Lut=g.try_into().unwrap();
                // Deduplicate only identical voxel-address functions.
                let voxel_lut=l.map(|v|v>>2);
                if !seen.insert(voxel_lut){continue;}
                let m=fit(&l,&b[..TRAIN]);
                let s=score(&l,&m,valid);
                if s>best{best=s;best_id=i;best_l=l;best_m=m;}
            }
            println!("GLYPH_CENSUS|composed={}|distinct_voxel_functions={}|json=0",bank.len()/768,seen.len());
            let mode=&a[4];
            if mode=="identity"{best_l=identity();best_m=fit(&best_l,&b[..TRAIN]);}
            else{assert_eq!(mode,"glyph");}
            // Frozen tables only; all source bytes, including training and
            // validation, are encoded as residuals and paid for.
            let mut frozen=best_l.to_vec();frozen.extend_from_slice(&best_m);
            fs::write(&a[5],&frozen).unwrap();
            let residual=transform(&best_l,&best_m,&b,false);
            fs::write(&a[6],residual).unwrap();
            println!("FREEZE|mode={mode}|selected_glyph={best_id}|validation_glyph_hits={best}|validation_identity_hits={baseline}|validation_bytes={VALID}|heldout_hits={}|heldout_bytes={}|source_bytes={}|frozen_bytes={}|json=0",score(&best_l,&best_m,&b[TRAIN+VALID-3..]),b.len()-TRAIN-VALID,b.len(),frozen.len());
        }
        "play"=>{
            let f=fs::read(&a[2]).unwrap();
            assert_eq!(f.len(),768+C);
            let l:Lut=f[..768].try_into().unwrap();
            let r=fs::read(&a[3]).unwrap();
            fs::write(&a[4],transform(&l,&f[768..],&r,true)).unwrap();
        }
        _=>panic!("freeze BANK SOURCE glyph|identity FROZEN RESIDUAL or play FROZEN RESIDUAL OUTPUT"),
    }
}
