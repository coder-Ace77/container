import os
import sys
import shutil
import json
import linux_utils
from utils import run_command, sha256_hash

def build_image(context_dir, image_name):
    dockerfile_path = os.path.join(context_dir, "Containerfile")
    if not os.path.exists(dockerfile_path):
        dockerfile_path = os.path.join(context_dir, "Dockerfile")
        if not os.path.exists(dockerfile_path):
            print("[-] Error: No Containerfile or Dockerfile found.")
            sys.exit(1)
    
    print(f"[*] Building image '{image_name}' from {dockerfile_path}...")
    
    image_dir = os.path.join("images", image_name)
    if os.path.exists(image_dir):
        print(f"[*] Removing existing image '{image_name}'...")
        run_command(f"sudo umount -R {image_dir} 2>/dev/null")
        run_command(f"rm -rf {image_dir}") # Rebuild from scratch
    layers_dir = "layers"
    if not os.path.exists(layers_dir):
        os.makedirs(layers_dir)
        
    parent_hash = None
    manifest = {}

    with open(dockerfile_path, "r") as f:
        for line in f:
            parts = line.strip().split()
            if not parts: continue
            
            instruction = parts[0].upper()
            arguments = parts[1:]
            
            if instruction == "FROM":
                base_image = arguments[0]
                base_image_dir = os.path.join("images", base_image)
                if not os.path.exists(base_image_dir):
                    print(f"[-] Error: Base image '{base_image}' not found.")
                    sys.exit(1)
                
                step_hash = sha256_hash(f"FROM:{base_image}")
                parent_hash = step_hash
                target_layer_dir = os.path.join(layers_dir, step_hash)
                
                if os.path.exists(target_layer_dir):
                    print(f"  -> Using cache for FROM {base_image} ({step_hash[:8]})")
                else:
                    print(f"  -> FROM {base_image} (Copying layers...)", flush=True)
                    run_command(f"cp -a {base_image_dir} {target_layer_dir}")
            
            elif instruction == "RUN":
                cmd_string = " ".join(arguments)
                step_hash = sha256_hash(f"RUN:{parent_hash}:{cmd_string}")
                target_layer_dir = os.path.join(layers_dir, step_hash)
                
                if os.path.exists(target_layer_dir):
                    print(f"  -> Using cache for RUN {cmd_string} ({step_hash[:8]})")
                    parent_hash = step_hash
                    continue

                print(f"  -> RUN {cmd_string} (Hash: {step_hash[:8]})", flush=True)
                
                if os.path.exists(target_layer_dir):
                    shutil.rmtree(target_layer_dir)
                
                parent_layer_dir = os.path.join(layers_dir, parent_hash)
                run_command(f"cp -a {parent_layer_dir} {target_layer_dir}")
                
                p1_r, p1_w = os.pipe()
                p2_r, p2_w = os.pipe()

                child_pid = os.fork()

                if child_pid == 0:
                    os.close(p1_r)
                    os.close(p2_w)
                    
                    try:
                        linux_utils.unshare(
                            linux_utils.CLONE_NEWUTS | linux_utils.CLONE_NEWPID | 
                            linux_utils.CLONE_NEWNS | linux_utils.CLONE_NEWNET
                        )
                    except OSError as e:
                        print(f"[-] Error unsharing: {e}")
                        os._exit(1)
                    
                    os.write(p1_w, b'1')
                    os.close(p1_w)
                    
                    os.read(p2_r, 1)
                    os.close(p2_r)
                    
                    grandchild_pid = os.fork()
                    
                    if grandchild_pid == 0:
                        run_command("ip link set lo up")
                        run_command("ip addr add 10.0.0.2/24 dev veth-guest")
                        run_command("ip link set veth-guest up")
                        run_command("ip route add default via 10.0.0.1")
                        linux_utils.sethostname("build-container")
                        run_command("mount --make-rprivate /")
                        
                        try:
                            with open(os.path.join(target_layer_dir, "etc", "resolv.conf"), "w") as dns:
                                dns.write("nameserver 8.8.8.8\n")
                        except: pass

                        if not os.path.exists(os.path.join(target_layer_dir, "proc")):
                            os.makedirs(os.path.join(target_layer_dir, "proc"))

                        os.chroot(target_layer_dir)
                        os.chdir("/")
                        linux_utils.mount("proc", "/proc", "proc", 0, None)
                        
                        print(f"     [Exec] {cmd_string}", flush=True)
                        try:
                            os.execvp("/bin/sh", ["/bin/sh", "-c", cmd_string])
                        except Exception as e:
                            print(f"[-] Build Step Failed: {e}")
                            os._exit(1)
                    else:
                        _, status = os.waitpid(grandchild_pid, 0)
                        os._exit(os.WEXITSTATUS(status))
                else:
                    os.close(p1_w)
                    os.close(p2_r)
                    os.read(p1_r, 1)
                    os.close(p1_r)
                    
                    try:
                        run_command("ip link delete veth-host")
                        run_command("ip link add veth-host type veth peer name veth-guest")
                        run_command("ip link set veth-host up")
                        run_command("ip addr add 10.0.0.1/24 dev veth-host")
                        run_command(f"ip link set veth-guest netns {child_pid}")
                        run_command("sysctl -w net.ipv4.ip_forward=1")
                        run_command("iptables -t nat -A POSTROUTING -s 10.0.0.0/24 -j MASQUERADE")
                        run_command("iptables -I FORWARD 1 -i veth-host -j ACCEPT")
                        run_command("iptables -I FORWARD 1 -o veth-host -j ACCEPT")
                    except: pass

                    os.write(p2_w, b'1')
                    os.close(p2_w)
                    
                    _, status = os.waitpid(child_pid, 0)
                    run_command("iptables -t nat -D POSTROUTING -s 10.0.0.0/24 -j MASQUERADE")
                    run_command("iptables -D FORWARD -i veth-host -j ACCEPT")
                    run_command("iptables -D FORWARD -o veth-host -j ACCEPT")
                    run_command("ip link delete veth-host")
                    
                    if os.WEXITSTATUS(status) != 0:
                        print("[-] Build failed during RUN step.")
                        sys.exit(1)
                        
                parent_hash = step_hash

            elif instruction == "ENTRYPOINT":
                entrypoint_cmd = [arg.strip('"\'') for arg in arguments]
                print(f"  -> ENTRYPOINT {entrypoint_cmd}")
                manifest["entrypoint"] = entrypoint_cmd
    
    if parent_hash:
        final_layer_dir = os.path.join(layers_dir, parent_hash)
        if os.path.exists(image_dir):
            run_command(f"sudo umount -R {image_dir} 2>/dev/null")
            run_command(f"rm -rf {image_dir}")
        
        print(f"[*] Finalizing image '{image_name}' from layer {parent_hash[:8]}...")
        run_command(f"cp -a {final_layer_dir} {image_dir}")
        
        with open(os.path.join(image_dir, "manifest.json"), "w") as f:
            json.dump(manifest, f)
        print(f"[+] Successfully built image '{image_name}'")
    else:
        print("[-] Error: Build produced no layers.")
        sys.exit(1)
