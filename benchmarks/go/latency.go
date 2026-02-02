package main

import (
    "encoding/csv"
    "fmt"
    "log"
    "math/rand"
    "os"
    "time"
)

func main() {
    dataPath := "joined_full.csv"
    if len(os.Args) > 1 {
        dataPath = os.Args[1]
    }

    fmt.Printf("Loading data from %s...\n", dataPath)
    startLoad := time.Now()
    
    file, err := os.Open(dataPath)
    if err != nil {
        log.Fatal(err)
    }
    defer file.Close()

    reader := csv.NewReader(file)
    // Read header
    _, err = reader.Read()
    if err != nil {
        log.Fatal(err)
    }

    records, err := reader.ReadAll()
    if err != nil {
        log.Fatal(err)
    }

    dniMap := make(map[string]string)
    var keyList []string

    for _, row := range records {
        // documento is idx 0
        if len(row) > 0 && row[0] != "" {
            dniMap[row[0]] = row[8] // phones
            keyList = append(keyList, row[0])
        }
    }
    fmt.Printf("Loaded %d records in %v\n", len(dniMap), time.Since(startLoad))

    fmt.Println("\n=== Go Single Query Latency (Nanoseconds) ===")
    
    // Warmup
    for i := 0; i < 100; i++ {
        _ = dniMap[keyList[0]]
    }

    // Measure
    rng := rand.New(rand.NewSource(time.Now().UnixNano()))
    var totalNs int64
    iterations := 10

    for i := 1; i <= iterations; i++ {
        idx := rng.Intn(len(keyList))
        key := keyList[idx]

        start := time.Now()
        val, ok := dniMap[key]
        elapsed := time.Since(start)

        // Prevent optimization
        if !ok { val = "" }
        _ = val

        ns := elapsed.Nanoseconds()
        totalNs += ns
        fmt.Printf("Query #%d: Key=%s -> Found? %v -> Time: %d ns\n", i, key, ok, ns)
    }

    fmt.Printf("Average Latency: %d ns\n", totalNs/int64(iterations))
}
