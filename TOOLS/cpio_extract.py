import sys,os
# Parser cpio newc (magic 070701). Estrae in outdir e stampa elenco.
def parse(cpio_path, outdir, do_extract=True):
    data=open(cpio_path,'rb').read()
    pos=0; entries=[]
    def align4(p): return (p+3)&~3
    while pos+110<=len(data):
        magic=data[pos:pos+6]
        if magic!=b'070701':
            break
        fields=[int(data[pos+6+i*8:pos+6+(i+1)*8],16) for i in range(13)]
        (ino,mode,uid,gid,nlink,mtime,filesize,devmaj,devmin,rdevmaj,rdevmin,namesize,check)=fields
        name=data[pos+110:pos+110+namesize-1].decode('latin1')
        hdr_end=align4(pos+110+namesize)
        filedata=data[hdr_end:hdr_end+filesize]
        pos=align4(hdr_end+filesize)
        if name=='TRAILER!!!':
            break
        entries.append((name,mode,filesize,nlink,mtime,filedata))
        if do_extract:
            ftype=mode & 0o170000
            target=os.path.join(outdir,name)
            if ftype==0o040000: # dir
                os.makedirs(target,exist_ok=True)
            elif ftype==0o120000: # symlink
                os.makedirs(os.path.dirname(target),exist_ok=True)
                try:
                    open(target+'.symlink','w').write(filedata.decode('latin1'))
                except: pass
            elif ftype==0o100000: # regular
                os.makedirs(os.path.dirname(target),exist_ok=True) if os.path.dirname(target) else None
                open(target,'wb').write(filedata)
    return entries

if __name__=='__main__':
    cpio=sys.argv[1]; outdir=sys.argv[2]
    os.makedirs(outdir,exist_ok=True)
    ents=parse(cpio,outdir,do_extract=True)
    listing_path=sys.argv[3] if len(sys.argv)>3 else None
    lines=[]
    for name,mode,fsize,nlink,mtime,fd in ents:
        ftype=mode&0o170000
        t={0o040000:'d',0o120000:'l',0o100000:'-',0o010000:'p',0o020000:'c',0o060000:'b',0o140000:'s'}.get(ftype,'?')
        extra=''
        if ftype==0o120000: extra=' -> '+fd.decode('latin1')
        lines.append(f"{t} {mode&0o7777:04o} {fsize:>9} {name}{extra}")
    out='\n'.join(lines)
    if listing_path:
        open(listing_path,'w').write(out+'\n')
    print(f"{len(ents)} entries")
