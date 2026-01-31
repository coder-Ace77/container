import os
import sys
import shutil
import tarfile
import urllib.request
import datetime
from utils import run_command

IMAGE_REGISTRY = {
    "alpine": "https://dl-cdn.alpinelinux.org/alpine/v3.20/releases/x86_64/alpine-minirootfs-3.20.0-x86_64.tar.gz",
    "base-ubuntu": "https://cdimage.ubuntu.com/ubuntu-base/releases/22.04/release/ubuntu-base-22.04-base-amd64.tar.gz",
    "base-ark": "https://geo.mirror.pkgbuild.com/iso/latest/archlinux-bootstrap-x86_64.tar.gz"
}

def pull_image(image_name):
    if image_name not in IMAGE_REGISTRY:
        print(f"[-] Error: Unknown image '{image_name}'. Available: {', '.join(IMAGE_REGISTRY.keys())}")
        sys.exit(1)

    image_dir = os.path.join("images", image_name)
    
    if os.path.exists(image_dir):
        print(f"[*] Image '{image_name}' already exists.")
        sys.exit(0)
    
    print(f"[*] Pulling image '{image_name}'...")
    url = IMAGE_REGISTRY[image_name]
    tar_path = f"{image_name}.tar.gz"
    
    try:
        print(f"  -> Downloading {url}...")
        urllib.request.urlretrieve(url, tar_path)
        
        print("  -> Extracting...")
        os.makedirs(image_dir)
        
        # Handle tar extraction
        try:
            with tarfile.open(tar_path, "r:gz") as tar:
                # Security: some tars might have absolute paths or ..
                tar.extractall(path=image_dir)
        except tarfile.ReadError:
            # Fallback if python tarfile fails on some formats or zstd (though extensions say gz)
             run_command(f"tar -xzf {tar_path} -C {image_dir}")

        # Post-extraction cleanup for Arch Linux (base-ark)
        if image_name == "base-ark":
             arch_subdir = os.path.join(image_dir, "root.x86_64")
             if os.path.exists(arch_subdir):
                 print("  -> Adjusting Arch Linux directory structure...")
                 for item in os.listdir(arch_subdir):
                     shutil.move(os.path.join(arch_subdir, item), image_dir)
                 os.rmdir(arch_subdir)

        os.remove(tar_path)
        print(f"[+] Image '{image_name}' ready in {image_dir}")
        
    except Exception as e:
        print(f"[-] Error pulling image: {e}")
        if os.path.exists(image_dir): shutil.rmtree(image_dir)
        if os.path.exists(tar_path): os.remove(tar_path)
        sys.exit(1)

def list_images():
    print(f"{'IMAGE':<20} | {'SIZE':<10} | {'CREATED'}")
    print("-" * 50)
    
    images_dir = "images"
    if not os.path.exists(images_dir):
        return

    for img in os.listdir(images_dir):
        path = os.path.join(images_dir, img)
        if os.path.isdir(path):
            total_size = 0
            for dirpath, dirnames, filenames in os.walk(path):
                for f in filenames:
                    fp = os.path.join(dirpath, f)
                    if not os.path.islink(fp):
                        total_size += os.path.getsize(fp)
            
            size_mb = f"{total_size / (1024*1024):.1f}MB"
            created = datetime.datetime.fromtimestamp(os.path.getctime(path)).strftime("%Y-%m-%d %H:%M")
            print(f"{img:<20} | {size_mb:<10} | {created}")

def remove_image(image_name):
    image_dir = os.path.join("images", image_name)
    if not os.path.exists(image_dir):
        print(f"[-] Image '{image_name}' not found.")
        return
    
    print(f"[*] Removing image '{image_name}'...")
    try:
        shutil.rmtree(image_dir)
        print(f"[+] Removed '{image_name}'")
    except Exception as e:
        print(f"[-] Error removing image: {e}")

def remove_all_images():
    images_dir = "images"
    if not os.path.exists(images_dir):
        return
        
    for img in os.listdir(images_dir):
        remove_image(img)
