package main

import (
	"bufio"
	"encoding/csv"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"log"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"time"
)

type Record struct {
	Documento    string
	RazonSocial  string
	Nombres      string
	Apellidos    string
	Ruc          string
	RazonExcel   string
	NombresExcel string
	ApellidosExcel string
	Phones       string
}

func loadData(filename string) ([]Record, error) {
	file, err := os.Open(filename)
	if err != nil {
		return nil, err
	}
	defer file.Close()

	br := bufio.NewReaderSize(file, 128*1024)
	reader := csv.NewReader(br)
	reader.ReuseRecord = true
	records := make([]Record, 0, 2000000)

	// Skip header
	_, err = reader.Read()
	if err != nil {
		return nil, err
	}

	for {
		row, err := reader.Read()
		if err != nil {
			if err == io.EOF {
				break
			}
			if perr, ok := err.(*csv.ParseError); ok && perr.Err == csv.ErrFieldCount {
				// tolerate ragged rows
				continue
			}
			return nil, err
		}
		rec := Record{
			Documento:      row[0],
			RazonSocial:    row[1],
			Nombres:        row[2],
			Apellidos:      row[3],
			Ruc:            row[4],
			RazonExcel:     row[5],
			NombresExcel:   row[6],
			ApellidosExcel: row[7],
			Phones:         row[8],
		}
		records = append(records, rec)
	}

	return records, nil
}

func buildIndexes(records []Record) (map[string][]int, map[string][]int, map[string][]int) {
	dniIndex := make(map[string][]int)
	rucIndex := make(map[string][]int)
	nameIndex := make(map[string][]int)

	for i, rec := range records {
		// DNI
		dniIndex[rec.Documento] = append(dniIndex[rec.Documento], i)

		// RUC
		if rec.Ruc != "" {
			rucIndex[rec.Ruc] = append(rucIndex[rec.Ruc], i)
		}

		// Names (tokenized)
		nameStr := strings.ToLower(rec.Nombres + " " + rec.Apellidos + " " + rec.NombresExcel + " " + rec.ApellidosExcel)
		for _, token := range strings.Fields(nameStr) {
			nameIndex[token] = append(nameIndex[token], i)
		}
	}

	return dniIndex, rucIndex, nameIndex
}

func searchDNI(index map[string][]int, query string) int {
	return len(index[query])
}

func searchRUC(index map[string][]int, query string) int {
	return len(index[query])
}

func searchName(index map[string][]int, query string) int {
	queryLower := strings.ToLower(query)
	matched := make(map[int]bool)
	for _, token := range strings.Fields(queryLower) {
		for _, row := range index[token] {
			matched[row] = true
		}
	}
	return len(matched)
}

func printMemUsage() {
	var m runtime.MemStats
	runtime.ReadMemStats(&m)
	fmt.Printf("Memory: Alloc=%d KB, TotalAlloc=%d KB, Sys=%d KB, NumGC=%d\n",
		m.Alloc/1024, m.TotalAlloc/1024, m.Sys/1024, m.NumGC)
}

func buildSamples(dniIndex, rucIndex, nameIndex map[string][]int, sampleSize int) ([]string, []string, []string) {
    var sampleDNIs, sampleRUCs, sampleNames []string
    for k := range dniIndex {
        sampleDNIs = append(sampleDNIs, k)
    }
    for k := range rucIndex {
        sampleRUCs = append(sampleRUCs, k)
    }
    for k := range nameIndex {
        sampleNames = append(sampleNames, k)
    }
    if len(sampleDNIs) > sampleSize { sampleDNIs = sampleDNIs[:sampleSize] }
    if len(sampleRUCs) > sampleSize { sampleRUCs = sampleRUCs[:sampleSize] }
    if len(sampleNames) > sampleSize { sampleNames = sampleNames[:sampleSize] }
    return sampleDNIs, sampleRUCs, sampleNames
}

func benchmark(dniIndex, rucIndex, nameIndex map[string][]int, numQueries int, concurrent bool, sampleDNIs, sampleRUCs, sampleNames []string) (int, time.Duration) {
    var wg sync.WaitGroup
    start := time.Now()
    total_results := 0

    if concurrent {
        var mu sync.Mutex
        for i := 0; i < 10; i++ {
            wg.Add(1)
            go func() {
                defer wg.Done()
                local := 0
                for j := 0; j < numQueries/10; j++ {
                    local += searchDNI(dniIndex, sampleDNIs[j%len(sampleDNIs)])
                    local += searchRUC(rucIndex, sampleRUCs[j%len(sampleRUCs)])
                    local += searchName(nameIndex, sampleNames[j%len(sampleNames)])
                }
                mu.Lock()
                total_results += local
                mu.Unlock()
            }()
        }
        wg.Wait()
    } else {
        for j := 0; j < numQueries; j++ {
            total_results += searchDNI(dniIndex, sampleDNIs[j%len(sampleDNIs)])
            total_results += searchRUC(rucIndex, sampleRUCs[j%len(sampleRUCs)])
            total_results += searchName(nameIndex, sampleNames[j%len(sampleNames)])
        }
    }

    elapsed := time.Since(start)
    fmt.Printf("Processed %d queries in %v\n", numQueries*3, elapsed)
    return total_results, elapsed
}

