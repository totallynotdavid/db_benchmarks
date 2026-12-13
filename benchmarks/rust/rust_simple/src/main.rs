use std::collections::HashMap;
use std::fs::File;
use std::time::Instant;

use std::env;
use std::thread;
use std::sync::{Arc, Mutex};
use serde::Serialize;

#[derive(Serialize)]
struct RunResult {
    tool: String,
    data: String,
    workers: usize,
    queries_per_worker: usize,
    phase: String,
    repeat: usize,
    elapsed_seconds: f64,
    total_results: usize,
}

const READ_BUF_SIZE: usize = 64 * 1024;

fn main() {
    let args: Vec<String> = env::args().collect();
    let mut data_path = "joined_full.csv".to_string();
    let mut queries: usize = 1000;
    let mut workers: usize = 1;
    let mut repeats: usize = 1;
    let mut out_dir = "bench_results/rust/smoke".to_string();

    // very small arg parsing
    let mut i = 1;
    while i < args.len() {
        match args[i].as_str() {
            "--data" => { i += 1; data_path = args[i].clone(); }
            "--queries-per-worker" => { i += 1; queries = args[i].parse().unwrap_or(1000); }
            "--workers" => { i += 1; workers = args[i].parse().unwrap_or(1); }
            "--repeats" => { i += 1; repeats = args[i].parse().unwrap_or(1); }
            "--out-dir" => { i += 1; out_dir = args[i].clone(); }
            _ => {}
        }
        i += 1;
    }

    println!("Loading data from {}...", data_path);
    let records = load_csv_simple(&data_path);
    println!("Loaded {} records", records.len());

    println!("Building indexes...");
    let dni_index = Arc::new(build_simple_index(&records, 0));
    let ruc_index = Arc::new(build_simple_index(&records, 4));
    let name_index = Arc::new(build_name_index(&records, 2));

    // prepare samples
    let sample_size = 50usize;
    let sample_dnis: Vec<String> = dni_index.keys().take(sample_size).cloned().collect();
    let sample_rucs: Vec<String> = ruc_index.keys().take(sample_size).cloned().collect();
    let sample_names: Vec<String> = name_index.keys().take(sample_size).cloned().collect();
    if sample_dnis.is_empty() || sample_names.is_empty() {
        eprintln!("Insufficient sample tokens in indexes; ensure data is loaded and columns are present");
        std::process::exit(2);
    }

    std::fs::create_dir_all(&out_dir).ok();

    for rep in 1..=repeats {
        // allow chunked high-performance mode if requested via env var
        if std::env::var("RUST_MODE").unwrap_or_default() == "chunked" {
            process_chunked(&data_path, workers);
            continue;
        }

        // sequential
        println!("Run {}/{} - sequential {} queries", rep, repeats, queries);
        let start = Instant::now();
        let mut total_seq = 0usize;
        for j in 0..queries {
            let dni = &sample_dnis[j % sample_dnis.len()];
            total_seq += dni_index.get(dni).map(|v| v.len()).unwrap_or(0);
            if !sample_rucs.is_empty() {
                let ruc = &sample_rucs[j % sample_rucs.len()];
                total_seq += ruc_index.get(ruc).map(|v| v.len()).unwrap_or(0);
            }
            let name = &sample_names[j % sample_names.len()];
            total_seq += search_name(&name_index, name);
        }
        let elapsed = start.elapsed();
        let elapsed_s = elapsed.as_secs_f64();
        let run = RunResult {
            tool: "rust".to_string(),
            data: data_path.clone(),
            workers,
            queries_per_worker: queries,
            phase: "sequential".to_string(),
            repeat: rep,
            elapsed_seconds: elapsed_s,
            total_results: total_seq,
        };
        let out_file = format!("{}/rust_workers{}_queries{}_run{}_sequential.json", out_dir, workers, queries, rep);
        let f = std::fs::File::create(out_file).expect("create output");
        serde_json::to_writer_pretty(f, &run).expect("write json");

        // concurrent
        println!("Run {}/{} - concurrent {} queries, {} workers", rep, repeats, queries, workers);
        let total_results = Arc::new(Mutex::new(0usize));
        let per_worker = queries;
        let mut handles = vec![];
        let dnis = Arc::new(sample_dnis.clone());
        let rucs = Arc::new(sample_rucs.clone());
        let names = Arc::new(sample_names.clone());
        let start = Instant::now();
        for _w in 0..workers {
            let dni_idx = Arc::clone(&dni_index);
            let ruc_idx = Arc::clone(&ruc_index);
            let name_idx = Arc::clone(&name_index);
            let dnis_c = Arc::clone(&dnis);
            let rucs_c = Arc::clone(&rucs);
            let names_c = Arc::clone(&names);
            let total_ref = Arc::clone(&total_results);
            let handle = thread::spawn(move || {
                let mut local = 0usize;
                for j in 0..per_worker {
                    let dni = &dnis_c[j % dnis_c.len()];
                    local += dni_idx.get(dni).map(|v| v.len()).unwrap_or(0);
                    if !rucs_c.is_empty() {
                        let ruc = &rucs_c[j % rucs_c.len()];
                        local += ruc_idx.get(ruc).map(|v| v.len()).unwrap_or(0);
                    }
                    let name = &names_c[j % names_c.len()];
                    local += search_name(&name_idx, name);
                }
                let mut t = total_ref.lock().unwrap();
                *t += local;
            });
            handles.push(handle);
        }
        for h in handles { h.join().unwrap(); }
        let elapsed = start.elapsed();
        let elapsed_s = elapsed.as_secs_f64();
        let total_conc = *total_results.lock().unwrap();
        let run = RunResult {
            tool: "rust".to_string(),
            data: data_path.clone(),
            workers,
            queries_per_worker: queries,
            phase: "concurrent".to_string(),
            repeat: rep,
            elapsed_seconds: elapsed_s,
            total_results: total_conc,
        };
        let out_file = format!("{}/rust_workers{}_queries{}_run{}_concurrent.json", out_dir, workers, queries, rep);
        let f = std::fs::File::create(out_file).expect("create output");
        serde_json::to_writer_pretty(f, &run).expect("write json");
    }
}

