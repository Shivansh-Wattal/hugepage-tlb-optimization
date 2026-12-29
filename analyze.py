from collections import Counter
import subprocess

### a 2MB region gets a huge page if it has more sampled TLB misses than this
MISS_CUTOFF = 3

### function to run a command
def run_command(command, shell=False):
    subprocess.run(command,shell=shell,check=True)

### function to filter tlb miss 
def tlb_miss_addresses(input_file, output_file):
    tlb_addresses = []
    
    with open(input_file, 'r') as file:
        for line in file:
            # Check if the line contains "TLB L2 miss"
            if "TLB L2 miss" in line:
                # Split the line by whitespace and get the first field as address
                parts = line.strip().split()
                if parts:
                    address = parts[0]
                    if not address.lower().startswith('ffff'):
                        tlb_addresses.append(address)
    
    # Write the extracted addresses to output file
    with open(output_file, 'w') as file:
        for addr in tlb_addresses:
            file.write(addr + '\n')

### function to sort and count frequency of the addresses
def count_and_sort(input_file,output_file):
    #read
    with open(input_file, 'r') as file:
        addresses = [line.strip() for line in file if line.strip()]
    #count
    addr_freq = Counter(addresses)
    #sort
    sorted_addr = sorted(addr_freq.items(), key = lambda x: x[1], reverse=True)
    #write
    with open(output_file, 'w') as file:
        for addr, count in sorted_addr:
            file.write(f"{addr} , {count}\n")

### function to get the base addresses
def base_addresses(input_file,output_file):
    page_size = 2* 1024 * 1024
    base_addrs = {}
    with open (input_file, 'r') as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            parts = line.split(',')
            if len(parts)!=2:
                continue
            addr_str,freq_str = parts[0].strip(),parts[1].strip()
            addr_int = int(addr_str,16)
            freq = int(freq_str)
            base_addr = addr_int & ~(page_size-1)
            base_addrs[base_addr] = base_addrs.get(base_addr,0) + freq


    with open(output_file, 'w') as file:
        for addr, total_freq in sorted(base_addrs.items(),key=lambda x: x[1], reverse=True):
            if total_freq>MISS_CUTOFF:
                file.write(f"{addr}\n")

### step 1 - turn off THP
run_command("echo never | sudo tee /sys/kernel/mm/transparent_hugepage/enabled > temp_output.txt 2>&1",True)
run_command("echo never | sudo tee /sys/kernel/mm/transparent_hugepage/defrag > temp_output.txt 2>&1",True)

### step 2 - set the no. of hugepages that can be allocated
run_command(["sudo sysctl -w vm.nr_hugepages=512 > temp_output.txt 2>&1"],shell=True)

### step 3 - record perf data
# replace 00000 with a real 5-digit SRNO (10000 to 99999), the benchmark rejects 00000
# start from an empty list : main needs the file to exist, and an old list would hide regions that already have huge pages
open("hugepages.txt", "w").close()
run_command(["sudo perf mem record make all SRNO=00000 > temp_output.txt 2>&1"],shell=True)

### step 4 - store perf data 
with open("data.txt", "w") as file:
    subprocess.run(["sudo", "perf", "script", "-F", "addr,data_src"], stdout=file)

### step 5 - generate the hugepages
tlb_miss_addresses("data.txt","addresses.txt")
count_and_sort("addresses.txt","sorted_addresses.txt")
base_addresses("sorted_addresses.txt","hugepages.txt")

### step 6 - turn on THP
# run_command("echo always | sudo tee /sys/kernel/mm/transparent_hugepage/enabled > temp_output.txt 2>&1",True)
# run_command("echo always | sudo tee /sys/kernel/mm/transparent_hugepage/defrag > temp_output.txt 2>&1",True)

### step 7 - remove the extra files generated 
run_command(["rm", "data.txt"])
run_command(["rm", "addresses.txt"])
run_command(["rm", "sorted_addresses.txt"])
run_command(["rm", "temp_output.txt"])
























