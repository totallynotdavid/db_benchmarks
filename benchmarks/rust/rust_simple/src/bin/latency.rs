use std::collections::HashMap;
use std::fs::File;
use std::time::Instant;
use std::env;
use std::error::Error;

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = env::args().collect();
    let data_path = if args.len() > 1 { &args[1] } else { "joined_full.csv" };

    println!("Loading data from {}...", data_path);
    let start_load = Instant::now();
    let file = File::open(data_path)?;
    let mut rdr = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(file);

    let mut map_dni: HashMap<String, String> = HashMap::new();
    // Just map DNI -> Phones for simplicity in this test
    let mut records = Vec::new();

    for result in rdr.records() {
        let record = result?;
        // Joined format: documento,razon_social,nombres,apellidos,ruc,razon_excel,nombres_excel,apellidos_excel,phones
        // idx: 0=doc, 4=ruc, 8=phones
        let dni = record.get(0).unwrap_or("").to_string();
        let phones = record.get(8).unwrap_or("").to_string();
        
        if !dni.is_empty() {
             map_dni.insert(dni.clone(), phones);
             records.push(dni);
        }
    }
    println!("Loaded {} records in {:?}", map_dni.len(), start_load.elapsed());

    // Latency Test
    println!("\n=== Rust Single Query Latency (Nanoseconds) ===");
    
    // Warmup
    for _ in 0..100 {
        let _ = map_dni.get(&records[0]);
    }

    // Measure 10 random lookups
    use rand::prelude::IndexedRandom;
    let mut rng = rand::rng();
    
    let mut total_ns = 0;
    let iterations = 10;
    
    for i in 1..=iterations {
        let key = records.choose(&mut rng).unwrap();
        
        let start = Instant::now();
        let result = map_dni.get(key);
        let duration = start.elapsed();
        
        // Ensure not optimized out
        std::hint::black_box(result);
        
        let ns = duration.as_nanos();
        total_ns += ns;
        println!("Query #{}: Key={} -> Found? {} -> Time: {} ns", i, key, result.is_some(), ns);
    }
    
    println!("Average Latency: {} ns", total_ns / iterations);

    Ok(())
}
