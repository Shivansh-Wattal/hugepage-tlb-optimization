# Finding where huge pages help

This project speeds up a memory-heavy program on Linux without changing how it works. It uses `perf` to find the memory regions that cause the most TLB misses, then backs only those regions with 2 MB huge pages. The measured run time fell from **12.41 s to 9.94 s**.

```mermaid
flowchart LR
    A["Run the program<br/>under perf"] --> B["Find the regions with<br/>many TLB misses"] --> C["Give those regions<br/>huge pages"] --> D["Run again,<br/>faster"]
    classDef default fill:#DCE9F9,stroke:#2A78D6,color:#1F1F1F
```

| File | Contents |
|---|---|
| [analyze.py](analyze.py) | Records TLB misses with `perf` and writes the list of regions |
| [main.c](main.c) | Reads the list, allocates the huge pages and runs the benchmark |
| [hugepages.txt](hugepages.txt) | The generated list: one 2 MB region per line, as a decimal address |

The benchmark itself is in `memory_utils.o`. That file, its header `memory_utils.h` and the `Makefile` are **not included here**, and the program cannot be built without them.

## The idea

A program uses virtual addresses, and the processor must translate each one to a physical address. The **TLB** is a small, fast cache of recent translations. When a translation is not there (a **TLB miss**), the processor has to look it up in the page tables in memory, which is much slower.

Each TLB entry covers one page. Normal pages are 4 KB and huge pages are 2 MB, so one huge-page entry does the work of 512 normal ones:

```mermaid
flowchart LR
    subgraph small["Normal pages"]
        direction TB
        s1["2 MB of memory"] --> s2["512 pages of 4 KB"] --> s3["Up to 512 TLB entries"]:::bad
    end
    subgraph huge["Huge page"]
        direction TB
        h1["2 MB of memory"] --> h2["1 page of 2 MB"] --> h3["1 TLB entry"]:::good
    end
    small ==> huge
    classDef default fill:#F2F2F0,stroke:#A3A39E,color:#1F1F1F
    classDef bad fill:#F9D0C4,stroke:#B5543A,color:#1F1F1F
    classDef good fill:#C9EBD0,stroke:#2E7D43,color:#1F1F1F
```

Huge pages are a limited resource, so they should go where they help most. The benchmark allows at most 500 of them, which is 1000 MB.

## The workload

The benchmark reserves 8 GB of address space, which is 4096 regions of 2 MB, but it uses that space very unevenly:

```mermaid
flowchart TD
    R["8 GB reserved<br/>4096 regions of 2 MB"] --> H["<b>478 hot regions</b><br/>every 4 KB page is used"]:::hot
    R --> C["<b>3618 cold regions</b><br/>only 4 addresses used in each"]:::cold
    H --> Q["272 million reads<br/>in random order"]
    C --> Q
    classDef default fill:#F2F2F0,stroke:#A3A39E,color:#1F1F1F
    classDef hot fill:#F9D0C4,stroke:#B5543A,color:#1F1F1F
    classDef cold fill:#DCE9F9,stroke:#2A78D6,color:#1F1F1F
```

About 94% of the reads go to the hot regions. Because the order is random, the next address is almost never on a recently used page, so with 4 KB pages most reads miss in the TLB.

The hot regions are chosen at random from the number passed to the program (`SRNO`), so each number needs its own list. The counts here and the included `hugepages.txt` are for one particular number. `analyze.py` has the placeholder `00000`, which must be replaced with a real number from 10000 to 99999.

## How the regions are found

```mermaid
flowchart TD
    A["1. Turn off transparent huge pages<br/>and reserve 512 huge pages"] --> B["2. Start with an empty list"]
    B --> C["3. Record memory accesses<br/>perf mem record"]
    C --> D["4. Keep only user addresses<br/>that missed in the L2 TLB"]
    D --> E["5. Round each address down<br/>to its 2 MB region"]
    E --> F["6. Count the misses per region"]
    F --> G{"More than<br/>3 misses?"}
    G -- yes --> H["Write to hugepages.txt"]:::good
    G -- no --> I["Leave on 4 KB pages"]
    classDef default fill:#F2F2F0,stroke:#A3A39E,color:#1F1F1F
    classDef good fill:#C9EBD0,stroke:#2E7D43,color:#1F1F1F
```

