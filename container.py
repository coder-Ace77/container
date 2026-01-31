import sys
import os
import image_ops
import container_ops
import build

def main():
    if len(sys.argv) < 2:
        print("Usage: sudo python3 container.py <command> [args...]")
        print("Commands:")
        print("  -- Images --")
        print("  pull <image>               Download an image (alpine, base-ubuntu, base-ark)")
        print("  images                     List downloaded images")
        print("  rmi <image> | -a           Remove an image or all images (-a)")
        print("  build <dir> -t <image>     Build an image from a Containerfile")
        print("")
        print("  -- Containers --")
        print("  run <image|id> [cmd]       Run a new or existing container")
        print("    --name <name>            Assign a name to the container")
        print("  list                       List all containers")
        print("  rm <id> | -a               Remove a container or all containers (-a)")
        sys.exit(1)

    command = sys.argv[1]
    
    if command == "pull":
        if len(sys.argv) < 3:
            print("Usage: sudo python3 container.py pull <image_name>")
            sys.exit(1)
        image_name = sys.argv[2]
        image_ops.pull_image(image_name)

    elif command == "images":
        image_ops.list_images()

    elif command == "rmi":
        if len(sys.argv) < 3:
            print("Usage: sudo python3 container.py rmi <image_name> | -a")
            sys.exit(1)
        target = sys.argv[2]
        if target == "-a":
            image_ops.remove_all_images()
        else:
            image_ops.remove_image(target)

    elif command == "build":
        if len(sys.argv) < 4:
            print("Usage: sudo python3 container.py build <dir> -t <image_name>")
            sys.exit(1)
        
        context_dir = sys.argv[2]
        try:
             t_index = sys.argv.index("-t")
             image_name = sys.argv[t_index + 1]
        except (ValueError, IndexError):
             print("Usage: sudo python3 container.py build <dir> -t <image_name>")
             sys.exit(1)

        build.build_image(context_dir, image_name)

    # --- CONTAINER COMMANDS ---
    elif command == "list":
        container_ops.list_containers()
    
    elif command == "run":
        if len(sys.argv) < 3:
            print("Usage: sudo python3 container.py run <image_or_name> [program] [--name <alias>]")
            sys.exit(1)
        
        target = sys.argv[2] 
        
        # Parse arguments manually
        args_start_idx = 3
        alias_name = None
        final_cmd_args = []
        
        temp_args = sys.argv[3:]
        i = 0
        while i < len(temp_args):
            if temp_args[i] == "--name":
                if i + 1 < len(temp_args):
                    alias_name = temp_args[i+1]
                    i += 2
                else:
                    print("[-] Error: --name requires an argument")
                    sys.exit(1)
            else:
                final_cmd_args.append(temp_args[i])
                i += 1
        
        container_ops.run_container(target, final_cmd_args, alias_name)

    elif command == "rm":
        if len(sys.argv) < 3:
            print("Usage: sudo python3 container.py rm <container_id> | -a")
            sys.exit(1)
        target = sys.argv[2]
        if target == "-a":
            container_ops.remove_all_containers()
        else:
            container_ops.remove_container(target)

    else:
        print(f"Unknown command: {command}")

if __name__ == "__main__":
    main()
