import struct, sys, hashlib

def parse(path):
    with open(path,'rb') as f:
        d=f.read()
    magic=d[0:8]
    (kernel_size,kernel_addr,ramdisk_size,ramdisk_addr,second_size,second_addr,
     tags_addr,page_size,header_version,os_version)=struct.unpack('<10I', d[8:48])
    name=d[48:64].rstrip(b'\x00').decode('latin1')
    cmdline=d[64:64+512].rstrip(b'\x00').decode('latin1')
    idhash=d[576:576+32]
    extra=d[608:608+1024].rstrip(b'\x00').decode('latin1')
    print(f"=== {path} ===")
    print(f"file_size      = {len(d)}")
    print(f"magic          = {magic}")
    print(f"kernel_size    = {kernel_size}")
    print(f"kernel_addr    = 0x{kernel_addr:08x}")
    print(f"ramdisk_size   = {ramdisk_size}")
    print(f"ramdisk_addr   = 0x{ramdisk_addr:08x}")
    print(f"second_size    = {second_size}")
    print(f"second_addr    = 0x{second_addr:08x}")
    print(f"tags_addr      = 0x{tags_addr:08x}")
    print(f"page_size      = {page_size}")
    print(f"header_version = {header_version}")
    # os_version: 25 bits version, 7 bits patch level? actually top11 version bottom21 patch
    ver = os_version >> 11
    patch = os_version & 0x7ff
    a=(ver>>14)&0x7f; b=(ver>>7)&0x7f; c=ver&0x7f
    yy=(patch>>4)+2000; mm=patch&0xf
    print(f"os_version_raw = 0x{os_version:08x} -> os {a}.{b}.{c}, patch {yy}-{mm:02d}")
    print(f"name           = '{name}'")
    print(f"cmdline        = '{cmdline}'")
    print(f"extra_cmdline  = '{extra}'")
    print(f"id(sha)        = {idhash.hex()}")
    # compute offsets
    def pages(n): return (n+page_size-1)//page_size*page_size
    off=pages(len(d[:0])) # start
    ko=page_size
    ro=ko+pages(kernel_size)
    so=ro+pages(ramdisk_size)
    print(f"kernel_offset  = {ko}")
    print(f"ramdisk_offset = {ro}")
    print(f"second_offset  = {so}")
    kernel=d[ko:ko+kernel_size]
    ramdisk=d[ro:ro+ramdisk_size]
    print(f"kernel_sha1    = {hashlib.sha1(kernel).hexdigest()}")
    print(f"ramdisk_sha1   = {hashlib.sha1(ramdisk).hexdigest()}")
    print(f"ramdisk_magic  = {ramdisk[:6].hex()}")
    print()
    return dict(kernel=kernel,ramdisk=ramdisk,page_size=page_size,cmdline=cmdline,os_version=os_version)

for p in sys.argv[1:]:
    parse(p)