func benchmarkConcurrent(dniIndex, rucIndex, nameIndex map[string][]int, queriesPerWorker int, numWorkers int, sampleDNIs, sampleRUCs, sampleNames []string) (int, time.Duration) {
	var wg sync.WaitGroup
	var mu sync.Mutex
	start := time.Now()

	totalQueries := queriesPerWorker * numWorkers
	base := totalQueries / numWorkers
	extras := totalQueries % numWorkers
	total_results := 0

	for w := 0; w < numWorkers; w++ {
		qcount := base
		if w < extras {
			qcount++
		}
		wg.Add(1)
		go func(qc int) {
			defer wg.Done()
			local := 0
			for j := 0; j < qc; j++ {
				local += searchDNI(dniIndex, sampleDNIs[j%len(sampleDNIs)])
				local += searchRUC(rucIndex, sampleRUCs[j%len(sampleRUCs)])
				local += searchName(nameIndex, sampleNames[j%len(sampleNames)])
			}
			mu.Lock()
			total_results += local
			mu.Unlock()
		}(qcount)
	}

	wg.Wait()
	elapsed := time.Since(start)
	fmt.Printf("Processed %d queries with %d workers in %v\n", totalQueries*3, numWorkers, elapsed)
	return total_results, elapsed
}

func main() {
	// CLI flags
	dataPath := flag.String("data", "joined_full.csv", "Path to joined CSV file")
	queriesPerWorker := flag.Int("queries-per-worker", 1000, "Number of queries per worker")
	workers := flag.Int("workers", 10, "Number of concurrent workers (goroutines)")
	repeats := flag.Int("repeats", 1, "Number of repeats per configuration")
	outDir := flag.String("out-dir", "bench_results/go/smoke", "Output directory for run logs")

	flag.Parse()

	fmt.Printf("[DBG] start main; data=%s queries-per-worker=%d workers=%d repeats=%d\n", *dataPath, *queriesPerWorker, *workers, *repeats)
	fmt.Printf("[DBG] loading data from %s...\n", *dataPath)
	records, err := loadData(*dataPath)
	if err != nil {
		log.Fatalf("loadData failed: %v", err)
	}
	fmt.Printf("[DBG] Loaded %d records\n", len(records))
	printMemUsage()

	fmt.Println("[DBG] Building indexes...")
	dniIndex, rucIndex, nameIndex := buildIndexes(records)
	fmt.Println("[DBG] Indexes built")
	printMemUsage()

	// Prepare deterministic samples
	sampleDNIs, sampleRUCs, sampleNames := buildSamples(dniIndex, rucIndex, nameIndex, 50)
	fmt.Printf("[DBG] samples prepared: dnis=%d rucs=%d names=%d\n", len(sampleDNIs), len(sampleRUCs), len(sampleNames))
	os.MkdirAll(*outDir, 0755)

	for r := 0; r < *repeats; r++ {
		// Sequential
		fmt.Printf("[DBG] Run %d/%d - Benchmarking sequential (%d queries)...\n", r+1, *repeats, *queriesPerWorker)
		totalSeq, elapsedSeq := benchmark(dniIndex, rucIndex, nameIndex, *queriesPerWorker, false, sampleDNIs, sampleRUCs, sampleNames)
		fmt.Printf("[DBG] sequential done: results=%d elapsed=%v\n", totalSeq, elapsedSeq)
		var m runtime.MemStats
		runtime.ReadMemStats(&m)
		peakRssKb := m.Sys / 1024
		outFile := filepath.Join(*outDir, fmt.Sprintf("go_workers%d_queries%d_run%d_sequential.json", *workers, *queriesPerWorker, r+1))
		f, _ := os.Create(outFile)
		enc := json.NewEncoder(f)
		enc.Encode(map[string]interface{}{
			"tool": "go",
			"data": *dataPath,
			"workers": *workers,
			"queries_per_worker": *queriesPerWorker,
			"phase": "sequential",
			"repeat": r+1,
			"elapsed_seconds": elapsedSeq.Seconds(),
			"total_results": totalSeq,
			"peak_rss_kb": peakRssKb,
			"timestamp": time.Now().Unix(),
		})
		f.Close()

		// Concurrent
		fmt.Printf("[DBG] Run %d/%d - Benchmarking concurrent (%d queries per worker, %d workers)...\n", r+1, *repeats, *queriesPerWorker, *workers)
		totalConc, elapsedConc := benchmarkConcurrent(dniIndex, rucIndex, nameIndex, *queriesPerWorker, *workers, sampleDNIs, sampleRUCs, sampleNames)
		fmt.Printf("[DBG] concurrent done: results=%d elapsed=%v\n", totalConc, elapsedConc)
		runtime.ReadMemStats(&m)
		peakRssKb = m.Sys / 1024
		outFile = filepath.Join(*outDir, fmt.Sprintf("go_workers%d_queries%d_run%d_concurrent.json", *workers, *queriesPerWorker, r+1))
		f, _ = os.Create(outFile)
		enc = json.NewEncoder(f)
		enc.Encode(map[string]interface{}{
			"tool": "go",
			"data": *dataPath,
			"workers": *workers,
			"queries_per_worker": *queriesPerWorker,
			"phase": "concurrent",
			"repeat": r+1,
			"elapsed_seconds": elapsedConc.Seconds(),
			"total_results": totalConc,
			"peak_rss_kb": peakRssKb,
			"timestamp": time.Now().Unix(),
		})
		f.Close()
	}
}