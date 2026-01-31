import ctypes
import os

libc = ctypes.CDLL('libc.so.6', use_errno=True)

CLONE_NEWUTS = 0x04000000
CLONE_NEWPID = 0x20000000
CLONE_NEWNS = 0x00020000
CLONE_NEWNET = 0x40000000

def unshare(flags):
    libc.unshare.argtypes = [ctypes.c_int]
    libc.unshare.restype = ctypes.c_int

    result = libc.unshare(flags)
    
    if result == -1:
        errno = ctypes.get_errno()
        raise OSError(errno, os.strerror(errno))

def sethostname(name):
    libc.sethostname.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    libc.sethostname.restype = ctypes.c_int
    name_bytes = name.encode('utf-8')
    
    result = libc.sethostname(name_bytes, len(name_bytes))
    
    if result == -1:
        errno = ctypes.get_errno()
        raise OSError(errno, os.strerror(errno))


def mount(source, target, filesystemtype, flags, data):
    libc.mount.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p]
    libc.mount.restype = ctypes.c_int
    
    source_b = source.encode('utf-8') if source else None
    target_b = target.encode('utf-8')
    fstype_b = filesystemtype.encode('utf-8') if filesystemtype else None
    data_b = data.encode('utf-8') if data else None
    
    result = libc.mount(source_b, target_b, fstype_b, flags, data_b)
    
    if result == -1:
        errno = ctypes.get_errno()
        raise OSError(errno, os.strerror(errno))
