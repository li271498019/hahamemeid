//! hahachain-tools `vectors` entry.
//!
//!   vectors test-vectors <HahaAgent/weights/test-vectors.json>
//!   vectors games --out-dir fixtures/game-vectors
//!
//! `games` is implemented by the `game-vectors` binary (same argv after the subcommand).
fn main() {
    let mut args: Vec<String> = std::env::args().collect();
    if args.len() < 2 || args[1] == "-h" || args[1] == "--help" {
        eprintln!("usage:\n  vectors test-vectors <test-vectors.json>\n  vectors games --out-dir fixtures/game-vectors");
        std::process::exit(2);
    }
    if args[1] == "games" {
        args[1] = "games".into();
        // re-exec game-vectors if present next to this binary, else tell the user to call it.
        let exe = std::env::current_exe().unwrap();
        let alt = exe.with_file_name("game-vectors");
        if alt.exists() {
            let st = std::process::Command::new(alt).args(&args[1..]).status().unwrap();
            std::process::exit(st.code().unwrap_or(1));
        }
        eprintln!("game-vectors binary not found next to vectors; run: cargo run --release -p hahachain-tools --bin game-vectors -- --out-dir fixtures/game-vectors");
        std::process::exit(1);
    }
    let path = if args[1] == "test-vectors" {
        args.get(2).cloned().expect("path")
    } else {
        args[1].clone()
    };
    // original 8-vector check
    use hahachain_core::game::{encode, new_game};
    use hahachain_core::model::{argmax, Model};
    use hahachain_core::WEIGHTS;
    let v: serde_json::Value = serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();
    let m = Model::from_blob(WEIGHTS);
    let (mut ok, mut n) = (0, 0);
    for c in v["cases"].as_array().unwrap() {
        n += 1;
        let input: Vec<i8> = c["input"].as_array().unwrap().iter().map(|x| x.as_i64().unwrap() as i8).collect();
        let x: [i8; 153] = input.clone().try_into().unwrap();
        let y = m.logits(&x);
        let want: Vec<i64> = c["logits"].as_array().unwrap().iter().map(|x| x.as_i64().unwrap()).collect();
        let mut enc_ok = None;
        if let Some(s) = c["seed"].as_str() {
            let seed: [u8; 32] = hex::decode(s).unwrap().try_into().unwrap();
            let st = new_game(seed);
            let mut o = [0i8; 153];
            encode(&st, &mut o);
            enc_ok = Some(o.to_vec() == input);
        }
        let act_ok = c.get("action").map(|a| a.as_u64().unwrap() as u8 == argmax(&y));
        let good = y.to_vec() == want && enc_ok != Some(false) && act_ok != Some(false);
        if good { ok += 1; }
        println!("case {n}: logits {} encode(new_game) {:?} action {:?}", y.to_vec() == want, enc_ok, act_ok);
    }
    println!("test-vectors: {ok}/{n} pass");
    if ok != n { std::process::exit(1); }
}
