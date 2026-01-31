import os
import sys
import uuid
import datetime
import json
import shutil
import linux_utils
from utils import run_command

def run_container(target, command_args=None, alias_name=None):
    container_dir = None
    container_id = None
    is_restart = False
    image_name = None
    
    possible_dir = os.path.join("containers", target)
    if os.path.exists(possible_dir) and os.path.isdir(possible_dir):
        container_id = target
        container_dir = possible_dir
        is_restart = True
    
    if not is_restart:
        image_name = target
        image_path = os.path.abspath(os.path.join("images", image_name))
        
        if not os.path.exists(image_path):
            print(f"[-] Error: Image '{image_name}' not found and no container named '{target}' exists.")
            print("    (Did you forget to pull the image first?)")
            sys.exit(1)
        
        if alias_name:
            container_id = alias_name
            if os.path.exists(os.path.join("containers", container_id)):
                print(f"[-] Error: Container name '{container_id}' already in use.")
                sys.exit(1)
        else:
            container_id = uuid.uuid4().hex[:8]
        
        container_dir = os.path.abspath(os.path.join("containers", container_id))
        
        manifest_path = os.path.join(image_path, "manifest.json")
        entrypoint = None
        if os.path.exists(manifest_path):
            with open(manifest_path, "r") as f:
                m = json.load(f)
                entrypoint = m.get("entrypoint")
        
        config = {
            "id": container_id,
            "image": image_name,
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "status": "created",
            "entrypoint": entrypoint
        }
        
        os.makedirs(container_dir, exist_ok=True)
        with open(os.path.join(container_dir, "config.json"), "w") as f:
            json.dump(config, f)

    with open(os.path.join(container_dir, "config.json"), "r") as f:
        config = json.load(f)
    
    program = None
    args = []
    
    if config.get("entrypoint"):
            program = config["entrypoint"][0]
            args = config["entrypoint"][1:]

    if command_args:
            program = command_args[0]
            args = command_args[1:]
    
    if not program:
        program = "/bin/sh"
        args = []
        
    if args and args[0] != program:
        args.insert(0, program)
    elif not args:
        args = [program]

    if is_restart:
        image_name = config["image"]
        
    image_path = os.path.abspath(os.path.join("images", image_name))
    
    dirs = {
        "lower": image_path,
        "upper": os.path.join(container_dir, "upper"),
        "work": os.path.join(container_dir, "work"),
        "merged": os.path.join(container_dir, "merged")
    }
    
    print(f"[*] {'Restarting' if is_restart else 'Initializing'} Container {container_id}...")
    
    if not is_restart:
        for d in [dirs["upper"], dirs["work"], dirs["merged"]]:
            os.makedirs(d, exist_ok=True)
    
    config["status"] = "running"
    with open(os.path.join(container_dir, "config.json"), "w") as f:
        json.dump(config, f)

    run_command(f"umount {dirs['merged']} 2>/dev/null") 
    
    print(f"[*] Mounting OverlayFS (Image: {image_name})...")
    mount_opts = f"lowerdir={dirs['lower']},upperdir={dirs['upper']},workdir={dirs['work']}"
    try:
        linux_utils.mount("overlay", dirs["merged"], "overlay", 0, mount_opts)
    except OSError as e:
        print(f"[-] Error mounting OverlayFS: {e}")
        sys.exit(1)

    CGROUP_DIR = f"/sys/fs/cgroup/demo-container-{container_id}"

    print(f"[*] Parent Process (PID: {os.getpid()})")
    
    p2c_r, p2c_w = os.pipe()
    shim_r, shim_w = os.pipe()

    shim_pid = os.fork()

    if shim_pid == 0:
        os.close(p2c_w) 
        os.close(shim_r) 
        
        try:
            print("[*] [Shim] Unsharing namespaces...")
            linux_utils.unshare(
                linux_utils.CLONE_NEWUTS | 
                linux_utils.CLONE_NEWPID | 
                linux_utils.CLONE_NEWNS |
                linux_utils.CLONE_NEWNET
            )
        except OSError as e:
            print(f"[-] [Shim] Error unsharing namespaces: {e}")
            os._exit(1)
            
        container_pid = os.fork()
        
        if container_pid == 0:
            os.close(shim_w) 
            
            print("[*] [Child] Waiting for Network & Cgroups...")
            os.read(p2c_r, 1)
            os.close(p2c_r)
            
            print("[*] [Child] Environment configured. Initializing...")
            print("[*] [Child] Configuring Network...")
            try:
                run_command("ip link set lo up", quiet=False, ignore_errors=False)
                run_command("ip addr add 10.0.0.2/24 dev veth-guest", quiet=False, ignore_errors=False)
                run_command("ip link set veth-guest up", quiet=False, ignore_errors=False)
                run_command("ip route add default via 10.0.0.1", quiet=False, ignore_errors=False)
                
                print("\n--- [Child] Network Diagnostics ---")
                print("1. IP Address:")
                run_command("ip addr", quiet=False, ignore_errors=True)
                print("2. Routing Table:")
                run_command("ip route", quiet=False, ignore_errors=True)
                print("3. Testing Gateway Connectivity:")
                run_command("ping -c 1 10.0.0.1", quiet=False, ignore_errors=True)
                print("4. Testing Public IP (8.8.8.8):")
                run_command("ping -c 1 8.8.8.8", quiet=False, ignore_errors=True)
                print("-----------------------------------\n")
                
            except Exception as e:
                print(f"[-] [Child] Network configuration failed: {e}")
                sys.exit(1)

            linux_utils.sethostname(f"container-{container_id}")

            print("[*] [Child] Setting up DNS...")
            try:
                resolv_path = os.path.join(dirs["merged"], "etc", "resolv.conf")
                with open(resolv_path, "w") as f:
                    f.write("nameserver 8.8.8.8\n")
            except Exception as e:
                print(f"[-] [Child] Warning: Could not setup DNS: {e}")

            print("[*] [Child] Entering Filesystem Jail...")
            try:
                os.chroot(dirs["merged"])
                os.chdir("/")
            except Exception as e:
                print(f"[-] Error during chroot: {e}")
                sys.exit(1)

            print("[*] [Child] Mounting /proc...")
            try:
                linux_utils.mount("proc", "/proc", "proc", 0, None)
            except OSError as e:
                pass

            print(f"[*] [Child] Executing {program} ({args})...")
            try:
                os.execvp(program, args)
            except Exception as e:
                print(f"[-] Error: {e}")
                sys.exit(1)
        
        else:
            os.close(p2c_r) 
                        
            os.write(shim_w, str(container_pid).encode())
            os.close(shim_w)
            
            os.waitpid(container_pid, 0)
            os._exit(0)

    else:
        os.close(p2c_r)  # Parent writes to Container
        os.close(shim_w) # Parent reads from Shim

        print("[*] [Parent] Waiting for Shim to create Container...")
        pid_data = os.read(shim_r, 16)
        os.close(shim_r)
        
        if not pid_data:
            print("[-] [Parent] Error: Shim died unexpectedly.")
            sys.exit(1)
            
        real_container_pid = int(pid_data.decode())
        print(f"[*] [Parent] Container PID is {real_container_pid}")

        try:
            print(f"[*] [Parent] Setting up Network for PID {real_container_pid}...")
            
            run_command("ip link delete veth-host", quiet=True) 
            run_command("ip link add veth-host type veth peer name veth-guest", quiet=False, ignore_errors=False)
            run_command("ip link set veth-host up", quiet=False, ignore_errors=False)
            run_command("ip addr add 10.0.0.1/24 dev veth-host", quiet=False, ignore_errors=False)
            
            run_command(f"ip link set veth-guest netns {real_container_pid}", quiet=False, ignore_errors=False)

            run_command("sysctl -w net.ipv4.ip_forward=1", quiet=False, ignore_errors=False)
            run_command("iptables -t nat -A POSTROUTING -s 10.0.0.0/24 -j MASQUERADE", quiet=False, ignore_errors=False)
            run_command("iptables -I FORWARD 1 -i veth-host -j ACCEPT", quiet=False, ignore_errors=False)
            run_command("iptables -I FORWARD 1 -o veth-host -j ACCEPT", quiet=False, ignore_errors=False)

            if not os.path.exists(CGROUP_DIR):
                os.makedirs(CGROUP_DIR)
            with open(os.path.join(CGROUP_DIR, "cgroup.procs"), "w") as f:
                f.write(str(real_container_pid))
            limit_bytes = 100 * 1024 * 1024
            with open(os.path.join(CGROUP_DIR, "memory.max"), "w") as f:
                f.write(str(limit_bytes))
            
        except Exception as e:
            print(f"[-] [Parent] Error setting up resources: {e}")
        
        # Signal Container to Start
        os.write(p2c_w, b'1')
        os.close(p2c_w)
        
        # Wait for SHIM (which waits for Container)
        _, status = os.waitpid(shim_pid, 0)
        print(f"[*] [Parent] Container exited (via Shim status: {status})")

        # Cleanup
        print("[*] [Parent] Cleaning up...")
        try:
            os.rmdir(CGROUP_DIR)
        except: pass
        try:
            run_command("ip link delete veth-host")
        except OSError:
            pass 
        run_command("iptables -t nat -D POSTROUTING -s 10.0.0.0/24 -j MASQUERADE")
        run_command("iptables -D FORWARD -i veth-host -j ACCEPT")
        run_command("iptables -D FORWARD -o veth-host -j ACCEPT")
        
        print("[*] [Parent] Unmounting...")
        run_command(f"umount {dirs['merged']}")
        
        config["status"] = "stopped"
        with open(os.path.join(container_dir, "config.json"), "w") as f:
            json.dump(config, f)
        
        print(f"[*] Container {container_id} stopped.")

