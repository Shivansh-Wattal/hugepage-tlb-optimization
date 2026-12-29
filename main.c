#include "memory_utils.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>


int main(int argc, char* argv[]) {
    if (argc != 2) {
        fprintf(stderr, "Usage: %s <5-digit SRNO>\n", argv[0]);
        return 1;
    }

    int srno = atoi(argv[1]);

    // Initialize memory
    memory_init(srno);
    // Do not make changes above
    
    // Make changes here to allocate huge pages to specific addresses
    // You can call allocate_huge_page with the desired addresses or write your own logic
    // Example usage for allocating huge page at address addr
    // allocate_huge_page(addr);

    FILE *file = fopen("hugepages.txt", "r");
    if (!file) {
        perror("Error opening file");
        return 1;
    }
    
    char line[256];
    
    while (fgets(line, sizeof(line), file)) {
        line[strcspn(line, "\n")] = 0;
        
        if (strlen(line) == 0) {
            continue;
        }

        char *comma_pos = strchr(line, ',');
        if (comma_pos) {
            *comma_pos = '\0';  
        }
    
        unsigned long long addr = strtoull(line, NULL, 10);

        allocate_huge_page(addr);
    }
    
    fclose(file);

    // Do not make changes below
    // Benchmark memory
    memory_benchmark();

    return 0;
}
