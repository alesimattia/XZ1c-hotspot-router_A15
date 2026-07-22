import struct,sys,os
def extract(path,outbase):
    d=open(path,'rb').read()
    ks,ka,rs,ra,ss,sa,ta,ps,hv,ov=struct.unpack('<10I',d[8:48])
    def pg(n): return (n+ps-1)//ps*ps
    ko=ps; ro=ko+pg(ks)
    kernel=d[ko:ko+ks]; ramdisk=d[ro:ro+rs]
    open(outbase+'.kernel','wb').write(kernel)
    open(outbase+'.ramdisk.gz','wb').write(ramdisk)
    print(outbase,'ok', 'kernel',len(kernel),'ramdisk',len(ramdisk))
extract(sys.argv[1],sys.argv[2])