- **Step 1:** transparent huge pages let the kernel choose huge pages by itself, which would hide the effect being measured.
- **Step 2:** if an old list were used during recording, the regions already on huge pages would show few misses and be left out of the new list.
- **Step 5:** rounding clears the low 21 bits of the address, because 2 MB is 2²¹ bytes:

```
address missed     0x2aeefe000
2 MB region        0x2aee00000   = 11523850240 in hugepages.txt
```

`main.c` then calls `allocate_huge_page` for each region in the list, before the benchmark touches the memory.

### Choosing the cutoff

`perf` samples only a small part of the accesses, so the counts are low even for hot regions. In the recorded data, the two groups are still clearly separate:

| | Fewest misses | Most misses |
|---|---|---|
| Hot regions | **4** | 37 |
| Cold regions | 0 | **2** |

A cutoff of 3 falls between them. With a cutoff of 3, the list has 480 entries: all 478 hot regions and 2 others (see [Limitations](#limitations)).

## Results

| | Before | After | Change |
|---|---|---|---|
| Run time | 12.41 s | 9.94 s | **1.248× faster** |
| TLB load misses | 314,241,170 | 121,692,563 | 61.27% fewer |
| TLB store misses | 4,901,579 | 2,394,289 | 51.15% fewer |

```mermaid
%%{init: {"themeVariables": {"xyChart": {"plotColorPalette": "#2A78D6"}}}}%%
xychart-beta
    title "Run time"
    x-axis ["Before 12.41", "After 9.94"]
    y-axis "Time (s)" 0 --> 14
    bar [12.41, 9.94]
```

```mermaid
%%{init: {"themeVariables": {"xyChart": {"plotColorPalette": "#2A78D6"}}}}%%
xychart-beta
    title "TLB load misses"
    x-axis ["Before 314.2", "After 121.7"]
    y-axis "Millions" 0 --> 350
    bar [314.24, 121.69]
```

```mermaid
%%{init: {"themeVariables": {"xyChart": {"plotColorPalette": "#2A78D6"}}}}%%
xychart-beta
    title "TLB store misses"
    x-axis ["Before 4.90", "After 2.39"]
    y-axis "Millions" 0 --> 6
    bar [4.90, 2.39]
```

### The 10 hottest regions

These charts show the sampled misses in the 10 regions with the most misses, before and after. Both use the same scale.

```mermaid
%%{init: {"themeVariables": {"xyChart": {"plotColorPalette": "#2A78D6"}}}}%%
xychart-beta
    title "Before huge pages"
    x-axis ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]
    y-axis "Sampled misses" 0 --> 600
    bar [518, 128, 37, 34, 34, 33, 31, 29, 28, 28]
```

```mermaid
%%{init: {"themeVariables": {"xyChart": {"plotColorPalette": "#2A78D6"}}}}%%
xychart-beta
    title "After huge pages"
    x-axis ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]
    y-axis "Sampled misses" 0 --> 600
    bar [134, 33, 23, 22, 21, 20, 20, 20, 20, 19]
```

| Rank | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Before | 518 | 128 | 37 | 34 | 34 | 33 | 31 | 29 | 28 | 28 |
| After | 134 | 33 | 23 | 22 | 21 | 20 | 20 | 20 | 20 | 19 |

## Limitations

- **Two entries do not help.** The first two lines of `hugepages.txt` are addresses outside the benchmark's 8 GB, in the libraries or heap of the recorded run. Linux moves these on every run, so each wastes one mapping.
- **The cutoff fits this recording.** A shorter recording or a different sampling rate gives different counts, so check the gap between hot and cold regions again.
- **There is no check against the 500-page limit.** A list longer than that can make the program fail.
- **The list is emptied before recording.** If the recording then fails, run the script again or restore the old file.