fn process_chunked(path: &str, n_workers: usize) -> HashMap<Vec<u8>, (u64, f64, f64, f64)> {
    use crossbeam_channel::bounded;
    use std::io::Read;
    let (sender, receiver) = bounded::<Box<[u8]>>(8);
    let path_s = path.to_string();
    let reader_thread = std::thread::spawn(move || {
        let mut f = File::open(&path_s).unwrap();
        let mut buf = vec![0u8; READ_BUF_SIZE];
        let mut carry: Vec<u8> = Vec::new();
        loop {
            let n = match f.read(&mut buf) {
                Ok(0) => break,
                Ok(n) => n,
                Err(_) => break,
            };
            let slice = &buf[..n];
            if !carry.is_empty() {
                carry.extend_from_slice(slice);
                let boxed = carry.clone().into_boxed_slice();
                sender.send(boxed).unwrap();
                carry.clear();
                continue;
            }
            if let Some(pos) = slice.iter().rposition(|&b| b == b'\n') {
                let to_send = &slice[..=pos];
                sender.send(to_send.to_vec().into_boxed_slice()).unwrap();
                let rest = &slice[pos+1..];
                if !rest.is_empty() { carry.extend_from_slice(rest); }
            } else { carry.extend_from_slice(slice); }
        }
        if !carry.is_empty() { sender.send(carry.into_boxed_slice()).unwrap(); }
        drop(sender);
    });

    let mut handles = Vec::new();
    for _ in 0..n_workers {
        let rx = receiver.clone();
        let handle = std::thread::spawn(move || {
            let mut map: HashMap<Vec<u8>, (u64, f64, f64, f64)> = HashMap::new();
            for buf in rx.iter() {
                for line in buf.split(|&b| b == b'\n') {
                    if line.is_empty() { continue; }
                    if let Some(pos) = line.iter().position(|&b| b == b';') {
                        let id = line[..pos].to_vec();
                        let val = &line[pos+1..];
                        if let Ok(parsed) = fast_float2::parse::<f64, _>(std::str::from_utf8(val).unwrap()) {
                            let e = map.entry(id).or_insert((0u64, parsed, parsed, parsed));
                            e.0 += 1;
                            e.1 += parsed;
                            if parsed < e.2 { e.2 = parsed; }
                            if parsed > e.3 { e.3 = parsed; }
                        }
                    }
                }
            }
            map
        });
        handles.push(handle);
    }

    let mut global: HashMap<Vec<u8>, (u64, f64, f64, f64)> = HashMap::new();
    for h in handles { let local = h.join().unwrap(); for (k, v) in local { global.entry(k).and_modify(|e| { e.0 += v.0; e.1 += v.1; e.2 = e.2.min(v.2); e.3 = e.3.max(v.3); }).or_insert(v); } }
    reader_thread.join().ok();
    global
}

fn build_simple_index(records: &[Vec<String>], col: usize) -> HashMap<String, Vec<usize>> {
    let mut index = HashMap::new();

    for (i, record) in records.iter().enumerate() {
        if let Some(value) = record.get(col) {
            if !value.is_empty() {
                index.entry(value.clone()).or_insert_with(Vec::new).push(i);
            }
        }
    }

    index
}

fn build_name_index(records: &[Vec<String>], col: usize) -> HashMap<String, Vec<usize>> {
    let mut index = HashMap::new();

    for (i, record) in records.iter().enumerate() {
        if let Some(value) = record.get(col) {
            for token in value.to_lowercase().split_whitespace() {
                index.entry(token.to_string()).or_insert_with(Vec::new).push(i);
            }
        }
    }

    index
}

fn search_name(index: &HashMap<String, Vec<usize>>, query: &str) -> usize {
    let mut matched = std::collections::HashSet::new();
    for token in query.to_lowercase().split_whitespace() {
        if let Some(rows) = index.get(token) {
            for &row in rows {
                matched.insert(row);
            }
        }
    }
    matched.len()
}

fn load_csv_simple(path: &str) -> Vec<Vec<String>> {
    let mut reader = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_path(path)
        .expect("open csv");

    let mut records = Vec::new();
    for result in reader.records() {
        let record = result.expect("read record");
        let mut row = Vec::new();
        for field in record.iter() {
            row.push(field.to_string());
        }
        records.push(row);
    }
    records
}