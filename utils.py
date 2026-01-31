import subprocess
import hashlib

def sha256_hash(data):
    return hashlib.sha256(data.encode('utf-8')).hexdigest()

def run_command(cmd, quiet=True, ignore_errors=True):
    try:
        if quiet:
            subprocess.check_call(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.check_call(cmd, shell=True)
    except subprocess.CalledProcessError as e:
        if not quiet:
            print(f"Command failed: {cmd}")
            print(f"Error: {e}")
        if not ignore_errors:
            raise e