def list_containers():
    print(f"{'ID/NAME':<20} | {'IMAGE':<15} | {'STATUS':<10} | {'CREATED'}")
    print("-" * 65)
    
    containers_dir = "containers"
    if not os.path.exists(containers_dir):
        os.makedirs(containers_dir)
        
    for cid in os.listdir(containers_dir):
        config_path = os.path.join(containers_dir, cid, "config.json")
        if os.path.exists(config_path):
            try:
                with open(config_path, "r") as f:
                    conf = json.load(f)
                    name = conf.get("id", cid)
                    image = conf.get("image", "?")
                    status = conf.get("status", "unknown")
                    created = conf.get("created_at", "?")
                    print(f"{name:<20} | {image:<15} | {status:<10} | {created}")
            except:
                pass

def remove_container(container_id):
    container_dir = os.path.join("containers", container_id)
    if not os.path.exists(container_dir):
        print(f"[-] Container '{container_id}' not found.")
        return

    print(f"[*] Removing container '{container_id}'...")
    merged = os.path.join(container_dir, "merged")
    if os.path.exists(merged):
        run_command(f"sudo umount {merged} 2>/dev/null")
        
    try:
        shutil.rmtree(container_dir)
        print(f"[+] Removed '{container_id}'")
    except Exception as e:
        print(f"[-] Error removing container: {e}")

def remove_all_containers():
    containers_dir = "containers"
    if not os.path.exists(containers_dir):
        return
        
    for cid in os.listdir(containers_dir):
        remove_container(cid)
