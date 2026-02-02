use std::collections::HashMap;
use std::fs::File;
use std::time::Instant;
use std::env;
use std::error::Error;
use std::sync::Arc;
use std::thread;

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = env::args().collect();
    let data_path = if args.len() > 1 { &args[1] } else { "joined_full.csv" };

    println!("Loading data...");
    let file = File::open(data_path)?;
    let mut rdr = csv::ReaderBuilder::new().has_headers(true).from_reader(file);

    let mut map = HashMap::new();
    let mut keys = Vec::new();

    for result in rdr.records() {
        let record = result?;
        let dni = record.get(0).unwrap_or("").to_string();
        if !dni.is_empty() {
             map.insert(dni.clone(), record.get(8).unwrap_or("").to_string());
             keys.push(dni);
        }
    }
    
    // Wrap in Arc for shared access
    let map = Arc::new(map);
    let keys = Arc::new(keys);
    println!("Data loaded. Simulating 100 concurrent users...");

    // Simulate 100 concurrent users
    let num_users = 100;
    let mut handles = vec![];
    
    // Barrier to sync start
    let barrier = Arc::new(std::sync::Barrier::new(num_users + 1));

    for i in 0..num_users {
        let map_ref = Arc::clone(&map);
        let keys_ref = Arc::clone(&keys);
        let b = Arc::clone(&barrier);
        
        handles.push(thread::spawn(move || {
            // Pick rand key
            // simple LCG or just pick by index to avoid slow rand thread contention for this micro test
            let idx = (i * 12345) % keys_ref.len(); 
            let key = &keys_ref[idx];
            
            b.wait(); // Wait for signal
            let start = Instant::now();
            let _ = map_ref.get(key);
            start.elapsed()
        }));
    }

    // Trigger start
    barrier.wait();
    let start_all = Instant::now();
    
    // Collect results
    let mut latencies = vec![];
    for h in handles {
        latencies.push(h.join().unwrap());
    }
    let total_time = start_all.elapsed();

    // Stats
    latencies.sort();
    let p50 = latencies[latencies.len() / 2];
    let p99 = latencies[(latencies.len() as f64 * 0.99) as usize];
    let max = *latencies.last().unwrap();

    println!("\n=== Results for 100 Concurrent Users ===");
    println!("Total time to serve ALL 100 users: {:?}", total_time);
    println!("Median latency per user: {:?}", p50);
    println!("P99 latency (slowest 1%): {:?}", p99);
    println!("Max latency (slowest user): {:?}", max);

    Ok(())
}
